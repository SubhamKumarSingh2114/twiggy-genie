import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.data.importer import import_official_dataset
from app.db.session import Base, get_db
from app.main import app
from app.services.eta_service import calculate_eta, haversine_km

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as session:
        await import_official_dataset(session)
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


async def _get_token(client: AsyncClient, diet="nonveg", allergens=None, city="Bengaluru", budget=1000):
    res = await client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert res.status_code == 200
    return res.json()["token"]


@pytest.mark.asyncio
async def test_restaurant_search_filters(client: AsyncClient):
    token = await _get_token(client)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Search by city
    r_city = await client.get("/api/restaurants?city=Bengaluru", headers=headers)
    assert r_city.status_code == 200
    assert r_city.json()["total"] > 0
    assert all(item["city"] == "Bengaluru" for item in r_city.json()["items"])

    # 2. Search by cuisine
    r_cuis = await client.get("/api/restaurants?cuisine=South Indian", headers=headers)
    assert r_cuis.status_code == 200
    assert r_cuis.json()["total"] > 0

    # 3. Search by rating
    r_rate = await client.get("/api/restaurants?min_rating=4.5", headers=headers)
    assert r_rate.status_code == 200
    assert all(item["rating"] >= 4.5 for item in r_rate.json()["items"])

    # 4. Search by price_band
    r_pb = await client.get("/api/restaurants?price_band=2", headers=headers)
    assert r_pb.status_code == 200
    assert all(item["price_band"] == 2 for item in r_pb.json()["items"])

    # 5. Closed restaurants
    r_closed = await client.get("/api/restaurants?is_open=false", headers=headers)
    assert r_closed.status_code == 200
    assert all(item["is_open"] is False and item["is_orderable"] is False for item in r_closed.json()["items"])

    # 6. Restaurant not found
    r_404 = await client.get("/api/restaurants/R999", headers=headers)
    assert r_404.status_code == 404


@pytest.mark.asyncio
async def test_menu_retrieval_and_restrictions(client: AsyncClient):
    # 7 & 8. Menu retrieval for R001 with nonveg user (sees D0001)
    token_nv = await _get_token(client, diet="nonveg", allergens=[])
    res_nv = await client.get("/api/restaurants/R001/menu", headers={"Authorization": f"Bearer {token_nv}"})
    assert res_nv.status_code == 200
    dishes_nv = res_nv.json()["dishes"]
    assert len(dishes_nv) == 25
    assert any(d["id"] == "D0001" for d in dishes_nv)

    # 9. Dietary filtering (jain user only sees veg + jain_friendly=True)
    token_jain = await _get_token(client, diet="jain", allergens=[])
    res_jain = await client.get("/api/restaurants/R001/menu", headers={"Authorization": f"Bearer {token_jain}"})
    assert res_jain.status_code == 200
    for d in res_jain.json()["dishes"]:
        assert d["veg_type"] == "veg"
        assert d["jain_friendly"] is True

    # 10. Allergen filtering (peanut + dairy excluded)
    token_alg = await _get_token(client, diet="nonveg", allergens=["peanut", "dairy"])
    res_alg = await client.get("/api/restaurants/R001/menu", headers={"Authorization": f"Bearer {token_alg}"})
    assert res_alg.status_code == 200
    for d in res_alg.json()["dishes"]:
        assert "peanut" not in d["allergens"]
        assert "dairy" not in d["allergens"]


def test_haversine_and_eta_calculation():
    # 11. Haversine calculation (same point = 0, known points > 0)
    assert haversine_km(12.9716, 77.5946, 12.9716, 77.5946) == 0.0
    dist = haversine_km(12.9716, 77.5946, 12.9352, 77.6245)
    assert 4.5 < dist < 6.0

    # 12. ETA calculation = prep + travel
    eta = calculate_eta(12.9716, 77.5946, 12.9352, 77.6245, prep_minutes=15, speed_kmh=25.0)
    assert eta.prep_minutes == 15
    assert eta.travel_minutes > 0
    assert eta.total_eta_minutes == eta.prep_minutes + eta.travel_minutes


@pytest.mark.asyncio
async def test_eta_coordinate_validation_and_auth(client: AsyncClient):
    # 15. Unauthenticated request rejected
    unauth = await client.get("/api/restaurants")
    assert unauth.status_code == 401

    token = await _get_token(client)
    headers = {"Authorization": f"Bearer {token}"}

    # 13. Missing delivery coordinates when max_eta_minutes is set
    missing = await client.get("/api/restaurants?max_eta_minutes=30", headers=headers)
    assert missing.status_code == 422

    # 14. Invalid coordinates
    invalid = await client.get("/api/restaurants?delivery_lat=999&delivery_lng=77.5", headers=headers)
    assert invalid.status_code == 422

    # Valid ETA query
    valid_eta = await client.get(
        "/api/restaurants?city=Bengaluru&delivery_lat=12.9716&delivery_lng=77.5946&max_eta_minutes=45",
        headers=headers,
    )
    assert valid_eta.status_code == 200
    for item in valid_eta.json()["items"]:
        assert item["eta"] is not None
        assert item["eta"]["total_eta_minutes"] <= 45
