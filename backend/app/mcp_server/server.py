from contextvars import ContextVar
from typing import Optional
from jose import JWTError, jwt
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

import app.db.session as db_session_module
from app.core.config import settings
from app.models import User
from app.services import cart_service, order_service, restaurant_service

current_mcp_user_id: ContextVar[Optional[int]] = ContextVar("mcp_user_id", default=None)

_allowed_hosts = [h.strip() for h in settings.MCP_ALLOWED_HOSTS.split(",") if h.strip()]
_allowed_origins = [o.strip() for o in settings.MCP_ALLOWED_ORIGINS.split(",") if o.strip()]

mcp = MCPServer("Twiggy Genie")


async def _get_authenticated_user(db) -> User:
    user_id = current_mcp_user_id.get()
    if user_id is None:
        raise PermissionError("Authentication required.")
    result = await db.execute(
        select(User).options(selectinload(User.profile)).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise PermissionError("Authenticated user not found.")
    return user


@mcp.tool()
async def search_restaurants(
    city: str,
    cuisine: Optional[str] = None,
    min_rating: Optional[float] = None,
    price_band: Optional[int] = None,
    max_eta_minutes: Optional[int] = None,
    delivery_lat: Optional[float] = None,
    delivery_lng: Optional[float] = None,
) -> dict:
    """Search restaurants by city, cuisine, rating, price band, and delivery ETA."""
    async with db_session_module.AsyncSessionLocal() as db:
        await _get_authenticated_user(db)
        items, total = await restaurant_service.search_restaurants(
            db,
            city=city,
            cuisine=cuisine,
            min_rating=min_rating,
            price_band=price_band,
            max_eta_minutes=max_eta_minutes,
            delivery_lat=delivery_lat,
            delivery_lng=delivery_lng,
        )
        return {"total": total, "items": items}


@mcp.tool()
async def get_menu(restaurant_id: str, max_price: Optional[float] = None) -> dict:
    """Get a restaurant's menu filtered by the authenticated user's dietary and allergen restrictions, and optional max_price."""
    async with db_session_module.AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        restaurant, dishes = await restaurant_service.get_restaurant_menu(
            db, restaurant_id, user.profile, max_price=max_price
        )
        return {
            "restaurant_id": restaurant.id,
            "restaurant_name": restaurant.name,
            "is_open": restaurant.is_open,
            "is_orderable": bool(restaurant.is_open),
            "dishes": [
                {
                    "id": d.id,
                    "name": d.name,
                    "veg_type": d.veg_type,
                    "jain_friendly": d.jain_friendly,
                    "spice_level": d.spice_level,
                    "allergens": d.allergens,
                    "price": d.price,
                    "prep_minutes": d.prep_minutes,
                    "rating": d.rating,
                }
                for d in dishes
            ],
        }


@mcp.tool()
async def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
    """Add a dish to the authenticated user's cart after enforcing diet, allergen, and availability rules."""
    async with db_session_module.AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        return await cart_service.add_to_cart(db, user, dish_id, quantity)


@mcp.tool()
async def view_cart() -> dict:
    """View the authenticated user's current cart and totals."""
    async with db_session_module.AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        return await cart_service.get_cart(db, user)


@mcp.tool()
async def preview_order() -> dict:
    """Preview the current cart, validate restrictions, and generate a short-lived confirmation ID."""
    async with db_session_module.AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        return await order_service.preview_order(db, user)


@mcp.tool()
async def place_order(confirmation_id: str, high_value_confirmed: bool = False) -> dict:
    """Place an order using a valid confirmation ID from preview_order."""
    async with db_session_module.AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        return await order_service.place_order(db, user, confirmation_id, high_value_confirmed)


@mcp.tool()
async def track_order(order_id: int | float | str) -> dict:
    """Track the authenticated user's order status and status history."""
    async with db_session_module.AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        return await order_service.track_order(db, user, int(order_id))


@mcp.tool()
async def cancel_order(order_id: int | float | str, reason: str = "") -> dict:
    """Cancel an eligible order belonging to the authenticated user."""
    async with db_session_module.AsyncSessionLocal() as db:
        user = await _get_authenticated_user(db)
        return await order_service.cancel_order(db, user, int(order_id), reason)


class BearerAuthMCPMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        auth_header = headers.get(b"authorization", b"").decode("latin-1")
        if not auth_header.startswith("Bearer "):
            resp = JSONResponse({"detail": "Missing or invalid Bearer token"}, status_code=401)
            await resp(scope, receive, send)
            return

        token = auth_header[7:].strip()
        try:
            payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
            user_id = int(payload.get("sub"))
        except (JWTError, TypeError, ValueError):
            resp = JSONResponse({"detail": "Invalid or expired token"}, status_code=401)
            await resp(scope, receive, send)
            return

        ctx_token = current_mcp_user_id.set(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            current_mcp_user_id.reset(ctx_token)


def get_mcp_asgi_app() -> ASGIApp:
    return BearerAuthMCPMiddleware(
        mcp.streamable_http_app(
            streamable_http_path="/",
            transport_security=TransportSecuritySettings(
                enable_dns_rebinding_protection=True,
                allowed_hosts=_allowed_hosts,
                allowed_origins=_allowed_origins,
            ),
        )
    )
