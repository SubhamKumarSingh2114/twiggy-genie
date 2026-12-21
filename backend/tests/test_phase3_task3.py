import asyncio
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.data.importer import import_official_dataset
from app.db.session import Base, get_db
from app.main import app
from app.models import Dish, Order, Restaurant
from app.services.lifecycle_simulator import advance_eligible_orders


@pytest_asyncio.fixture
async def session_maker(tmp_path):
    db_file = tmp_path / "test_phase3_task3.db"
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
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


async def _get_token(client: AsyncClient, diet="nonveg", allergens=None, city="Bengaluru", budget=5000):
    res = await client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert res.status_code == 200
    return res.json()["token"]


async def _find_open_dish(db: AsyncSession):
    row = (
        await db.execute(
            select(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(Restaurant.is_open.is_(True), Dish.veg_type == "veg")
        )
    ).scalars().first()
    return row


@pytest.mark.asyncio
async def test_order_tracking_isolation_and_cancellation(client: AsyncClient, session_maker, db_session: AsyncSession):
    t1 = await _get_token(client)
    t2 = await _get_token(client)
    h1 = {"Authorization": f"Bearer {t1}"}
    h2 = {"Authorization": f"Bearer {t2}"}

    dish = await _find_open_dish(db_session)
    await client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=h1)
    prev = (await client.post("/api/orders/preview", headers=h1)).json()
    placed = await client.post("/api/orders/place", json={"confirmation_id": prev["confirmation_id"]}, headers=h1)
    assert placed.status_code == 201
    oid = placed.json()["order_id"]

    # 1. List orders
    lst = await client.get("/api/orders", headers=h1)
    assert lst.status_code == 200
    assert lst.json()["total"] == 1

    # 2. View own order
    own = await client.get(f"/api/orders/{oid}", headers=h1)
    assert own.status_code == 200
    assert own.json()["order_id"] == oid

    # 3. Cannot view another user's order
    other = await client.get(f"/api/orders/{oid}", headers=h2)
    assert other.status_code == 404

    # 4. Track own order
    trk = await client.get(f"/api/orders/{oid}/track", headers=h1)
    assert trk.status_code == 200
    assert trk.json()["status"] == "PLACED"
    assert len(trk.json()["history"]) == 1

    # 5. Invalid order ID returns 404
    assert (await client.get("/api/orders/999999", headers=h1)).status_code == 404

    # 6. Eligible order can be cancelled
    can = await client.post(f"/api/orders/{oid}/cancel", json={"reason": "Changed mind"}, headers=h1)
    assert can.status_code == 200
    assert can.json()["status"] == "CANCELLED"

    # 9. Already cancelled order cannot be cancelled again
    can_again = await client.post(f"/api/orders/{oid}/cancel", headers=h1)
    assert can_again.status_code == 400

    # 10. Cancelled order never advances
    await advance_eligible_orders(session_maker)
    trk_after = await client.get(f"/api/orders/{oid}/track", headers=h1)
    assert trk_after.json()["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_lifecycle_transitions_and_cancel_restrictions(client: AsyncClient, session_maker, db_session: AsyncSession):
    t1 = await _get_token(client)
    h1 = {"Authorization": f"Bearer {t1}"}
    dish = await _find_open_dish(db_session)

    await client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=h1)
    prev = (await client.post("/api/orders/preview", headers=h1)).json()
    oid = (await client.post("/api/orders/place", json={"confirmation_id": prev["confirmation_id"]}, headers=h1)).json()["order_id"]

    # 11 & 12. Lifecycle transitions in order + history recorded
    expected = ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    for st in expected:
        await advance_eligible_orders(session_maker)
        trk = (await client.get(f"/api/orders/{oid}/track", headers=h1)).json()
        assert trk["status"] == st
        if st == "OUT_FOR_DELIVERY":
            # 7. OUT_FOR_DELIVERY cannot be cancelled
            assert (await client.post(f"/api/orders/{oid}/cancel", headers=h1)).status_code == 400

    # 8. DELIVERED cannot be cancelled
    assert (await client.post(f"/api/orders/{oid}/cancel", headers=h1)).status_code == 400
    trk_final = (await client.get(f"/api/orders/{oid}/track", headers=h1)).json()
    assert [h["status"] for h in trk_final["history"]] == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


@pytest.mark.asyncio
async def test_two_workers_cannot_advance_order_incorrectly(client: AsyncClient, session_maker, db_session: AsyncSession):
    t1 = await _get_token(client)
    h1 = {"Authorization": f"Bearer {t1}"}
    dish = await _find_open_dish(db_session)

    await client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=h1)
    prev = (await client.post("/api/orders/preview", headers=h1)).json()
    oid = (await client.post("/api/orders/place", json={"confirmation_id": prev["confirmation_id"]}, headers=h1)).json()["order_id"]

    # 13. Two concurrent workers
    adv1, adv2 = await asyncio.gather(
        advance_eligible_orders(session_maker),
        advance_eligible_orders(session_maker),
    )
    assert adv1 + adv2 == 1
    trk = (await client.get(f"/api/orders/{oid}/track", headers=h1)).json()
    assert trk["status"] == "ACCEPTED"


@pytest.mark.asyncio
async def test_high_value_order_guardrail(client: AsyncClient, db_session: AsyncSession):
    t1 = await _get_token(client)
    h1 = {"Authorization": f"Bearer {t1}"}
    dish = await _find_open_dish(db_session)

    # 14 & 15. Order > ₹2,000
    qty = int(2100 // dish.price) + 1
    await client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": qty}, headers=h1)
    prev = (await client.post("/api/orders/preview", headers=h1)).json()
    assert prev["total_amount"] > 2000
    assert prev["requires_renewed_confirmation"] is True

    # Rejected without high_value_confirmed=True
    rej = await client.post("/api/orders/place", json={"confirmation_id": prev["confirmation_id"]}, headers=h1)
    assert rej.status_code == 400

    # Succeeds with fresh confirmation + high_value_confirmed=True
    prev2 = (await client.post("/api/orders/preview", headers=h1)).json()
    ok = await client.post(
        "/api/orders/place",
        json={"confirmation_id": prev2["confirmation_id"], "high_value_confirmed": True},
        headers=h1,
    )
    assert ok.status_code == 201
