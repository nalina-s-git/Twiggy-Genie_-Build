"""Local Genie frontend server and same-origin API/MCP proxy."""

from __future__ import annotations

import http.client
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
UI_HOST = "127.0.0.1"
UI_PORT = int(os.getenv("GENIE_UI_PORT", "5173"))
BACKEND_URL = urlsplit(os.getenv("GENIE_BACKEND", "http://127.0.0.1:8000"))

if BACKEND_URL.scheme not in {"http", "https"} or not BACKEND_URL.hostname:
    raise ValueError("GENIE_BACKEND must be a valid http:// or https:// URL")

BACKEND_PORT = BACKEND_URL.port or (443 if BACKEND_URL.scheme == "https" else 80)
ALLOWED_HOSTS = {
    f"{UI_HOST}:{UI_PORT}",
    f"localhost:{UI_PORT}",
}
STATIC_PATHS = {"/", "/index.html", "/app.js", "/styles.css"}
FORWARDED_REQUEST_HEADERS = (
    "Authorization",
    "Content-Type",
    "Accept",
    "mcp-session-id",
    "mcp-protocol-version",
)


class GenieHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True
    block_on_close = False


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=HERE, **kwargs)

    def log_message(self, fmt, *args):
        # Log request paths and statuses only; never log headers or tokens.
        print(f"[Genie UI] {self.address_string()} - {fmt % args}", flush=True)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'")
        super().end_headers()

    def _same_origin(self) -> bool:
        host = self.headers.get("Host", "").lower()
        origin = self.headers.get("Origin")
        if host not in ALLOWED_HOSTS:
            return False
        return origin is None or urlsplit(origin).netloc.lower() in ALLOWED_HOSTS

    def _proxy(self):
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            return self.send_error(400, "Invalid Content-Length")

        if length < 0:
            return self.send_error(400, "Invalid Content-Length")
        if length > 100_000:
            return self.send_error(413, "Request body too large")

        body = self.rfile.read(length) if length else None
        headers = {
            name: self.headers[name]
            for name in FORWARDED_REQUEST_HEADERS
            if self.headers.get(name) is not None
        }
        connection_type = (
            http.client.HTTPSConnection
            if BACKEND_URL.scheme == "https"
            else http.client.HTTPConnection
        )
        connection = connection_type(
            BACKEND_URL.hostname,
            BACKEND_PORT,
            timeout=120,
        )

        try:
            connection.request(self.command, self.path, body=body, headers=headers)
            response = connection.getresponse()
            response_body = response.read()
            status = response.status
            reason = response.reason
            content_type = response.getheader("Content-Type")
            session_id = response.getheader("mcp-session-id")
        except (OSError, http.client.HTTPException) as exc:
            print(f"[Genie UI] Backend proxy error: {type(exc).__name__}: {exc}", flush=True)
            return self.send_error(502, "Backend is not reachable")
        finally:
            connection.close()

        self.send_response(status, reason)
        if content_type:
            self.send_header("Content-Type", content_type)
        if session_id:
            self.send_header("mcp-session-id", session_id)
        self.send_header("Content-Length", str(len(response_body)))
        self.end_headers()
        self.wfile.write(response_body)

    def _route(self, allow_static: bool):
        if not self._same_origin():
            return self.send_error(403, "Invalid host or origin")

        path = urlsplit(self.path).path
        if path.startswith("/api/") or path in {"/mcp", "/mcp/"}:
            return self._proxy()
        if allow_static and path in STATIC_PATHS:
            return super().do_GET()
        return self.send_error(404, "Not found")

    def do_GET(self):
        self._route(allow_static=True)

    def do_POST(self):
        self._route(allow_static=False)

    def do_DELETE(self):
        self._route(allow_static=False)

    def do_PUT(self):
        self._route(allow_static=False)

    def do_PATCH(self):
        self._route(allow_static=False)



def main():
    # Bind first; only print the ready message after Windows confirms the port.
    with GenieHTTPServer((UI_HOST, UI_PORT), Handler) as server:
        print(
            f"Genie UI READY: http://{UI_HOST}:{UI_PORT} "
            f"-> backend {BACKEND_URL.geturl()} (PID {os.getpid()})",
            flush=True,
        )
        try:
            server.serve_forever(poll_interval=0.5)
        except KeyboardInterrupt:
            print("\nGenie UI server stopped.", flush=True)


if __name__ == "__main__":
    main()
