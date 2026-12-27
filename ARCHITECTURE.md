# Twiggy Genie – Architecture

## System Overview
Twiggy Genie is a food-ordering application built with a FastAPI backend, Genie web frontend, authenticated Streamable HTTP MCP server, and Gemini-powered natural-language agent.

## Architecture
- Frontend: genie_web/index.html, app.js, styles.css, serve.py.
- API: app/api/main.py.
- Authentication: app/auth.py using JWT.
- User state: app/user_store.py (in-memory).
- Cart and policy validation: app/cart.py.
- Orders and lifecycle simulation: app/orders.py.
- AI agent: app/agent/gemini_agent.py.
- MCP client: app/agent/mcp_client.py.
- MCP server: app/mcp/server.py, mounted at /mcp.
- Conversation state: app/agent/conversation_store.py.
- Dataset: data/twiggy_genie_v1/.

## MCP Tools
search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order, cancel_order. Additional cart tools support quantity updates and item removal.

## Security
JWT authentication, configurable JWT_SECRET (minimum 32 characters), authenticated MCP access, and environment-based provider credentials. Real secrets must remain outside Git.

## Order Flow
The application validates dietary preferences, allergens, restaurant availability, city, budget, and confirmation requirements. Order progression and delivery estimates are simulated. State is maintained in memory and resets when the application restarts.

## Evaluation
Automated tests, regression tests, MCP tests, order lifecycle tests, offline policy evaluation, and live Gemini evaluation are provided. See EVALUATION_REPORT.md for measured results.

## Limitations and Trade-offs
User and order state are in-memory, delivery estimates are simulated rather than live GPS routes, and Gemini evaluation depends on provider quota. The frontend server is currently configured for local development; public deployment must be verified separately.
