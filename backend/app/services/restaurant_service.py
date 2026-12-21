from typing import Optional
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Dish, Restaurant, UserProfile
from app.services.diet_allergen import has_allergen_conflict, is_diet_compatible
from app.services.eta_service import calculate_eta, validate_coordinates


async def search_restaurants(
    db: AsyncSession,
    *,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    name: Optional[str] = None,
    min_rating: Optional[float] = None,
    price_band: Optional[int] = None,
    is_open: Optional[bool] = None,
    max_eta_minutes: Optional[int] = None,
    delivery_lat: Optional[float] = None,
    delivery_lng: Optional[float] = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[dict], int]:
    if (delivery_lat is None) != (delivery_lng is None):
        raise ValueError("Both delivery_lat and delivery_lng must be provided together.")
    if delivery_lat is not None and delivery_lng is not None:
        validate_coordinates(delivery_lat, delivery_lng)
    if max_eta_minutes is not None and (delivery_lat is None or delivery_lng is None):
        raise ValueError("delivery_lat and delivery_lng are required when filtering by max_eta_minutes.")

    stmt = select(Restaurant)
    if city:
        stmt = stmt.where(func.lower(Restaurant.city) == city.strip().lower())
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if name:
        stmt = stmt.where(Restaurant.name.ilike(f"%{name.strip()}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if price_band is not None:
        stmt = stmt.where(Restaurant.price_band == price_band)
    if is_open is not None:
        stmt = stmt.where(Restaurant.is_open == is_open)

    stmt = stmt.order_by(Restaurant.rating.desc(), Restaurant.id.asc())

    # If max_eta_minutes is not set, we can paginate directly in SQL
    if max_eta_minutes is None:
        total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = (await db.execute(stmt.limit(limit).offset(offset))).scalars().all()
    else:
        rows = (await db.execute(stmt)).scalars().all()

    # Fetch average prep_minutes per restaurant for ETA calculation when coordinates are provided
    prep_map: dict[str, int] = {}
    if delivery_lat is not None and rows:
        rids = [r.id for r in rows]
        prep_rows = (
            await db.execute(
                select(Dish.restaurant_id, func.avg(Dish.prep_minutes))
                .where(Dish.restaurant_id.in_(rids))
                .group_by(Dish.restaurant_id)
            )
        ).all()
        prep_map = {rid: round(avg_prep) for rid, avg_prep in prep_rows if avg_prep is not None}

    results: list[dict] = []
    for r in rows:
        eta_info = None
        if delivery_lat is not None and delivery_lng is not None:
            prep_mins = prep_map.get(r.id, 20)
            eta = calculate_eta(r.lat, r.lng, delivery_lat, delivery_lng, prep_mins)
            if max_eta_minutes is not None and eta.total_eta_minutes > max_eta_minutes:
                continue
            eta_info = {
                "distance_km": eta.distance_km,
                "prep_minutes": eta.prep_minutes,
                "travel_minutes": eta.travel_minutes,
                "total_eta_minutes": eta.total_eta_minutes,
            }
        results.append(
            {
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "description": r.description,
                "lat": r.lat,
                "lng": r.lng,
                "rating": r.rating,
                "open_hours": r.open_hours,
                "is_open": r.is_open,
                "is_orderable": bool(r.is_open),
                "price_band": r.price_band,
                "eta": eta_info,
            }
        )

    if max_eta_minutes is not None:
        total = len(results)
        results = results[offset : offset + limit]

    return results, total


async def get_restaurant_menu(
    db: AsyncSession,
    restaurant_id: str,
    user_profile: Optional[UserProfile],
    *,
    max_price: Optional[float] = None,
    min_spice_level: Optional[int] = None,
    max_spice_level: Optional[int] = None,
) -> tuple[Restaurant, list[Dish]]:
    restaurant = await db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise LookupError(f"Restaurant '{restaurant_id}' not found.")

    stmt = select(Dish).where(Dish.restaurant_id == restaurant_id)
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if min_spice_level is not None:
        stmt = stmt.where(Dish.spice_level >= min_spice_level)
    if max_spice_level is not None:
        stmt = stmt.where(Dish.spice_level <= max_spice_level)
    stmt = stmt.order_by(Dish.id.asc())

    dishes = (await db.execute(stmt)).scalars().all()

    user_diet = user_profile.diet if user_profile else "veg"
    user_allergens = user_profile.allergens if user_profile else []

    safe_dishes = [
        d
        for d in dishes
        if is_diet_compatible(user_diet, d.veg_type, d.jain_friendly)
        and not has_allergen_conflict(user_allergens, d.allergens)
    ]
    return restaurant, safe_dishes
