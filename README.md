# Twiggy Genie

**India AI Open – Round 2 | AI Engineer Build**

Twiggy Genie is an AI-powered food-ordering application built using FastAPI, Google Gemini and the Model Context Protocol (MCP).

Users can discover restaurants, browse menus, manage carts, preview orders, confirm purchases, and track or cancel orders through a natural-language assistant.

## Key Features

- Restaurant discovery across six Indian cities.
- Menu browsing with dietary and allergen restrictions.
- Cart management and order preview.
- Gemini-powered natural-language assistant.
- Authenticated Streamable HTTP MCP integration.
- Eight core MCP commerce tools.
- Explicit order confirmation before placing orders.
- Additional confirmation for orders above ₹2,000.
- Order tracking and cancellation.
- Time-of-day-based food suggestions.
- Evaluation framework using 40 sample user intents.

## Technology Stack

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI |
| AI Agent | Google Gemini |
| Tool Integration | MCP, Streamable HTTP |
| Authentication | JWT, password hashing |
| Dataset | JSON and CSV |
| Frontend | HTML, CSS, JavaScript |
| Evaluation | Python, pytest |

## Dataset

Location: `data/twiggy_genie_v1/`

| Resource | Count |
|---|---:|
| Restaurants | 120 |
| Dishes | 3,000 |
| Sample intents | 40 |
| Cities | 6 |

Supported cities: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune.

See `data/twiggy_genie_v1/README.md` for dataset details.

## Architecture

User → Genie Web Frontend → Web Proxy → FastAPI Backend → Gemini Agent → MCP Client → MCP Server → Commerce Services

Detailed documentation: [ARCHITECTURE.md](ARCHITECTURE.md)

## MCP Tools

The application exposes the following core commerce tools through the MCP endpoint:

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

The MCP integration uses authenticated Streamable HTTP.

## Setup and Installation

### 1. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 3. Configure environment variables

Create a `.env` file in the project root.

Configure the following variables:

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
JWT_SECRET=replace_with_a_random_secret_at_least_32_characters
MCP_SERVER_URL=http://127.0.0.1:8000/mcp/
```

Use your own credentials. Never commit `.env` or expose API keys and JWT secrets.

### 4. Start the backend

```powershell
python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

### 5. Start the frontend

Open a second terminal:

```powershell
python genie_web\serve.py
```

### 6. Open the application

Visit:

`http://127.0.0.1:5173`

## Testing and Evaluation

### Automated tests

- **40 automated tests passed** in the recorded full test run.
- Additional offline policy evaluation covered 40 fixtures.
- The offline policy audit examined 11,671 safe-menu candidates.
- No diet or allergen violations were detected in that audit.
- A budget-compliant candidate was available for 9 of 10 budget checks; one intent had no eligible candidate.

### Live Gemini evaluation – 27 December 2026

The 40-intent live evaluation was started but stopped safely when the Gemini API quota was exhausted.

| Metric | Result |
|---|---:|
| Intents selected | 40 |
| Intents executed | 5 |
| Intents not executed | 35 |
| API requests completed | 3 |
| Provider failures | 1 |
| Quota exhaustion events | 1 |
| Tasks passed | 1 |
| Tasks failed | 0 |
| Tasks unassessed | 2 |
| Average API latency | 5,721.9 ms |
| MCP tool calls recorded in this run | 0 |
| Evaluation cost | Not calculated |

This partial live run does not establish a 40-intent Gemini task-success rate or successful live MCP tool usage. A further live evaluation is pending API quota availability.

See [EVALUATION_REPORT.md](EVALUATION_REPORT.md) for the detailed results and limitations.

## Security and Validation

- JWT-based authentication for protected operations.
- Cross-user confirmation isolation.
- Dietary and allergen validation.
- Budget and restaurant availability checks.
- Explicit order confirmation.
- Additional confirmation for high-value orders.
- Synthetic accounts and addresses used for testing.

## Known Limitations

- Accounts, carts, orders and conversation state are stored in memory and reset when the application process restarts.
- Gemini responses depend on API quota and provider availability.
- Chat responses are not streamed.
- Evaluation heuristics are limited; manual review is still necessary.
- API completion does not necessarily indicate successful task execution.
- Free hosting may sleep during inactivity and can have a wake-up delay.

## Deployment Status

Public deployment and incognito-browser access must be verified before the live application URL is treated as ready for evaluation.

## AI Usage Disclosure

Google Gemini is used for natural-language understanding and assistant responses. The application uses MCP tools to perform supported commerce operations. Deterministic application-side validation enforces commerce rules and order confirmation requirements.