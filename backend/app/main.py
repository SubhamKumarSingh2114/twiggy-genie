from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.agent import router as agent_router
from app.api.auth import router as auth_router
from app.api.cart import router as cart_router
from app.api.eval import router as eval_router
from app.api.orders import router as orders_router
from app.api.restaurants import router as restaurants_router
from app.core.config import settings
from app.data.importer import import_official_dataset, verify_import
from app.db.session import AsyncSessionLocal, Base, engine
from app.mcp_server.server import get_mcp_asgi_app, mcp as mcp_server
from app.services.lifecycle_simulator import LifecycleSimulator

simulator = LifecycleSimulator(AsyncSessionLocal)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        counts = await verify_import(session)
        if counts["restaurants"] == 0:
            await import_official_dataset(session)
    simulator.start()
    async with mcp_server.session_manager.run():
        try:
            yield
        finally:
            await simulator.stop()


app = FastAPI(title="Twiggy Genie API", version="0.1.0", lifespan=lifespan)

_cors_origins = list(
    dict.fromkeys(
        o.strip()
        for o in [settings.FRONTEND_URL, "http://localhost:3000", "http://127.0.0.1:3000"]
        if o and o.strip()
    )
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth_router)
app.include_router(eval_router)
app.include_router(restaurants_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(agent_router)
app.mount("/mcp", get_mcp_asgi_app())


@app.get("/health")
async def health():
    return {"status": "ok"}
