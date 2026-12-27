\# Twiggy Genie – Architecture and Data Model



\## 1. System Overview



Twiggy Genie is a food-ordering application built using FastAPI, a web frontend, an authenticated Streamable HTTP MCP server, and a Gemini-powered natural-language agent.



\## 2. Architecture Diagram



```mermaid

flowchart TD

&#x20;   U\[User] --> FE\[Genie Web Frontend]

&#x20;   FE --> API\[FastAPI Application]

&#x20;   API --> AUTH\[JWT Authentication]

&#x20;   API --> AGENT\[Gemini Agent]

&#x20;   AGENT --> CLIENT\[MCP Client]

&#x20;   CLIENT --> MCP\[Streamable HTTP MCP Server]

&#x20;   MCP --> TOOLS\[Commerce MCP Tools]

&#x20;   TOOLS --> DATA\[JSON Restaurant and Dish Datasets]

&#x20;   TOOLS --> CART\[Cart Management]

&#x20;   TOOLS --> ORDERS\[Order Lifecycle]

&#x20;   API --> PROFILE\[User Profile and Conversation State]

&#x20;   AGENT --> GEMINI\[Google Gemini API]




















































## System Architecture

![Twiggy Genie System Architecture](twiggy-system-architecture.png)

## Conceptual Data Model

Logical relationships between the JSON datasets and in-memory application state (not actual database tables).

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
