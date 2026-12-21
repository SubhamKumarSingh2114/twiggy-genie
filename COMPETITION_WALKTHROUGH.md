# Twiggy Genie — 20-Minute Competition Walkthrough Guide

## 0–2 Minutes: Problem & Solution
- **Demonstrate**: Landing page (`/`) and high-level flow.
- **Explain**: Users want to order food naturally ("spicy veg under ₹300, no peanuts") from any AI assistant, without letting the AI bypass dietary, allergen, or payment rules.
- **Judge Q&A**: *Why MCP?* MCP lets external AI clients (like MCP Inspector or Claude) use the exact same authenticated 8-tool commerce layer as our own Genie agent.

## 2–5 Minutes: Architecture & Tech Stack
- **Demonstrate**: `ARCHITECTURE.md` diagram.
- **Explain**: Next.js (TypeScript + Tailwind) frontend, FastAPI + SQLAlchemy 2.x + Alembic backend, official `mcp` Python SDK (`2.4.0`) at `/mcp`, and `google-genai` (`gemini-2.5-flash`).

## 5–9 Minutes: Commerce API & Database
- **Demonstrate**: `/restaurants`, `/restaurants/R001`, `/cart`, and `backend/app/data/importer.py`.
- **Explain**: 120 restaurants and 3,000 dishes imported idempotently with original IDs (`R001`–`R120`, `D0001`–`D3000`). ETA uses Haversine distance + dish `prep_minutes`.

## 9–12 Minutes: MCP Server & 8 Tools
- **Demonstrate**: `backend/app/mcp_server/server.py` and `test_phase4_task1.py`.
- **Explain**: Streamable HTTP at `/mcp`, Bearer JWT middleware with `ContextVar` isolation, `TransportSecuritySettings`, and the exact 8 tools delegating to shared services.

## 12–15 Minutes: Genie AI Agent
- **Demonstrate**: `/chat` and `backend/app/agent/agent_service.py`.
- **Explain**: Agent connects to `/mcp` using `streamable_http_client` with the user's JWT, persists multi-turn `Conversation` and `ConversationMessage` in the DB, and enforces `MAX_TOOL_ROUNDS = 6`.

## 15–17 Minutes: Security, Confirmation & Guardrails
- **Demonstrate**: `test_phase6_adversarial.py` and `test_phase3_task2.py`.
- **Explain**: Two-phase confirmation (`preview_order` -> single-use `confirmation_id` -> `place_order`), `₹2,000` high-value two-step confirmation, and prompt-injection defense (`R023` `"221B Baker Street"`).

## 17–20 Minutes: Testing, Evaluation & Limitations
- **Demonstrate**: `pytest -v` (31 passing tests) and `backend/evaluation/runner.py`.
- **Explain**: 31 automated tests cover DB, auth, commerce, MCP, agent state machine, adversarial guardrails, and evaluation checkers. Live 25-intent Gemini evaluation and public deployment are pending `GEMINI_API_KEY` and hosting setup.
