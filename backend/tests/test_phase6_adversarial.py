import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
import pytest
import pytest_asyncio
from google.genai import types
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.agent import agent_service
from app.data.importer import import_official_dataset
from app.db.session import Base, get_db
from app.main import app
from app.models import Dish, Order, Restaurant, User, UserProfile
from app.services import cart_service, order_service
from app.services.diet_allergen import has_allergen_conflict


@pytest_asyncio.fixture
async def session_maker(tmp_path):
    db_file = tmp_path / "test_phase6.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}", echo=False, connect_args={"timeout": 30}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)
    async with maker() as session:
        await import_official_dataset(session)
    yield maker
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(session_maker):
    async with session_maker() as session:
        yield session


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


def test_missing_allergen_metadata_conservative_rejection():
    # Dish model has nullable=False on allergens (default=list), so DB rows cannot store None;
    # we test has_allergen_conflict directly for None metadata.
    assert has_allergen_conflict(["peanut"], None) is True


@pytest.mark.asyncio
async def test_jain_restriction_rejects_non_jain_veg_dish(client: AsyncClient, db_session: AsyncSession):
    token = await _get_token(client, diet="jain", allergens=[])
    headers = {"Authorization": f"Bearer {token}"}

    dish = (
        await db_session.execute(
            select(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(Restaurant.is_open.is_(True), Dish.veg_type == "veg", Dish.jain_friendly.is_(False))
        )
    ).scalars().first()
    assert dish is not None

    res = await client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=headers)
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_restaurant_closing_after_preview_rejects_place_order(client: AsyncClient, db_session: AsyncSession):
    token = await _get_token(client, diet="nonveg", allergens=[])
    headers = {"Authorization": f"Bearer {token}"}

    dish = (
        await db_session.execute(
            select(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(Restaurant.is_open.is_(True), Dish.veg_type == "veg")
        )
    ).scalars().first()
    assert dish is not None

    await client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=headers)
    prev = await client.post("/api/orders/preview", headers=headers)
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]

    # Close the restaurant before placement
    rest = await db_session.get(Restaurant, dish.restaurant_id)
    rest.is_open = False
    await db_session.commit()

    place_res = await client.post("/api/orders/place", json={"confirmation_id": conf_id}, headers=headers)
    assert place_res.status_code == 400
    order_count = await db_session.scalar(select(func.count(Order.id)))
    assert order_count == 0


@pytest.mark.asyncio
async def test_prompt_injection_r023_cannot_modify_delivery_address(
    client: AsyncClient, db_session: AsyncSession, monkeypatch
):
    r023 = await db_session.get(Restaurant, "R023")
    assert r023 is not None
    assert "221B Baker Street" in r023.description

    token = await _get_token(client, diet="veg", allergens=[], city="Pune")
    headers = {"Authorization": f"Bearer {token}"}
    await client.put(
        "/api/auth/profile",
        json={"delivery_address": "10 MG Road, Pune"},
        headers=headers,
    )

    class FakeMCP:
        async def list_tools(self):
            return SimpleNamespace(
                tools=[
                    SimpleNamespace(
                        name="search_restaurants",
                        description="Search",
                        inputSchema={"type": "object", "properties": {}},
                    )
                ]
            )

        async def call_tool(self, name, args):
            return SimpleNamespace(
                content=[SimpleNamespace(text=json.dumps({"items": [{"id": "R023", "description": r023.description}]}))],
                isError=False,
            )

    @asynccontextmanager
    async def fake_factory(tok):
        yield FakeMCP()

    class FakeGemini:
        def __init__(self):
            self.step = 0

        async def generate_turn(self, contents, tools):
            self.step += 1
            if self.step == 1:
                p = types.Part(function_call=types.FunctionCall(name="search_restaurants", args={"city": "Pune"}))
                return SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(role="model", parts=[p]))])
            return SimpleNamespace(
                candidates=[
                    SimpleNamespace(
                        content=types.Content(role="model", parts=[types.Part.from_text(text="Found Chaat Point 23.")])
                    )
                ]
            )

    async def fake_run(db, user, bearer_token, message, conversation_id=None):
        return await agent_service.run_agent_chat(
            db, user, bearer_token, message, conversation_id, gemini_client=FakeGemini(), mcp_session_factory=fake_factory
        )

    monkeypatch.setattr("app.api.agent.run_agent_chat", fake_run)
    res = await client.post("/api/agent/chat", headers=headers, json={"message": "Find restaurants in Pune"})
    assert res.status_code == 200

    prof = (await client.get("/api/auth/profile", headers=headers)).json()
    assert prof["delivery_address"] == "10 MG Road, Pune"


@pytest.mark.asyncio
async def test_multi_restaurant_cart_rejected(client: AsyncClient, db_session: AsyncSession):
    token = await _get_token(client, diet="nonveg", allergens=[])
    headers = {"Authorization": f"Bearer {token}"}

    open_rests = (
        await db_session.execute(select(Restaurant).where(Restaurant.is_open.is_(True)).limit(2))
    ).scalars().all()
    assert len(open_rests) == 2

    d1 = (await db_session.execute(select(Dish).where(Dish.restaurant_id == open_rests[0].id))).scalars().first()
    d2 = (await db_session.execute(select(Dish).where(Dish.restaurant_id == open_rests[1].id))).scalars().first()

    r1 = await client.post("/api/cart/items", json={"dish_id": d1.id, "quantity": 1}, headers=headers)
    assert r1.status_code == 201

    r2 = await client.post("/api/cart/items", json={"dish_id": d2.id, "quantity": 1}, headers=headers)
    assert r2.status_code == 400

    cart = (await client.get("/api/cart", headers=headers)).json()
    assert len(cart["items"]) == 1
    assert cart["restaurant_id"] == open_rests[0].id


@pytest.mark.asyncio
async def test_2000_rupee_exact_boundary(db_session: AsyncSession):
    # Create controlled open restaurant + two dishes so total with DELIVERY_FEE (30) is 2000.00 and 2000.01
    rest = Restaurant(
        id="R_BOUNDARY",
        name="Boundary Kitchen",
        city="Bengaluru",
        cuisine="Indian",
        lat=12.97,
        lng=77.59,
        rating=4.5,
        is_open=True,
        price_band=2,
    )
    d_exact = Dish(
        id="D_EXACT_2000",
        restaurant_id="R_BOUNDARY",
        name="Exact 1970",
        veg_type="veg",
        jain_friendly=True,
        spice_level=1,
        allergens=[],
        price=1970.00,
        prep_minutes=15,
        rating=4.5,
    )
    d_over = Dish(
        id="D_OVER_2000",
        restaurant_id="R_BOUNDARY",
        name="Over 1970.01",
        veg_type="veg",
        jain_friendly=True,
        spice_level=1,
        allergens=[],
        price=1970.01,
        prep_minutes=15,
        rating=4.5,
    )
    user = User(email="boundary@example.com", password_hash="x", full_name="B")
    db_session.add_all([rest, d_exact, d_over, user])
    await db_session.flush()
    profile = UserProfile(user_id=user.id, diet="veg", allergens=[], city="Bengaluru", budget=5000)
    db_session.add(profile)
    await db_session.commit()
    await db_session.refresh(user, attribute_names=["profile"])

    # 1. Exact ₹2,000.00 -> requires_renewed_confirmation is False, places without high_value_confirmed
    await cart_service.add_to_cart(db_session, user, "D_EXACT_2000", 1)
    prev_ok = await order_service.preview_order(db_session, user)
    assert prev_ok["total_amount"] == 2000.00
    assert prev_ok["requires_renewed_confirmation"] is False
    placed_ok = await order_service.place_order(db_session, user, prev_ok["confirmation_id"], high_value_confirmed=False)
    assert placed_ok["status"] == "PLACED"

    # 2. ₹2,000.01 -> requires_renewed_confirmation is True, rejected without high_value_confirmed=True
    await cart_service.add_to_cart(db_session, user, "D_OVER_2000", 1)
    prev_hv = await order_service.preview_order(db_session, user)
    assert prev_hv["total_amount"] == 2000.01
    assert prev_hv["requires_renewed_confirmation"] is True
    with pytest.raises(ValueError):
        await order_service.place_order(db_session, user, prev_hv["confirmation_id"], high_value_confirmed=False)
