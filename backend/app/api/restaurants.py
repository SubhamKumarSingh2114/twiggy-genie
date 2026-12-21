from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.db.session import get_db
from app.models import Restaurant, User
from app.services.restaurant_service import get_restaurant_menu, search_restaurants

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


class EtaSchema(BaseModel):
    distance_km: float
    prep_minutes: int
    travel_minutes: int
    total_eta_minutes: int


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    is_orderable: bool
    price_band: int
    eta: Optional[EtaSchema] = None


class RestaurantSearchResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[RestaurantOut]


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: float
    prep_minutes: int
    rating: float


class MenuResponse(BaseModel):
    restaurant_id: str
    restaurant_name: str
    is_open: bool
    is_orderable: bool
    dishes: list[DishOut]


@router.get("", response_model=RestaurantSearchResponse)
async def list_restaurants(
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    name: Optional[str] = None,
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    price_band: Optional[int] = Query(default=None, ge=1, le=4),
    is_open: Optional[bool] = None,
    max_eta_minutes: Optional[int] = Query(default=None, gt=0),
    delivery_lat: Optional[float] = None,
    delivery_lng: Optional[float] = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        items, total = await search_restaurants(
            db,
            city=city,
            cuisine=cuisine,
            name=name,
            min_rating=min_rating,
            price_band=price_band,
            is_open=is_open,
            max_eta_minutes=max_eta_minutes,
            delivery_lat=delivery_lat,
            delivery_lng=delivery_lng,
            limit=limit,
            offset=offset,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    return RestaurantSearchResponse(total=total, limit=limit, offset=offset, items=items)


@router.get("/{restaurant_id}", response_model=RestaurantOut)
async def get_restaurant(
    restaurant_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    r = await db.get(Restaurant, restaurant_id)
    if r is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found")
    return RestaurantOut(
        id=r.id,
        name=r.name,
        city=r.city,
        cuisine=r.cuisine,
        description=r.description,
        lat=r.lat,
        lng=r.lng,
        rating=r.rating,
        open_hours=r.open_hours,
        is_open=r.is_open,
        is_orderable=bool(r.is_open),
        price_band=r.price_band,
    )


@router.get("/{restaurant_id}/menu", response_model=MenuResponse)
async def get_menu(
    restaurant_id: str,
    max_price: Optional[float] = Query(default=None, gt=0),
    min_spice_level: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice_level: Optional[int] = Query(default=None, ge=0, le=5),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        restaurant, dishes = await get_restaurant_menu(
            db,
            restaurant_id,
            current_user.profile,
            max_price=max_price,
            min_spice_level=min_spice_level,
            max_spice_level=max_spice_level,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    return MenuResponse(
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        is_open=restaurant.is_open,
        is_orderable=bool(restaurant.is_open),
        dishes=[
            DishOut(
                id=d.id,
                restaurant_id=d.restaurant_id,
                name=d.name,
                veg_type=d.veg_type,
                jain_friendly=d.jain_friendly,
                spice_level=d.spice_level,
                allergens=d.allergens,
                price=d.price,
                prep_minutes=d.prep_minutes,
                rating=d.rating,
            )
            for d in dishes
        ],
    )
