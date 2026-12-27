# Feature Status

## Verified
- Remote Streamable HTTP MCP endpoint is deployed at `/mcp/`.
- MCP initialize request returned HTTP 200.
- The required 8 MCP tools have been verified.
- Valid order tracking and cancellation have been verified.
- Gemini 40-intent evaluation has been completed.
- Offline 25-scenario evaluation: 22 passed, 3 failed (88%).
- No diet, allergen, or budget violations were observed in that offline run.

## Partially verified / limitations
- Live Gemini evaluation: 10 of 25 selected scenarios executed; 9 API requests completed, 1 quota event, 1 pass, 1 fail, 7 unassessed, and 15 not executed.
- Live evaluation stopped because of API quota exhaustion.
- Incognito browser verification must be completed separately.

## Important
This document records the verification evidence available at submission time. Do not interpret unassessed or unexecuted scenarios as passed.
