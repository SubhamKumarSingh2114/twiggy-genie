import asyncio
import json
from datetime import timedelta
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import app.db.session as db_session_module
from app.core.security import create_access_token
from app.data.importer import import_official_dataset
from app.db.session import Base, get_db
from app.main import app
from app.mcp_server.server import mcp as mcp_server
from app.models import Dish, Restaurant

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


@pytest_asyncio.fixture
async def session_maker(tmp_path):
    db_file = tmp_path / "test_phase4_task1.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}", echo=False, connect_args={"timeout": 30}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)
    async with maker() as session:
        await import_official_dataset(session)

    orig_maker = db_session_module.AsyncSessionLocal
    db_session_module.AsyncSessionLocal = maker
    yield maker
    db_session_module.AsyncSessionLocal = orig_maker
    await engine.dispose()


@pytest_asyncio.fixture
async def client(session_maker):
    async def override_get_db():
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://localhost:8000") as ac:
        yield ac
    app.dependency_overrides.clear()


async def _get_token(client: AsyncClient, diet="veg", allergens=None, city="Bengaluru", budget=5000):
    res = await client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert res.status_code == 200
    return res.json()["token"]


def _parse_sse_or_json(resp) -> dict:
    text = resp.text
    if resp.headers.get("content-type", "").startswith("application/json"):
        return resp.json()
    for line in text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[6:])
    raise AssertionError(f"Unexpected MCP response ({resp.status_code}): {text}")


@pytest.mark.asyncio
async def test_mcp_auth_discovery_security_and_end_to_end(client: AsyncClient, session_maker):
    async with mcp_server.session_manager.run():
        # 1. Missing, invalid, and expired bearer tokens
        assert (await client.post("/mcp/", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})).status_code == 401
        assert (
            await client.post(
                "/mcp/",
                headers={"Authorization": "Bearer invalid.token.here"},
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            )
        ).status_code == 401
        exp = create_access_token(user_id=1, expires_delta=timedelta(minutes=-5))
        assert (
            await client.post(
                "/mcp/",
                headers={"Authorization": f"Bearer {exp}"},
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            )
        ).status_code == 401

        # 2. Unapproved Host header rejected (DNS rebinding protection)
        token1 = await _get_token(client, diet="veg", allergens=["peanut"])
        token2 = await _get_token(client, diet="veg", allergens=[])
        bad_host = await client.post(
            "/mcp/",
            headers={
                "Authorization": f"Bearer {token1}",
                "Host": "evil.example.com",
                "Accept": "application/json, text/event-stream",
            },
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        assert bad_host.status_code == 421

        # 3. Initialize + tools/list (exact 8 tools)
        headers = {
            "Authorization": f"Bearer {token1}",
            "Accept": "application/json, text/event-stream",
        }
        init_resp = await client.post(
            "/mcp/",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest-mcp", "version": "1.0"},
                },
            },
        )
        assert init_resp.status_code == 200
        sid = init_resp.headers.get("mcp-session-id")
        if sid:
            headers["mcp-session-id"] = sid
        await client.post("/mcp/", headers=headers, json={"jsonrpc": "2.0", "method": "notifications/initialized"})

        list_resp = await client.post(
            "/mcp/",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        )
        assert list_resp.status_code == 200
        tools = _parse_sse_or_json(list_resp)["result"]["tools"]
        assert len(tools) == 8
        assert {t["name"] for t in tools} == EXPECTED_TOOLS

        async def mcp_call(token: str, tool_name: str, arguments: dict, req_id: int = 10):
            h = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}
            ir = await client.post(
                "/mcp/",
                headers=h,
                json={
                    "jsonrpc": "2.0",
                    "id": 0,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {},
                        "clientInfo": {"name": "pytest", "version": "1.0"},
                    },
                },
            )
            s = ir.headers.get("mcp-session-id")
            if s:
                h["mcp-session-id"] = s
            await client.post("/mcp/", headers=h, json={"jsonrpc": "2.0", "method": "notifications/initialized"})
            resp = await client.post(
                "/mcp/",
                headers=h,
                json={"jsonrpc": "2.0", "id": req_id, "method": "tools/call", "params": {"name": tool_name, "arguments": arguments}},
            )
            return _parse_sse_or_json(resp)

        # 4. End-to-end 8-tool flow
        sr = await mcp_call(token1, "search_restaurants", {"city": "Bengaluru"})
        assert not sr["result"].get("isError", False)

        async with session_maker() as db:
            rows = (
                await db.execute(
                    select(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
                    .where(Restaurant.is_open.is_(True), Dish.veg_type == "veg")
                )
            ).scalars().all()
            safe_dish = next(d for d in rows if "peanut" not in d.allergens)

        gm = await mcp_call(token1, "get_menu", {"restaurant_id": safe_dish.restaurant_id})
        assert not gm["result"].get("isError", False)

        ac = await mcp_call(token1, "add_to_cart", {"dish_id": safe_dish.id, "quantity": 1})
        assert not ac["result"].get("isError", False)

        # Concurrent two-user view_cart isolation
        vc1, vc2 = await asyncio.gather(
            mcp_call(token1, "view_cart", {}),
            mcp_call(token2, "view_cart", {}),
        )
        c1 = json.loads(vc1["result"]["content"][0]["text"])
        c2 = json.loads(vc2["result"]["content"][0]["text"])
        assert len(c1["items"]) == 1
        assert len(c2["items"]) == 0

        po = await mcp_call(token1, "preview_order", {})
        conf_id = json.loads(po["result"]["content"][0]["text"])["confirmation_id"]

        pl = await mcp_call(token1, "place_order", {"confirmation_id": conf_id})
        order_id = json.loads(pl["result"]["content"][0]["text"])["order_id"]

        tr = await mcp_call(token1, "track_order", {"order_id": order_id})
        assert not tr["result"].get("isError", False)

        tr_other = await mcp_call(token2, "track_order", {"order_id": order_id})
        assert tr_other["result"].get("isError", False) is True

        ca = await mcp_call(token1, "cancel_order", {"order_id": order_id, "reason": "Test"})
        assert not ca["result"].get("isError", False)
