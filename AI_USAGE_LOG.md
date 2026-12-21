# AI Usage Log — Twiggy Genie

## 1. Areas Where AI Tools Assisted
- Scaffolding FastAPI routers, SQLAlchemy 2.x models, Alembic migrations, and Next.js TypeScript pages.
- Implementing the MCP Streamable HTTP server (`mcp 2.4.0`), `google-genai` agent loop, and Pytest suites.
- Writing documentation (`README.md`, `ARCHITECTURE.md`, `COMPETITION_WALKTHROUGH.md`).

## 2. How Generated Code Was Reviewed & Tested
- **Backend**: Verified with `.\.venv\Scripts\python.exe -m pytest -v` (**31 passed, 0 failed**).
- **Alembic**: Verified `upgrade head`, `downgrade`, and `upgrade head` on a temporary SQLite database.
- **Frontend**: Verified with `npx.cmd tsc --noEmit`, `npm.cmd run lint`, and `npm.cmd run build` (all 12 routes built cleanly).
- **Git Security**: Verified `.gitignore` rules with `git check-ignore -v`.

## 3. What Remains Unverified (Requires Developer Confirmation)
- Live 25-intent evaluation with a real `GEMINI_API_KEY` (`scripts/run_evaluation.py --limit 25`).
- Public deployment to Vercel (frontend), Render (backend + `/mcp`), and managed PostgreSQL.
- External MCP Inspector connection against the deployed `/mcp` URL.
