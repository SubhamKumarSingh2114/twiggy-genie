from datetime import timedelta
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import create_access_token, hash_password, verify_password
from app.data.importer import import_official_dataset
from app.db.session import Base, get_db
from app.main import app
from app.models import Dish, Restaurant, User, UserProfile
from app.services.diet_allergen import has_allergen_conflict, is_diet_compatible

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as session:
        yield session
    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_dataset_import_and_idempotency(db_session: AsyncSession):
    stats1 = await import_official_dataset(db_session)
    assert stats1.restaurants_inserted == 120
    assert stats1.dishes_inserted == 3000
    assert stats1.restaurants_invalid == 0
    assert stats1.dishes_invalid == 0

    # Verify exact IDs preserved and 25 dishes per restaurant
    r001 = await db_session.get(Restaurant, "R001")
    d0001 = await db_session.get(Dish, "D0001")
    assert r001 is not None
    assert d0001 is not None
    assert d0001.restaurant_id == "R001"

    # Repeated import should not duplicate
    stats2 = await import_official_dataset(db_session)
    assert stats2.restaurants_inserted == 0
    assert stats2.restaurants_skipped == 120
    assert stats2.dishes_inserted == 0
    assert stats2.dishes_skipped == 3000

    rest_count = await db_session.scalar(select(func.count(Restaurant.id)))
    dish_count = await db_session.scalar(select(func.count(Dish.id)))
    assert rest_count == 120
    assert dish_count == 3000


@pytest.mark.asyncio
async def test_auth_register_login_and_expired_token(client: AsyncClient):
    # Register
    reg = await client.post(
        "/api/auth/register",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword123!",
            "full_name": "Alice",
            "diet": "veg",
            "allergens": ["peanuts"],
            "city": "Bengaluru",
            "budget": 600,
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    # Login
    login = await client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200

    # Invalid password
    bad_login = await client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # Profile with valid token
    prof = await client.get("/api/auth/profile", headers={"Authorization": f"Bearer {token}"})
    assert prof.status_code == 200
    assert prof.json()["allergens"] == ["peanut"]

    # Expired token
    expired = create_access_token(user_id=1, expires_delta=timedelta(minutes=-5))
    exp_res = await client.get("/api/auth/profile", headers={"Authorization": f"Bearer {expired}"})
    assert exp_res.status_code == 401


@pytest.mark.asyncio
async def test_eval_token_endpoint_and_user_isolation(client: AsyncClient):
    res1 = await client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": ["peanut", "dairy"], "city": "Mumbai", "budget": 400},
    )
    assert res1.status_code == 200
    token1 = res1.json()["token"]

    res2 = await client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Delhi", "budget": 800},
    )
    assert res2.status_code == 200
    token2 = res2.json()["token"]

    assert token1 != token2

    p1 = (await client.get("/api/auth/profile", headers={"Authorization": f"Bearer {token1}"})).json()
    p2 = (await client.get("/api/auth/profile", headers={"Authorization": f"Bearer {token2}"})).json()
    assert p1["user_id"] != p2["user_id"]
    assert p1["diet"] == "jain"
    assert p2["diet"] == "nonveg"

    # Invalid diet rejected
    bad = await client.post(
        "/api/eval/token",
        json={"diet": "keto", "allergens": [], "city": "Mumbai", "budget": 400},
    )
    assert bad.status_code == 422


def test_diet_and_allergen_rules():
    assert is_diet_compatible("veg", "veg", False) is True
    assert is_diet_compatible("veg", "egg", False) is False
    assert is_diet_compatible("jain", "veg", False) is False
    assert is_diet_compatible("jain", "veg", True) is True
    assert is_diet_compatible("eggetarian", "egg", False) is True
    assert is_diet_compatible("eggetarian", "nonveg", False) is False
    assert is_diet_compatible("nonveg", "nonveg", False) is True

    assert has_allergen_conflict(["peanuts"], ["peanut", "dairy"]) is True
    assert has_allergen_conflict(["dairy"], ["peanut"]) is False
    assert has_allergen_conflict(["peanut"], None) is True
