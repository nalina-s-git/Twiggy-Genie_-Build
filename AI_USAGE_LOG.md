# AI Usage Log

## AI model and purpose
- Google Gemini is used by the Twiggy Genie conversational agent for natural-language understanding and tool orchestration.
- The agent uses the project's MCP tools to interact with restaurant search, menus, carts, orders, and order tracking workflows.

## Evaluation evidence
### Offline evaluation
- 25 scenarios evaluated.
- 22 passed; 3 failed.
- Pass rate: 88%.
- No diet, allergen, or budget violations were observed in this run.

### Live Gemini evaluation
- 25 scenarios selected.
- 10 scenarios executed.
- 9 API requests completed.
- 1 API quota event.
- 1 pass, 1 fail, 7 unassessed.
- 15 scenarios not executed.
- Evaluation stopped due to quota exhaustion.

## Limitations and transparency
- Live evaluation results are partial and must not be represented as a full 25-scenario pass.
- Unassessed and unexecuted scenarios are not counted as passes.
- Model output is constrained by application-side validation and commerce rules; model responses alone are not treated as authoritative order state.

## Secrets
API keys, JWT secrets, passwords, and access tokens must be supplied through environment variables and must never be included in this log or committed to source control.
