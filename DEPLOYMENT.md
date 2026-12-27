# Twiggy Genie — Deployment and Submission Verification

This guide separates reproducible deployment steps from evidence that must be collected from the actual hosting and Git provider. A source ZIP cannot prove that a public repository or live deployment exists.

## 1. Local container smoke test

Prerequisites: Docker Desktop and a configured `.env` file. Do not commit the `.env` file or paste its values into logs/screenshots.

Build the image:

```bash
docker build -t twiggy-genie .
```

Create persistent storage:

```bash
docker volume create twiggy-data
```

Run locally (PowerShell example):

```powershell
docker run --name twiggy-genie --rm -p 8000:8000 `
  -v twiggy-data:/var/data `
  -e JWT_SECRET="$env:JWT_SECRET" `
  -e GEMINI_API_KEY="$env:GEMINI_API_KEY" `
  -e GEMINI_MODEL="gemini-3.5-flash-lite" `
  -e TWIGGY_DB_PATH="/var/data/twiggy_state.sqlite3" `
  -e MCP_PUBLIC_BASE_URL="http://localhost:8000" `
  -e MCP_SERVER_URL="http://127.0.0.1:8000/mcp/" `
  twiggy-genie
```

For local use, set the environment variables in the current PowerShell session before running Docker. For public hosting, do not use `localhost` or loopback values for `MCP_PUBLIC_BASE_URL`.

Check:

- UI: `http://localhost:8000/ui/`
- Health: `http://localhost:8000/health`
- MCP: `http://localhost:8000/mcp/`

The health endpoint should return `{"status":"ok"}`.

## 2. Production environment settings

Configure these in the hosting provider's secret/environment settings:

| Variable | Production requirement |
|---|---|
| `JWT_SECRET` | Unique random secret, at least 32 characters. Do not use the example value. |
| `GEMINI_API_KEY` | Required for Gemini chat; optional for REST/MCP-only use. |
| `GEMINI_MODEL` | Model enabled for the configured API key/account. |
| `MCP_PUBLIC_BASE_URL` | Exact public HTTPS origin, without trailing slash. |
| `MCP_SERVER_URL` | MCP URL reachable from the application process; often `http://127.0.0.1:<PORT>/mcp/` for a single container. |
| `TWIGGY_DB_PATH` | File path on persistent mounted storage, not ephemeral container storage. |

Use the hosting provider's persistent disk/volume feature. Back up the SQLite database securely. Confirm the platform's port binding and health-check configuration.

## 3. Create a disposable evaluation token

After deployment, request a synthetic account/token. Example:

```bash
curl -X POST "https://<your-host>/api/eval/token" \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "jain",
    "allergens": [],
    "city": "Bengaluru",
    "budget": 500,
    "address": "Test address, Bengaluru"
  }'
```

Use the returned token only for testing. It expires after 24 hours. Do not publish the token in screenshots, repository files, issue trackers, or this runbook.

## 4. External MCP verification

Use MCP Inspector or another MCP client that supports Streamable HTTP:

- Transport: **Streamable HTTP**
- URL: `https://<your-host>/mcp/`
- Authorization header: `Bearer <fresh-evaluation-token>`

Run `initialize`, then `tools/list`. Confirm the eight required tool names are present:

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

Then call the tools using only the disposable evaluation user. If placing a test order, track it and cancel it when the lifecycle permits. Never use a real customer's token for this check.

The packaged static MCP contract test is useful source-level evidence, but it is not a substitute for this live external session.

## 5. GitHub repository and secret-history checks

These checks must be performed against the actual Git repository; `.git` history is not included in the source ZIP.

1. Create/push the repository as **Public** only after confirming the assignment's repository timing rules.
2. Confirm the required source and documentation files are present in the public repository.
3. Confirm `.env` is ignored and only `.env.example` with placeholders is tracked.
4. Scan the full Git history, not only the current working tree, for credentials or tokens. If a secret was ever committed, revoke/rotate it and clean the history as required before submission.
5. Confirm the repository creation/publication time using the Git hosting UI/API and retain a screenshot or link as evidence.

Suggested local checks (run from the Git repository root):

```powershell
git status --short
git remote -v
git log --oneline --decorate -10
git ls-files .env .env.*
git check-ignore -v .env
```

`git ls-files .env` should produce no tracked `.env` file. `git ls-files .env.example` may list the placeholder template. These commands alone do not scan all history for secrets; use an approved history scanner (for example, Gitleaks) against the complete repository history.

## 6. Incognito/live-link verification

After deployment:

1. Copy the actual public HTTPS URL from the hosting provider.
2. Open a new private/incognito browser window where you are not signed in to the hosting dashboard.
3. Visit the public UI URL and verify it loads.
4. Visit `/health` and confirm the expected healthy response.
5. Create a disposable evaluation token and verify one basic authenticated flow.
6. Verify the MCP endpoint externally using the steps above.
7. Record the URL, date/time, screenshots, and any failures. Do not include tokens or secrets in evidence.

## 7. Submission evidence checklist

Fill this section only after performing each check. Do not mark a task complete based only on the presence of a source file.

| Evidence item | Status | Evidence to retain |
|---|---|---|
| Source package contains application, dataset, tests, and docs | Included in this archive | File listing / ZIP |
| Required eight MCP tool names | Source contract included; owner previously confirmed verification | MCP Inspector `tools/list` screenshot/log for final deployed host |
| Public GitHub repository | Not verifiable from this ZIP | Public repository URL and repository visibility/date evidence |
| Full Git-history secret scan | Not verifiable from this ZIP | Scanner output for complete history; rotate any exposed secrets |
| Public deployment | Not claimed by this archive | Hosting URL and successful deployment record |
| Incognito UI check | Pending external check | Screenshot from a signed-out/private window |
| Live health endpoint | Pending external check | HTTP response from public host |
| Live external MCP session | Pending external check | Inspector initialize/tools list and tool-call evidence |
| README / architecture / deployment documentation | Included | Root documentation files |

## 8. Current deployment status

This archive contains a Dockerfile and deployment runbook. It does **not** contain proof of a created public hosting service, public HTTPS URL, live external MCP session, public GitHub visibility/date, Git-history secret scan, or incognito test. Those are operator-side submission tasks and must be marked complete only after collecting the evidence above.
