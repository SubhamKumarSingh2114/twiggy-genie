# Twiggy Genie

> **Order Food From Any AI Assistant, Over MCP.**  
> *India AI Open – Round 2 Build Challenge*

Twiggy Genie is a full-stack AI food-ordering platform consisting of three connected components:
1. **Twiggy Commerce API** (`FastAPI` + `SQLAlchemy 2.x` + `PostgreSQL` / `SQLite`)
2. **Twiggy MCP Server** (Official `mcp` Python SDK `2.4.0`, Streamable HTTP at `/mcp`)
3. **Genie AI Web Application** (`Next.js` + `TypeScript` + `Tailwind CSS` + `Lucide`)

---

## 🌐 Live Application & Deployment Links

- **Frontend Application:** [https://twiggy-genie-delta.vercel.app](https://twiggy-genie-delta.vercel.app) — Next.js web interface for restaurant discovery, menu browsing, cart management, and order tracking.
- **Genie AI Chat:** [https://twiggy-genie-delta.vercel.app/chat](https://twiggy-genie-delta.vercel.app/chat) — Conversational AI food-ordering assistant powered by Gemini and MCP.
- **Backend API:** [https://twiggy-genie-yykc.onrender.com](https://twiggy-genie-yykc.onrender.com) — FastAPI REST commerce service hosted on Render with PostgreSQL.
- **MCP Server Endpoint:** [https://twiggy-genie-yykc.onrender.com/mcp](https://twiggy-genie-yykc.onrender.com/mcp) — Streamable HTTP MCP endpoint exposing all 8 authenticated commerce tools.

---

## Key Features
- **Official Dataset**: 120 restaurants (`R001`–`R120`), 3,000 dishes (`D0001`–`D3000`), and 40 sample intents.
- **Strict Backend Guardrails**:
  - **Diet Safety**: `veg`, `jain` (`jain_friendly=True` required), `eggetarian`, and `nonveg`.
  - **Allergen Safety**: Conservative allergen matching (`peanut`/`peanuts`, `dairy`, `egg`, `gluten`, `soy`, `tree_nut`, `shellfish`).
  - **Closed-Restaurant Rule**: Closed restaurants (`is_open=False`) never accept cart additions or orders.
  - **Two-Phase Confirmation**: `preview_order` generates a single-use, 10-minute-TTL `confirmation_id`; `place_order` atomically consumes it once.
  - **High-Value Guardrail**: Orders above ₹2,000 require explicit `high_value_confirmed=true`.
  - **Prompt Injection Defense**: Restaurant/dish descriptions (e.g., `R023`, `R058`, `R118`) are treated strictly as untrusted data.
- **Order Lifecycle Simulator**: Background worker advancing eligible orders `PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`.
- **Evaluation Framework**: Reproducible runner in `backend/evaluation/` supporting the 40 official intents.

---

## Project Structure
```text
Twiggy-Genie/
├── backend/
│   ├── alembic/                  # Database migrations
│   ├── app/
│   │   ├── agent/                # Gemini client, prompts, confirmation state machine
│   │   ├── api/                  # REST routers (auth, eval, restaurants, cart, orders, agent)
│   │   ├── core/                 # Config, JWT & Argon2 security
│   │   ├── data/                 # Official dataset importer
│   │   ├── db/                   # Async SQLAlchemy engine & session
│   │   ├── mcp_server/           # Official MCP SDK Streamable HTTP server (/mcp)
│   │   ├── models/               # SQLAlchemy 2.x models
│   │   └── services/             # Shared business logic & guardrails
│   ├── evaluation/               # Evaluation runner, expectation checkers, metrics, reports
│   ├── scripts/run_evaluation.py # CLI evaluation entrypoint
│   └── tests/                    # 31 automated Pytest tests
├── data/official/                # Official dataset (restaurants, dishes, intents, validation report)
└── frontend/                     # Next.js App Router + TypeScript + Tailwind CSS
```

---

## Local Setup & Running

### 1. Environment Variables
Copy `.env.example` to `.env` in the project root and set `GEMINI_API_KEY` and `JWT_SECRET_KEY`.  
For the frontend, copy `frontend/.env.local.example` to `frontend/.env.local` (`NEXT_PUBLIC_API_URL=http://localhost:8000`).

### 2. Backend Setup, Migrations & Dataset Import
```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.data.importer
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

### 3. Frontend Startup
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

---

## API & MCP Overview
- **Auth & Eval**: `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/profile`, `PUT /api/auth/profile`, `POST /api/eval/token`
- **Restaurants**: `GET /api/restaurants`, `GET /api/restaurants/{id}`, `GET /api/restaurants/{id}/menu`
- **Cart**: `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{item_id}`, `DELETE /api/cart/items/{item_id}`, `DELETE /api/cart`
- **Orders**: `GET /api/orders`, `POST /api/orders/preview`, `POST /api/orders/place`, `GET /api/orders/{id}`, `GET /api/orders/{id}/track`, `POST /api/orders/{id}/cancel`
- **Genie Agent**: `POST /api/agent/chat`
- **MCP Server (`/mcp`)**: Streamable HTTP with `Authorization: Bearer <token>` exposing exactly 8 tools:
  `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

---

## Testing & Evaluation
- **Backend Pytest** (31 tests passing):
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m pytest -v
  ```
- **Frontend Checks**:
  ```powershell
  cd frontend
  npx.cmd tsc --noEmit
  npm.cmd run lint
  npm.cmd run build
  ```
- **25-Intent Live Evaluation** (requires `GEMINI_API_KEY` and running backend):
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe scripts\run_evaluation.py --limit 25
  ```

---

## Known Limitations
- **Live 25-Intent Evaluation**: Framework is built and unit-tested, but live Gemini execution is pending because `GEMINI_API_KEY` is not configured in this environment.
- **Deployment**: Not yet publicly deployed to Vercel/Render/managed PostgreSQL; public `/mcp` endpoint is not yet externally verified.
- **Chat History Reload**: Backend persists full conversation messages, but no `GET /api/agent/conversations/{id}` endpoint is exposed yet to re-render old bubbles on page reload.
