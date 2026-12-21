import asyncio
from datetime import datetime, timedelta, timezone
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.data.importer import import_official_dataset
from app.db.session import Base, get_db
from app.main import app
from app.models import Dish, OrderConfirmation, Restaurant

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def session_maker(tmp_path):
    db_file = tmp_path / "test_phase3_task2.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False, connect_args={"timeout": 30})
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


async def _get_token(client: AsyncClient, diet="nonveg", allergens=None, city="Bengaluru", budget=1000):
    res = await client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert res.status_code == 200
    return res.json()["token"]


async def _find_open_restaurant_and_dish(db: AsyncSession, veg_type="veg", allergen=None, is_open=True):
    stmt = (
        select(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Restaurant.is_open == is_open, Dish.veg_type == veg_type)
    )
    rows = (await db.execute(stmt)).all()
    for dish, rest in rows:
        if allergen is None or allergen in dish.allergens:
            return rest, dish
    raise RuntimeError("Matching dish not found")


@pytest.mark.asyncio
async def test_cart_validation_and_guardrails(client: AsyncClient, db_session: AsyncSession):
    # 1. Missing authentication
    assert (await client.get("/api/cart")).status_code == 401

    token = await _get_token(client, diet="veg", allergens=["peanut"])
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Empty cart preview
    assert (await client.post("/api/orders/preview", headers=headers)).status_code == 400

    # 3. Invalid dish ID
    assert (await client.post("/api/cart/items", json={"dish_id": "D9999", "quantity": 1}, headers=headers)).status_code == 404

    # 4. Zero or negative quantity
    assert (await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 0}, headers=headers)).status_code == 422
    assert (await client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": -2}, headers=headers)).status_code == 422

    # 5. Allergen violation (veg dish with peanut)
    _, peanut_dish = await _find_open_restaurant_and_dish(db_session, veg_type="veg", allergen="peanut", is_open=True)
    res_alg = await client.post("/api/cart/items", json={"dish_id": peanut_dish.id, "quantity": 1}, headers=headers)
    assert res_alg.status_code == 400

    # 6. Dietary violation (nonveg dish for veg user)
    _, nonveg_dish = await _find_open_restaurant_and_dish(db_session, veg_type="nonveg", is_open=True)
    res_diet = await client.post("/api/cart/items", json={"dish_id": nonveg_dish.id, "quantity": 1}, headers=headers)
    assert res_diet.status_code == 400

    # 7. Closed restaurant
    _, closed_dish = await _find_open_restaurant_and_dish(db_session, veg_type="veg", is_open=False)
    res_closed = await client.post("/api/cart/items", json={"dish_id": closed_dish.id, "quantity": 1}, headers=headers)
    assert res_closed.status_code == 400


@pytest.mark.asyncio
async def test_order_confirmation_security_and_concurrency(client: AsyncClient, db_session: AsyncSession):
    token1 = await _get_token(client, diet="nonveg", allergens=[])
    token2 = await _get_token(client, diet="nonveg", allergens=[])
    h1 = {"Authorization": f"Bearer {token1}"}
    h2 = {"Authorization": f"Bearer {token2}"}

    _, safe_dish = await _find_open_restaurant_and_dish(db_session, veg_type="veg", is_open=True)

    # Add to cart, update, preview
    add_res = await client.post("/api/cart/items", json={"dish_id": safe_dish.id, "quantity": 1}, headers=h1)
    assert add_res.status_code == 201
    item_id = add_res.json()["items"][0]["id"]

    prev_res = await client.post("/api/orders/preview", headers=h1)
    assert prev_res.status_code == 200
    conf_id = prev_res.json()["confirmation_id"]

    # 8. Invalid confirmation ID
    assert (await client.post("/api/orders/place", json={"confirmation_id": "fake-id"}, headers=h1)).status_code == 400

    # 9. Another user's confirmation ID
    assert (await client.post("/api/orders/place", json={"confirmation_id": conf_id}, headers=h2)).status_code == 400

    # 10. Modifying cart after preview
    await client.patch(f"/api/cart/items/{item_id}", json={"quantity": 2}, headers=h1)
    assert (await client.post("/api/orders/place", json={"confirmation_id": conf_id}, headers=h1)).status_code == 400

    # 11. Expired confirmation ID
    prev2 = await client.post("/api/orders/preview", headers=h1)
    conf_exp = prev2.json()["confirmation_id"]
    rec = await db_session.get(OrderConfirmation, conf_exp)
    rec.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db_session.commit()
    assert (await client.post("/api/orders/place", json={"confirmation_id": conf_exp}, headers=h1)).status_code == 400

    # 12 & 13. Concurrent duplicate place-order requests + reuse
    prev3 = await client.post("/api/orders/preview", headers=h1)
    conf_ok = prev3.json()["confirmation_id"]

    r_a, r_b = await asyncio.gather(
        client.post("/api/orders/place", json={"confirmation_id": conf_ok}, headers=h1),
        client.post("/api/orders/place", json={"confirmation_id": conf_ok}, headers=h1),
    )
    statuses = sorted([r_a.status_code, r_b.status_code])
    assert statuses == [201, 400]

    # Verify database contains exactly one order
    from sqlalchemy import func
    from app.models import Order
    order_count = await db_session.scalar(select(func.count(Order.id)))
    assert order_count == 1

    # Reuse after success
    assert (await client.post("/api/orders/place", json={"confirmation_id": conf_ok}, headers=h1)).status_code == 400

    # Cart cleared after successful order
    cart_after = await client.get("/api/cart", headers=h1)
    assert cart_after.json()["items"] == []
