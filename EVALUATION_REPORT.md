# Twiggy Genie – Evaluation Report

## 1. Automated Tests

The recorded full test run completed with **40 passed** in 3.24 seconds.

Additional focused regression and feature tests were also run during development. Results below are reported separately where applicable.

## 2. Offline Policy Evaluation

The deterministic offline policy evaluation reported:

- Fixtures evaluated: 40
- Fixtures passed: 40
- Safe-menu candidates examined: 11,671
- Diet violations: 0
- Allergen violations: 0
- Budget candidate available: 9 of 10 applicable cases
- One intent had no eligible candidate.

These results measure deterministic policy behavior. They are not Gemini live end-to-end results.

## 3. Live Gemini Intent Evaluation – 27 December 2026

Evaluation command:

python tests/run_intent_evaluation.py --limit 40

Recorded run: intent_results_20261227_083615.json

| Metric | Recorded result |
|---|---:|
| Intents selected | 40 |
| Intents executed | 5 |
| Intents not executed | 35 |
| API-completed executions | 3 |
| Provider failures | 1 |
| Quota exhaustion events | 1 |
| Tasks passed | 1 |
| Tasks failed | 0 |
| Tasks unassessed | 2 |
| Average API latency | 5,721.9 ms |
| MCP tool calls recorded in this run | 0 |
| Cost | Not calculated |

The evaluation stopped because the Gemini provider quota was exhausted. The one assessed task passed; the overall task success rate was not established. This run does not establish completion of a 25+ live end-to-end evaluation.

## 4. Feature and Integration Verification

Development verification included:

- Backend API and frontend integration.
- MCP discovery and execution of all eight required tools.
- Order lifecycle and cancellation flow.
- Authentication and cross-user confirmation regression coverage.
- Time-of-day suggestion feature tests.

These are development verification results, not a claim of a production deployment.

## 5. Current Evaluation Limitations

- Full live Gemini evaluation remains pending provider quota availability.
- Gemini cost was not calculated because pricing rates were not configured in the recorded run.
- The recorded live run did not capture MCP tool-call metrics.
- Runtime user and order state are in-memory.
- Public deployment availability has not yet been verified.

## 6. Next Verification

When Gemini quota is available, run one lightweight live request first. If successful, rerun the intent evaluation in controlled batches and update this report with the new result files and measured metrics.
