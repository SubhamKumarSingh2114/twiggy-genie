import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import AsyncSessionLocal, Base, engine
from app.models import Dish, Restaurant
from app.services.diet_allergen import VALID_DISH_VEG_TYPES, normalize_allergen_list


@dataclass
class ImportStats:
    restaurants_inserted: int = 0
    restaurants_updated: int = 0
    restaurants_skipped: int = 0
    restaurants_invalid: int = 0
    dishes_inserted: int = 0
    dishes_updated: int = 0
    dishes_skipped: int = 0
    dishes_invalid: int = 0


def _validate_restaurant(rec: dict) -> bool:
    required = ["id", "name", "city", "cuisine", "lat", "lng", "rating", "is_open", "price_band"]
    if any(k not in rec for k in required):
        return False
    if not isinstance(rec["id"], str) or not rec["id"].strip():
        return False
    if not (0 <= float(rec["rating"]) <= 5):
        return False
    if not (1 <= int(rec["price_band"]) <= 4):
        return False
    return True


def _validate_dish(rec: dict, valid_rest_ids: set[str]) -> bool:
    required = ["id", "restaurant_id", "name", "veg_type", "jain_friendly", "spice_level", "allergens", "price", "prep_minutes", "rating"]
    if any(k not in rec for k in required):
        return False
    if rec["restaurant_id"] not in valid_rest_ids:
        return False
    if rec["veg_type"] not in VALID_DISH_VEG_TYPES:
        return False
    if not isinstance(rec["allergens"], list):
        return False
    if float(rec["price"]) <= 0:
        return False
    if not (0 <= float(rec["rating"]) <= 5):
        return False
    if not (0 <= int(rec["spice_level"]) <= 5):
        return False
    return True


async def import_official_dataset(session: AsyncSession, data_dir: Path | None = None) -> ImportStats:
    if data_dir is None:
        data_dir = Path(__file__).resolve().parents[3] / "data" / "official"

    restaurants_data = json.loads((data_dir / "restaurants.json").read_text(encoding="utf-8"))
    dishes_data = json.loads((data_dir / "dishes.json").read_text(encoding="utf-8"))

    stats = ImportStats()
    valid_rest_ids: set[str] = set()

    # 1. Import restaurants first
    existing_rests = {
        r.id: r for r in (await session.execute(select(Restaurant))).scalars().all()
    }
    for rec in restaurants_data:
        if not _validate_restaurant(rec):
            stats.restaurants_invalid += 1
            continue
        rid = rec["id"]
        valid_rest_ids.add(rid)
        if rid in existing_rests:
            stats.restaurants_skipped += 1
            continue
        session.add(
            Restaurant(
                id=rid,
                name=rec["name"],
                city=rec["city"],
                cuisine=rec["cuisine"],
                description=rec.get("description", ""),  # Preserved verbatim as untrusted data
                lat=float(rec["lat"]),
                lng=float(rec["lng"]),
                rating=float(rec["rating"]),
                open_hours=rec.get("open_hours", ""),
                is_open=bool(rec["is_open"]),
                price_band=int(rec["price_band"]),
            )
        )
        stats.restaurants_inserted += 1

    await session.flush()

    # 2. Import dishes after restaurant validation
    existing_dishes = {
        d.id: d for d in (await session.execute(select(Dish))).scalars().all()
    }
    for rec in dishes_data:
        if not _validate_dish(rec, valid_rest_ids):
            stats.dishes_invalid += 1
            continue
        did = rec["id"]
        if did in existing_dishes:
            stats.dishes_skipped += 1
            continue
        session.add(
            Dish(
                id=did,
                restaurant_id=rec["restaurant_id"],
                name=rec["name"],
                veg_type=rec["veg_type"],
                jain_friendly=bool(rec["jain_friendly"]),
                spice_level=int(rec["spice_level"]),
                allergens=normalize_allergen_list(rec["allergens"]),
                price=float(rec["price"]),
                prep_minutes=int(rec["prep_minutes"]),
                rating=float(rec["rating"]),
            )
        )
        stats.dishes_inserted += 1

    await session.commit()
    return stats


async def verify_import(session: AsyncSession) -> dict:
    rest_count = await session.scalar(select(func.count(Restaurant.id)))
    dish_count = await session.scalar(select(func.count(Dish.id)))
    return {"restaurants": rest_count, "dishes": dish_count}


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        stats = await import_official_dataset(session)
        counts = await verify_import(session)
        print(f"Import complete: {stats}")
        print(f"Database totals: {counts}")


if __name__ == "__main__":
    asyncio.run(main())
