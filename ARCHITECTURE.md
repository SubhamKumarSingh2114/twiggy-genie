# Twiggy Genie — Architecture

## 1. System Architecture
```mermaid
flowchart LR
    MCPClient["External MCP Client (e.g. MCP Inspector)"] -->|Streamable HTTP /mcp + Bearer JWT| MCP["Twiggy MCP Server (mcp 2.4.0)"]
    Browser["User Browser (Next.js)"] -->|REST + Bearer JWT| API["FastAPI Commerce API"]
    Browser -->|POST /api/agent/chat| Agent["Genie AI Agent (google-genai)"]
    Agent -->|Streamable HTTP + User JWT| MCP
    MCP --> Services["Shared Commerce Services & Guardrails"]
    API --> Services
    Services --> DB["PostgreSQL / SQLite (SQLAlchemy 2.x + Alembic)"]
```

## 2. Confirmation State Machine
```mermaid
stateDiagram-v2
    [*] --> NONE
    NONE --> AWAITING_ORDER_CONFIRMATION: preview_order
    AWAITING_ORDER_CONFIRMATION --> CONFIRMED: explicit yes (<= ₹2,000)
    AWAITING_ORDER_CONFIRMATION --> AWAITING_HIGH_VALUE_CONFIRMATION: explicit yes (> ₹2,000)
    AWAITING_HIGH_VALUE_CONFIRMATION --> CONFIRMED: second explicit yes
    AWAITING_ORDER_CONFIRMATION --> NONE: reject / cart modified / new preview
    AWAITING_HIGH_VALUE_CONFIRMATION --> NONE: reject / cart modified
    CONFIRMED --> NONE: place_order succeeds
```

## 3. Order Lifecycle Simulator
`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`  
- Managed in FastAPI `lifespan` via `LifecycleSimulator` (`ORDER_LIFECYCLE_INTERVAL_SECONDS = 5.0`).
- Uses conditional `UPDATE ... WHERE id = :id AND status = :current_status` so concurrent workers cannot double-advance an order.
- Cancelled orders (`PLACED`, `ACCEPTED`, `PREPARING` -> `CANCELLED`) never advance.

## 4. Security & Guardrails
- **Backend-Enforced**: Diet (`veg`, `jain`, `eggetarian`, `nonveg`), allergen conflict (conservative on `None`), closed-restaurant rejection, one-restaurant-per-cart, DB-sourced pricing, atomic single-use `OrderConfirmation`, and `₹2,000` high-value acknowledgement.
- **MCP Transport**: `BearerAuthMCPMiddleware` validates JWTs and resets `ContextVar` in `finally`; `TransportSecuritySettings` restricts `allowed_hosts` and `allowed_origins`.
