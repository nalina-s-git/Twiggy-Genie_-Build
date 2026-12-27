
# Twiggy Genie – Detailed System Architecture and Data Model

## 1. Project Overview

Twiggy Genie is an AI-powered food-ordering application developed for the India AI Open – Round 2 AI Engineer Build.

The application enables users to discover restaurants, browse menus, apply dietary and allergen restrictions, manage shopping carts, preview orders, confirm purchases, and track or cancel existing orders through a natural-language assistant.

The system combines a FastAPI backend, a browser-based frontend, a Google Gemini-powered AI agent, and an authenticated Model Context Protocol (MCP) server.

The AI agent interprets user requests and selects appropriate commerce tools. Business-critical operations, including dietary validation, allergen filtering, budget checks, restaurant availability, and order confirmation, are handled by application-side logic.

### 1.1 Primary Objectives

- Provide natural-language food discovery and ordering.
- Support restaurant discovery across six Indian cities.
- Enforce dietary preferences and allergen restrictions.
- Prevent orders that violate budget or restaurant availability constraints.
- Require explicit confirmation before order placement.
- Apply additional confirmation requirements to high-value orders.
- Expose commerce functionality through authenticated MCP tools.
- Support order tracking and cancellation.
- Evaluate application behaviour using predefined sample intents and deterministic scenarios.

## 2. Technology Stack

| Layer | Technology |
|---|---|
| Backend framework | Python, FastAPI |
| AI model | Google Gemini |
| AI integration | Gemini API |
| Tool integration | Model Context Protocol (MCP) |
| MCP transport | Streamable HTTP |
| Authentication | JWT |
| Password security | Password hashing |
| Frontend | HTML, CSS, JavaScript |
| Data sources | JSON and CSV datasets |
| Validation | Python application logic |
| Testing | pytest and custom evaluation scripts |
| Deployment | Render |

## 3. High-Level System Architecture

Twiggy Genie follows a layered architecture in which the frontend communicates with the backend, the backend coordinates authentication and AI processing, and the AI agent accesses commerce functionality through MCP tools.

### 3.1 Architecture Diagram

![Twiggy Genie System Architecture](twiggy-system-architecture.png)

### 3.2 Component Interaction Diagram

The following diagram represents the logical communication between the major system components.

```mermaid
flowchart TD
    U[User] --> FE[Genie Web Frontend]
    FE --> PROXY[Frontend Web Proxy]
    PROXY --> API[FastAPI Backend]

    API --> AUTH[JWT Authentication]
    API --> PROFILE[User Profile and Conversation State]
    API --> AGENT[Gemini Agent]

    AGENT --> GEMINI[Google Gemini API]
    AGENT --> CLIENT[MCP Client]

    CLIENT --> MCP[Authenticated Streamable HTTP MCP Server]
    MCP --> TOOLS[Commerce MCP Tools]

    TOOLS --> SEARCH[Restaurant Search]
    TOOLS --> MENU[Menu Retrieval]
    TOOLS --> CART[Cart Management]
    TOOLS --> ORDER[Order Management]

    SEARCH --> DATA[Restaurant Dataset]
    MENU --> DISH[Dish Dataset]
    CART --> STATE[In-Memory Application State]
    ORDER --> STATE

    API --> RESPONSE[Response to Frontend]
    RESPONSE --> U
```

## 4. Major System Components

### 4.1 Genie Web Frontend

The frontend provides the user-facing interface for interacting with Twiggy Genie.

It is implemented using HTML, CSS, and JavaScript.

Responsibilities include:

- User registration and login.
- Sending authenticated requests to backend APIs.
- Maintaining the user's interaction session.
- Displaying restaurant and menu information.
- Managing cart interactions.
- Displaying order previews and confirmation prompts.
- Showing order tracking and cancellation results.
- Presenting AI assistant responses and handled error messages.

The frontend communicates with the backend through the web proxy provided by `genie_web/serve.py`.

### 4.2 Web Proxy

The frontend web server provides the local web interface and forwards backend API and MCP requests.

Responsibilities include:

- Serving frontend static files.
- Forwarding `/api/*` requests to the FastAPI backend.
- Forwarding `/mcp/` requests to the MCP endpoint.
- Providing a convenient local development interface.

The frontend development server is intended for local development rather than production-grade public hosting.

### 4.3 FastAPI Backend

FastAPI acts as the main application backend and coordinates the different services.

Responsibilities include:

- Handling HTTP API requests.
- Managing authentication and user sessions.
- Coordinating AI-agent execution.
- Managing user profile and conversation context.
- Connecting application requests to commerce functionality.
- Returning structured responses to the frontend.
- Enforcing backend-side validation and access controls.

The backend acts as the central integration layer between the frontend, AI agent, authentication services, and MCP functionality.

### 4.4 Authentication Module

The authentication module protects user-specific operations.

It uses JWT-based authentication and password hashing.

Responsibilities include:

- User registration and login.
- Password verification.
- Token generation and validation.
- Authentication of protected API operations.
- Enforcing user-specific access to application state.
- Preventing cross-user access to protected confirmation and order operations.

The MCP endpoint also requires authentication. Directly opening the MCP URL in a browser without a valid authentication token returns an authentication error.

### 4.5 Gemini-Powered AI Agent

The Gemini agent provides natural-language understanding and assistant responses.

It interprets user requests and determines which application capabilities are required.

Responsibilities include:

- Understanding natural-language food requests.
- Identifying restaurant and menu search requirements.
- Interpreting dietary and budget preferences.
- Selecting appropriate MCP tools.
- Coordinating multi-step commerce interactions.
- Communicating tool results in natural language.
- Maintaining conversation context through application-managed state.

Gemini is responsible for language understanding and tool selection. It is not the sole authority for enforcing commerce rules.

### 4.6 MCP Client and Server

Twiggy Genie uses the Model Context Protocol to expose commerce operations as structured tools.

The MCP client communicates with the authenticated Streamable HTTP MCP server.

The server exposes the commerce tools and invokes the corresponding application services.

Responsibilities include:

- Providing a standard tool interface.
- Handling authenticated MCP requests.
- Exposing available commerce operations.
- Validating tool inputs.
- Invoking the appropriate application-side functions.
- Returning structured tool results.

The deployed MCP endpoint is:

`https://twiggy-genie-build.onrender.com/mcp/`

Authentication is required to access this endpoint.

## 5. MCP Commerce Tools

The application exposes eight core commerce tools.

| Tool | Responsibility |
|---|---|
| `search_restaurants` | Discover restaurants using supported search criteria. |
| `get_menu` | Retrieve restaurant menu items and relevant details. |
| `add_to_cart` | Add eligible dishes to the user's cart. |
| `view_cart` | Retrieve the current cart contents. |
| `preview_order` | Calculate and display the order before placement. |
| `place_order` | Place an order after the required confirmation. |
| `track_order` | Retrieve the status of an existing order. |
| `cancel_order` | Cancel an eligible existing order. |

These tools provide a structured interface between the AI agent and the commerce application.

The AI agent does not directly bypass the application-side validation logic when performing commerce operations.

## 6. Request and Execution Flow

### 6.1 Restaurant Discovery Flow

1. The user enters a natural-language restaurant search request.
2. The frontend sends the request to the FastAPI backend.
3. The backend authenticates the user where required.
4. The Gemini agent interprets the request.
5. The agent selects the `search_restaurants` MCP tool.
6. The MCP server invokes the restaurant search functionality.
7. The application searches the available restaurant dataset.
8. Matching results are returned through MCP.
9. The agent prepares a user-friendly response.
10. The frontend displays the results.

### 6.2 Menu Retrieval Flow

1. The user selects a restaurant or requests its menu.
2. The agent identifies the required restaurant.
3. The `get_menu` tool retrieves the corresponding menu.
4. Application-side logic applies relevant dietary and allergen restrictions.
5. Eligible menu items are returned.
6. The frontend displays the available dishes.

### 6.3 Cart Management Flow

1. The user requests to add a dish to the cart.
2. The agent invokes `add_to_cart`.
3. The application validates the restaurant and dish identifiers.
4. The application checks restaurant availability.
5. Dietary and allergen restrictions are validated.
6. Budget-related constraints are checked.
7. The cart is updated if the request is valid.
8. The result is returned to the user.

The `view_cart` tool retrieves the current cart contents.

### 6.4 Order Preview and Confirmation Flow

1. The user requests an order preview.
2. The agent invokes `preview_order`.
3. The application calculates the order details.
4. The application validates applicable commerce restrictions.
5. The order summary is presented to the user.
6. The user explicitly confirms the order.
7. The application verifies the confirmation state.
8. Additional confirmation is required for orders above ₹2,000.
9. The `place_order` operation is executed only after the required confirmation checks succeed.
10. The order is created and an order identifier is returned.

### 6.5 Order Tracking and Cancellation Flow

**Tracking**

1. The user provides an order reference or requests tracking.
2. The agent invokes `track_order`.
3. The application validates access to the requested order.
4. The current order status is retrieved.
5. The result is returned to the frontend.

**Cancellation**

1. The user requests cancellation.
2. The agent invokes `cancel_order`.
3. The application validates the order and user association.
4. Cancellation eligibility is checked.
5. The order is cancelled when the applicable conditions are satisfied.
6. The updated result is returned to the user.

## 7. Commerce Validation and Business Rules

Commerce validation is implemented at the application layer so that business-critical restrictions do not depend solely on AI-generated responses.

### 7.1 Dietary Restrictions

The application supports dietary preferences such as:

- Vegetarian
- Jain
- Eggetarian
- Non-vegetarian

The menu and cart validation logic checks the requested dietary preference before allowing an item to be selected.

### 7.2 Allergen Restrictions

The application supports allergen-aware menu filtering.

Relevant allergen information is checked against dish metadata before cart operations are accepted.

### 7.3 Budget Validation

The application checks applicable budget constraints during menu selection, cart management, and order preview.

A dish or order that violates the applicable budget restriction must not be treated as an eligible selection.

### 7.4 Restaurant Availability

Restaurant availability is checked before allowing relevant commerce operations.

Orders cannot be placed through a restaurant that is not eligible for ordering.

### 7.5 Explicit Order Confirmation

Order placement requires explicit user confirmation.

High-value orders above ₹2,000 require an additional confirmation step.

These checks are handled by the application rather than relying exclusively on the AI agent's interpretation.

## 8. Data Architecture

Twiggy Genie uses structured JSON and CSV datasets as its primary source of restaurant and menu information.

The application also maintains user-specific operational information in in-memory application state.

### 8.1 Dataset Structure

Dataset location:

`data/twiggy_genie_v1/`

| Resource | Count |
|---|---:|
| Restaurants | 120 |
| Dishes | 3,000 |
| Sample user intents | 40 |
| Supported cities | 6 |

Supported cities:

- Bengaluru
- Mumbai
- Delhi
- Hyderabad
- Chennai
- Pune

### 8.2 Restaurant Data

Restaurant records contain information such as:

- Restaurant identifier.
- Restaurant name.
- City.
- Cuisine.
- Description.
- Geographic coordinates.
- Rating.
- Operating hours.
- Availability status.
- Price band.

### 8.3 Dish Data

Dish records contain information such as:

- Dish identifier.
- Restaurant identifier.
- Dish name.
- Vegetarian classification.
- Jain suitability.
- Spice level.
- Allergen information.
- Price.
- Preparation time.
- Rating.

The restaurant identifier connects each dish to its corresponding restaurant.

### 8.4 Application State

In addition to the static datasets, the application maintains operational state such as:

- User profiles.
- Shopping carts.
- Orders.
- Order confirmation information.
- Conversation context.

These application records are stored in memory rather than a persistent production database.

Consequently, the relevant state is reset when the application process restarts.

## 9. Conceptual Data Model

The following entity relationship diagram represents the logical relationships between the dataset records and application-managed state.

It is a conceptual model and does not imply that the application uses a relational database.

```mermaid
erDiagram
    USER_PROFILE ||--o{ CART_ITEM : owns
    USER_PROFILE ||--o{ ORDER : places
    RESTAURANT ||--o{ DISH : offers
    RESTAURANT ||--o{ ORDER : receives
    ORDER ||--|{ ORDER_ITEM : contains
    DISH ||--o{ CART_ITEM : selected
    DISH ||--o{ ORDER_ITEM : referenced
```

### 9.1 Entity Responsibilities

| Entity | Description |
|---|---|
| `USER_PROFILE` | Represents an application user. |
| `RESTAURANT` | Represents a restaurant in the dataset. |
| `DISH` | Represents an individual menu item. |
| `CART_ITEM` | Represents a dish selected for a user's cart. |
| `ORDER` | Represents a confirmed purchase. |
| `ORDER_ITEM` | Represents an individual dish within an order. |

### 9.2 Relationship Explanation

- A user can own multiple cart items.
- A user can place multiple orders.
- A restaurant can offer multiple dishes.
- A restaurant can receive multiple orders.
- An order contains one or more order items.
- A dish can be selected in multiple cart items.
- A dish can be referenced by multiple order items.

These relationships describe the conceptual structure of the application and its data.

## 10. Authentication and Security Architecture

Security is enforced through backend-side authentication and validation.

Key security measures include:

- JWT-based authentication for protected operations.
- Password hashing for account credentials.
- Validation of authenticated user identity.
- User-specific access checks for protected resources.
- Cross-user confirmation isolation.
- Authenticated access to the MCP endpoint.
- Environment-based configuration of API credentials and secrets.
- Dietary, allergen, budget, and order-state validation at the application layer.

### 10.1 Environment Configuration

The application uses environment variables for sensitive configuration.

Examples include:

- `GEMINI_API_KEY`
- `GEMINI_MODEL`
- `JWT_SECRET`
- `MCP_SERVER_URL`

Secrets must not be committed to the public repository.

The `.env` file is intended for local configuration and must remain excluded from version control.

## 11. Evaluation and Testing Architecture

Twiggy Genie includes automated tests and multiple evaluation approaches.

These evaluation results are reported separately because they measure different aspects of application behaviour.

### 11.1 Intent Dataset

The project includes 40 sample user intents covering supported food discovery and commerce interactions.

These intents provide test inputs for evaluating the application.

### 11.2 Offline Deterministic Evaluation

A separate deterministic service-level evaluation executed 25 scenarios.

| Metric | Result |
|---|---:|
| Scenarios executed | 25 |
| Scenarios passed | 22 |
| Scenarios failed | 3 |
| Pass rate | 88% |
| Observed diet/allergen/budget constraint violations | 0 |

### 11.3 Offline Policy Audit

The offline policy audit examined 11,671 safe-menu candidates.

- No diet or allergen violations were detected in that audit.
- A budget-compliant candidate was available for 9 of 10 budget checks.
- One intent had no eligible candidate.

This policy audit is separate from the deterministic 25-scenario evaluation.

### 11.4 Live Gemini Evaluation

The live Gemini evaluation on 27 December 2026 selected 25 scenarios but stopped after 10 executions because the Gemini API quota was exhausted.

| Metric | Result |
|---|---:|
| Intents selected | 25 |
| Intents executed | 10 |
| API requests completed | 9 |
| Quota exhaustion events | 1 |
| Tasks passed | 1 |
| Tasks failed | 1 |
| Tasks unassessed | 7 |
| Intents not executed | 15 |

The live evaluation does not establish a full 25- or 40-intent Gemini task-success rate.

## 12. Deployment Architecture

The application is deployed using Render.

**Live application**

`https://twiggy-genie-build.onrender.com`

**Authenticated MCP endpoint**

`https://twiggy-genie-build.onrender.com/mcp/`

The backend and MCP functionality are hosted through the deployed application.

The MCP endpoint requires authentication. Opening the endpoint directly in a browser without an authentication token returns an authentication-required response. This is expected behaviour for a protected MCP endpoint.

The deployed MCP initialize handshake was verified using an authenticated evaluation token. The verification returned:

- HTTP 200.
- `text/event-stream` response.
- MCP protocol version `2025-03-26`.
- An MCP session identifier.

This confirms that the authenticated MCP initialization endpoint is reachable. It does not claim that every external MCP client has been independently tested.

## 13. Known Limitations

- User accounts, carts, orders, and conversation state are stored in memory.
- In-memory application state is reset when the backend process restarts.
- Gemini functionality depends on API quota and provider availability.
- Chat responses are not streamed.
- The application does not use a persistent relational database for operational state.
- The evaluation results represent separate test methods and should not be combined into a single success rate.
- A successful HTTP response does not necessarily indicate successful completion of the requested user task.
- Free hosting may introduce a wake-up delay after inactivity.

## 14. Project Summary

Twiggy Genie combines natural-language AI interaction with structured commerce operations through an authenticated MCP architecture.

The system separates AI-based request understanding from application-side business validation. This design allows the assistant to interpret user requests while keeping important commerce restrictions, authentication checks, and order confirmation requirements under backend control.

The project demonstrates:

- FastAPI backend development.
- Gemini-powered natural-language interaction.
- Authenticated Streamable HTTP MCP integration.
- Structured tool-based commerce workflows.
- Dataset-driven restaurant and menu discovery.
- Dietary and allergen-aware validation.
- Cart and order lifecycle management.
- Application security and evaluation practices.
