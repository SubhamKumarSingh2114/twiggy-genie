# Render & Vercel Deployment Guide — Twiggy Genie

## 1. Render Backend Service (`twiggy-genie-api`)
- **Repository**: `SubhamKumarSingh2114/twiggy-genie`
- **Branch**: `main`
- **Root Directory**: `backend`
- **Runtime**: `Python 3`
- **Build Command**: `pip install -r requirements.txt`
- **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path**: `/health`

### Required Render Environment Variables (Names Only)
| Variable | Purpose |
| :--- | :--- |
| `DATABASE_URL` | Internal Database URL from `twiggy-genie-db` (normalized automatically to `postgresql+asyncpg://`) |
| `JWT_SECRET_KEY` | Strong random secret for signing JWT access tokens |
| `GEMINI_API_KEY` | Google Gemini API key for the Genie AI agent |
| `ENVIRONMENT` | Set to `production` |
| `FRONTEND_URL` | Vercel frontend URL (e.g. `https://twiggy-genie.vercel.app`) for CORS |
| `BACKEND_URL` | Render backend URL (e.g. `https://twiggy-genie-api.onrender.com`) |
| `MCP_ALLOWED_HOSTS` | Comma-separated hostnames for `/mcp` DNS-rebinding protection (e.g. `twiggy-genie-api.onrender.com`) |
| `MCP_ALLOWED_ORIGINS` | Comma-separated allowed origins for `/mcp` |

### Post-Deploy Database Initialization (Run Once in Render Shell)
```bash
python -m alembic upgrade head
python -m app.data.importer
```

---

## 2. Vercel Frontend (`frontend`)
- **Root Directory**: `frontend`
- **Framework Preset**: `Next.js`
- **Required Environment Variable**: `NEXT_PUBLIC_API_URL` = `https://twiggy-genie-api.onrender.com`
