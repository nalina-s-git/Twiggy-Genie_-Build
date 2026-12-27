# Genie web UI

Plain HTML, CSS and JavaScript, served by `serve.py` (Python standard library).
No npm, install or build step. The backend has no CORS or static file support,
so the browser talks only to `serve.py`, which forwards `/api/*` and `/mcp/`.

## Setup
Copy this `genie_web` folder into the project root, next to `app`.
The backend needs:
- `.env` in the project root with `JWT_SECRET` (32+ characters) and `GEMINI_API_KEY`
- the dataset in `data\twiggy_genie_v1\`
- dependencies: `.\.venv\Scripts\python -m pip install -r requirements.txt`

## Run
PowerShell window 1, from the project root:

    .\.venv\Scripts\Activate.ps1
    python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000

PowerShell window 2, from the project root:

    .\.venv\Scripts\Activate.ps1
    python genie_web\serve.py

Open http://127.0.0.1:5173

Keep the backend on port 8000: the chat agent calls MCP at that fixed address.
`GENIE_UI_PORT` and `GENIE_BACKEND` change the web server's settings.

## What it calls
| Screen | Backend | Authentication |
| --- | --- | --- |
| Log in, Sign up | POST /api/auth/login, /api/auth/signup | none |
| Test session | POST /api/eval/token | none |
| Restaurant search | GET /api/restaurants (city, cuisine, min_rating) | none |
| Menu | GET /api/restaurants/{id}/menu | Bearer |
| Chat | POST /api/chat | Bearer |
| Cart, preview, place, track, cancel | MCP tools on /mcp/ | Bearer |

"Name contains" filters the returned restaurant list in the browser.

## Known backend blockers
1. Signup and login reject every email (422). In `app/api/main.py`,
   `normalize_auth_email` uses doubled backslashes inside a raw string.
2. Orders above Rs 2,000 cannot be placed. `save_order_confirmation` in
   `gemini_agent.py` is never called, so chat never records a pending order and
   never grants the high-value authorization. The screen shows the server's refusal.
3. Chat cannot place any order, for the same reason.
4. `POST /api/orders/place` always refuses (no `explicit_confirmation`), so the UI
   places orders with the MCP `place_order` tool.
5. `/api/chat` returns HTTP 200 for agent failures. The UI recognises the known
   fallback sentences and shows them as errors.

## Limits
- Chat is not streamed, and tool calls made by the agent are not shown.
- Accounts, carts and orders are held in memory: restarting the backend removes them.
- The token and order IDs are kept in the browser tab's session storage.
- `serve.py` listens on this computer only and is a development server.

`backup_before_integration\` holds the previous version of these files.
