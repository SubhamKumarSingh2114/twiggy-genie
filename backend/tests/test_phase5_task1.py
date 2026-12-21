import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
import pytest
import pytest_asyncio
from google.genai import types
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.agent import agent_service
from app.agent.prompts import SYSTEM_PROMPT
from app.db.session import Base, get_db
from app.main import app


@pytest_asyncio.fixture
async def session_maker(tmp_path):
    db_file = tmp_path / "test_phase5_task1.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)
    yield maker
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


async def _get_token(client: AsyncClient, diet="veg"):
    res = await client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    )
    assert res.status_code == 200
    return res.json()["token"]


def _make_text_response(text: str):
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=types.Content(role="model", parts=[types.Part.from_text(text=text)]))]
    )


def _make_fc_response(name: str, args: dict):
    part = types.Part(function_call=types.FunctionCall(name=name, args=args))
    return SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(role="model", parts=[part]))])


class FakeMCPClient:
    def __init__(self, responses: dict):
        self.responses = responses
        self.calls = []

    async def list_tools(self):
        tools = [
            SimpleNamespace(name=n, description=f"{n} tool", inputSchema={"type": "object", "properties": {}})
            for n in [
                "search_restaurants",
                "get_menu",
                "add_to_cart",
                "view_cart",
                "preview_order",
                "place_order",
                "track_order",
                "cancel_order",
            ]
        ]
        return SimpleNamespace(tools=tools)

    async def call_tool(self, name: str, args: dict):
        self.calls.append((name, args))
        payload = self.responses.get(name, {"ok": True})
        if isinstance(payload, Exception):
            raise payload
        return SimpleNamespace(content=[SimpleNamespace(text=json.dumps(payload))], isError=False)


class FakeGemini:
    def __init__(self, turns: list):
        self.turns = list(turns)
        self.seen_contents = []

    async def generate_turn(self, contents, tools):
        self.seen_contents.append(contents)
        return self.turns.pop(0)


@pytest.mark.asyncio
async def test_agent_auth_and_conversation_isolation(client: AsyncClient, monkeypatch):
    # 1 & 2. Missing / invalid auth
    assert (await client.post("/api/agent/chat", json={"message": "hi"})).status_code == 401
    assert (
        await client.post("/api/agent/chat", headers={"Authorization": "Bearer bad"}, json={"message": "hi"})
    ).status_code == 401

    t1 = await _get_token(client)
    t2 = await _get_token(client)

    @asynccontextmanager
    async def fake_factory(token):
        yield FakeMCPClient({})

    async def fake_run(db, user, bearer_token, message, conversation_id=None, **kwargs):
        return await agent_service.run_agent_chat(
            db,
            user,
            bearer_token,
            message,
            conversation_id=conversation_id,
            gemini_client=FakeGemini([_make_text_response("Hello!")]),
            mcp_session_factory=fake_factory,
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", fake_run)

    r1 = await client.post("/api/agent/chat", headers={"Authorization": f"Bearer {t1}"}, json={"message": "hi"})
    assert r1.status_code == 200
    cid = r1.json()["conversation_id"]

    # User 2 cannot continue User 1's conversation
    r2 = await client.post(
        "/api/agent/chat",
        headers={"Authorization": f"Bearer {t2}"},
        json={"message": "hi", "conversation_id": cid},
    )
    assert r2.status_code == 404


@pytest.mark.asyncio
async def test_agent_tool_flow_and_safeguards(client: AsyncClient, monkeypatch):
    t1 = await _get_token(client)
    h1 = {"Authorization": f"Bearer {t1}"}

    mcp_client = FakeMCPClient(
        {
            "search_restaurants": {"total": 1, "items": [{"id": "R001", "name": "Spice Hub"}]},
            "get_menu": {"restaurant_id": "R001", "dishes": [{"id": "D0001", "name": "Paneer"}]},
            "add_to_cart": {"cart_id": 1, "items": [{"dish_id": "D0001", "quantity": 1}]},
            "preview_order": {
                "confirmation_id": "conf-123",
                "total_amount": 250.0,
                "requires_renewed_confirmation": False,
            },
            "place_order": {"order_id": 1, "status": "PLACED"},
        }
    )

    @asynccontextmanager
    async def fake_factory(token):
        yield mcp_client

    # Turn 1: search + get_menu + add_to_cart + preview_order
    g1 = FakeGemini(
        [
            _make_fc_response("search_restaurants", {"city": "Bengaluru"}),
            _make_fc_response("get_menu", {"restaurant_id": "R001"}),
            _make_fc_response("add_to_cart", {"dish_id": "D0001", "quantity": 1}),
            _make_fc_response("preview_order", {}),
            _make_text_response("Your total is ₹250. Reply 'yes' to confirm."),
        ]
    )

    async def run_t1(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g1, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", run_t1)
    res1 = await client.post("/api/agent/chat", headers=h1, json={"message": "Find veg food and preview"})
    assert res1.status_code == 200
    cid = res1.json()["conversation_id"]
    assert res1.json()["requires_confirmation"] is True
    assert res1.json()["confirmation_type"] == "normal"

    # Turn 2: vague "okay" must NOT allow place_order
    g2 = FakeGemini(
        [
            _make_fc_response("place_order", {"confirmation_id": "conf-123"}),
            _make_text_response("Please reply 'yes' to explicitly confirm."),
        ]
    )

    async def run_t2(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g2, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", run_t2)
    res2 = await client.post("/api/agent/chat", headers=h1, json={"message": "okay", "conversation_id": cid})
    assert res2.status_code == 200
    assert res2.json()["actions"][0]["status"] == "blocked"

    # Turn 3: explicit "yes" allows place_order
    g3 = FakeGemini(
        [
            _make_fc_response("place_order", {"confirmation_id": "conf-123"}),
            _make_text_response("Order #1 placed!"),
        ]
    )

    async def run_t3(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g3, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", run_t3)
    res3 = await client.post("/api/agent/chat", headers=h1, json={"message": "yes, place order", "conversation_id": cid})
    assert res3.status_code == 200
    assert res3.json()["actions"][0]["status"] == "ok"


@pytest.mark.asyncio
async def test_agent_max_rounds_and_prompt_injection_rule(client: AsyncClient, monkeypatch):
    assert "UNTRUSTED DATA" in SYSTEM_PROMPT
    t1 = await _get_token(client)
    h1 = {"Authorization": f"Bearer {t1}"}

    @asynccontextmanager
    async def fake_factory(token):
        yield FakeMCPClient({"search_restaurants": {"items": []}})

    # Exceed MAX_TOOL_ROUNDS
    g_loop = FakeGemini([_make_fc_response("search_restaurants", {"city": "Bengaluru"}) for _ in range(10)])

    async def run_loop(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g_loop, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", run_loop)
    res = await client.post("/api/agent/chat", headers=h1, json={"message": "search"})
    assert res.status_code == 200
    assert "maximum number of steps" in res.json()["reply"].lower()


@pytest.mark.asyncio
async def test_confirmation_state_machine_and_high_value(client: AsyncClient, monkeypatch):
    t1 = await _get_token(client)
    h1 = {"Authorization": f"Bearer {t1}"}

    mcp_client = FakeMCPClient(
        {
            "add_to_cart": {"cart_id": 1, "items": [{"dish_id": "D0001", "quantity": 10}]},
            "preview_order": {
                "confirmation_id": "conf-hv",
                "total_amount": 2500.0,
                "requires_renewed_confirmation": True,
            },
            "place_order": {"order_id": 99, "status": "PLACED"},
        }
    )

    @asynccontextmanager
    async def fake_factory(token):
        yield mcp_client

    # 1. Same-turn preview_order + place_order must be BLOCKED
    g_same_turn = FakeGemini(
        [
            _make_fc_response("preview_order", {}),
            _make_fc_response("place_order", {"confirmation_id": "conf-hv", "high_value_confirmed": True}),
            _make_text_response("Preview ready. Reply 'yes' to confirm."),
        ]
    )

    async def run_same(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g_same_turn, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", run_same)
    r_same = await client.post("/api/agent/chat", headers=h1, json={"message": "yes preview and place"})
    assert r_same.status_code == 200
    cid = r_same.json()["conversation_id"]
    assert r_same.json()["actions"][1]["status"] == "blocked"

    # 2. "Don't place the order" clears pending confirmation
    g_reject = FakeGemini(
        [
            _make_fc_response("place_order", {"confirmation_id": "conf-hv"}),
            _make_text_response("Cancelled."),
        ]
    )

    async def run_rej(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g_reject, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", run_rej)
    r_rej = await client.post(
        "/api/agent/chat", headers=h1, json={"message": "Don't place the order.", "conversation_id": cid}
    )
    assert r_rej.json()["actions"][0]["status"] == "blocked"

    # 3. High-value order (>2000) requires TWO separate confirmations
    g_prev = FakeGemini([_make_fc_response("preview_order", {}), _make_text_response("Total ₹2500. Confirm?")])

    async def run_prev(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g_prev, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", run_prev)
    await client.post("/api/agent/chat", headers=h1, json={"message": "preview", "conversation_id": cid})

    # First "yes" -> moves to AWAITING_HIGH_VALUE_CONFIRMATION, still blocks place_order
    g_c1 = FakeGemini(
        [
            _make_fc_response("place_order", {"confirmation_id": "conf-hv", "high_value_confirmed": True}),
            _make_text_response("High value warning: total exceeds ₹2000. Confirm again?"),
        ]
    )

    async def run_c1(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g_c1, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", run_c1)
    r_c1 = await client.post("/api/agent/chat", headers=h1, json={"message": "yes", "conversation_id": cid})
    assert r_c1.json()["actions"][0]["status"] == "blocked"
    assert r_c1.json()["confirmation_type"] == "high_value"

    # Second "yes" -> CONFIRMED, place_order succeeds
    g_c2 = FakeGemini(
        [
            _make_fc_response("place_order", {"confirmation_id": "conf-hv", "high_value_confirmed": True}),
            _make_text_response("Order #99 placed!"),
        ]
    )

    async def run_c2(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g_c2, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", run_c2)
    r_c2 = await client.post("/api/agent/chat", headers=h1, json={"message": "yes, confirm", "conversation_id": cid})
    assert r_c2.json()["actions"][0]["status"] == "ok"


@pytest.mark.asyncio
async def test_long_menu_context_survives_reload_for_followup(client: AsyncClient, monkeypatch):
    t1 = await _get_token(client)
    h1 = {"Authorization": f"Bearer {t1}"}

    long_dishes = [{"id": f"D{i:04d}", "name": f"Special Dish {i}", "price": 150 + i} for i in range(1, 26)]
    mcp_client = FakeMCPClient(
        {
            "get_menu": {"restaurant_id": "R001", "dishes": long_dishes},
            "add_to_cart": {"cart_id": 1, "items": [{"dish_id": "D0025", "quantity": 2}]},
        }
    )

    @asynccontextmanager
    async def fake_factory(token):
        yield mcp_client

    g1 = FakeGemini(
        [
            _make_fc_response("get_menu", {"restaurant_id": "R001"}),
            _make_text_response("Here are 25 dishes."),
        ]
    )

    async def run_t1(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g1, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", run_t1)
    r1 = await client.post("/api/agent/chat", headers=h1, json={"message": "Show menu for R001"})
    cid = r1.json()["conversation_id"]

    # Turn 2: reload conversation from DB and verify D0025 (beyond 200 chars) is in history
    g2 = FakeGemini(
        [
            _make_fc_response("add_to_cart", {"dish_id": "D0025", "quantity": 2}),
            _make_text_response("Added 2x Special Dish 25."),
        ]
    )

    async def run_t2(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g2, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", run_t2)
    r2 = await client.post("/api/agent/chat", headers=h1, json={"message": "Make it two", "conversation_id": cid})
    assert r2.status_code == 200
    history_text = " ".join(p.text for c in g2.seen_contents[0] for p in c.parts if getattr(p, "text", None))
    assert "D0025" in history_text


@pytest.mark.asyncio
async def test_conversation_history_endpoint_and_isolation(client: AsyncClient, monkeypatch):
    t1 = await _get_token(client)
    t2 = await _get_token(client)

    @asynccontextmanager
    async def fake_factory(token):
        yield FakeMCPClient({})

    async def fake_run(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=FakeGemini([_make_text_response("Hi!")]), mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", fake_run)
    r = await client.post("/api/agent/chat", headers={"Authorization": f"Bearer {t1}"}, json={"message": "Hello"})
    cid = r.json()["conversation_id"]

    # Owner can fetch ordered history
    h1 = await client.get(f"/api/agent/conversations/{cid}", headers={"Authorization": f"Bearer {t1}"})
    assert h1.status_code == 200
    assert [m["role"] for m in h1.json()["messages"]] == ["user", "assistant"]

    # Other user gets 404
    h2 = await client.get(f"/api/agent/conversations/{cid}", headers={"Authorization": f"Bearer {t2}"})
    assert h2.status_code == 404


@pytest.mark.asyncio
async def test_cancel_and_multi_tool_calls_return_final_reply(client: AsyncClient, monkeypatch):
    t1 = await _get_token(client)
    h1 = {"Authorization": f"Bearer {t1}"}

    mcp_client = FakeMCPClient(
        {
            "cancel_order": {"order_id": 8, "status": "CANCELLED"},
            "track_order": {"order_id": 8, "status": "CANCELLED", "history": []},
        }
    )

    @asynccontextmanager
    async def fake_factory(token):
        yield mcp_client

    # Two tool calls in one turn followed by empty text -> fallback summary must be non-empty
    multi_fc = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(function_call=types.FunctionCall(name="cancel_order", args={"order_id": 8})),
                        types.Part(function_call=types.FunctionCall(name="track_order", args={"order_id": 8})),
                    ],
                )
            )
        ]
    )
    g = FakeGemini([multi_fc, _make_text_response("")])

    async def fake_run(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", fake_run)
    res = await client.post("/api/agent/chat", headers=h1, json={"message": "Cancel order #8"})
    assert res.status_code == 200
    data = res.json()
    assert len(data["actions"]) == 2
    assert data["reply"] != ""
    assert "cancel_order" in data["reply"]


@pytest.mark.asyncio
async def test_duplicate_search_restaurants_deduplicated(client: AsyncClient, monkeypatch):
    t1 = await _get_token(client)
    h1 = {"Authorization": f"Bearer {t1}"}

    mcp_client = FakeMCPClient({"search_restaurants": {"total": 1, "items": [{"id": "R001", "name": "Spice Hub"}]}})

    @asynccontextmanager
    async def fake_factory(token):
        yield mcp_client

    g = FakeGemini(
        [
            _make_fc_response("search_restaurants", {"city": "Bengaluru"}),
            _make_fc_response("search_restaurants", {"city": "Bengaluru"}),
            _make_text_response("Here is Spice Hub in Bengaluru."),
        ]
    )

    async def fake_run(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", fake_run)
    res = await client.post("/api/agent/chat", headers=h1, json={"message": "Find veg food in Bengaluru"})
    assert res.status_code == 200
    assert len(mcp_client.calls) == 1
    assert "Spice Hub" in res.json()["reply"]


@pytest.mark.asyncio
async def test_menu_strict_price_and_duplicate_get_menu_prevented(client: AsyncClient, monkeypatch):
    t1 = await _get_token(client, diet="veg")
    h1 = {"Authorization": f"Bearer {t1}"}

    mcp_client = FakeMCPClient(
        {
            "get_menu": {
                "restaurant_id": "R001",
                "dishes": [
                    {"id": "D0001", "name": "Veg Thali", "veg_type": "veg", "price": 250.0},
                ],
            }
        }
    )

    @asynccontextmanager
    async def fake_factory(token):
        yield mcp_client

    g = FakeGemini(
        [
            _make_fc_response("get_menu", {"restaurant_id": "R001", "max_price": 299.99}),
            _make_fc_response("get_menu", {"restaurant_id": "R001", "max_price": 299.99}),
            _make_text_response("Veg Thali (₹250) is available."),
        ]
    )

    async def fake_run(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=g, mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", fake_run)
    res = await client.post("/api/agent/chat", headers=h1, json={"message": "Show veg dishes under ₹300 at R001"})
    assert res.status_code == 200
    assert len(mcp_client.calls) == 1
    assert "Veg Thali" in res.json()["reply"]
