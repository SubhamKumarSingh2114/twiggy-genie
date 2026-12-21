import secrets
from datetime import datetime, timedelta, timezone
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Cart, CartItem, Order, OrderConfirmation, OrderItem, OrderStatusHistory, Restaurant, User
from app.services.cart_service import DELIVERY_FEE, _validate_dish_for_user
from app.services.eta_service import calculate_eta

CONFIRMATION_TTL_MINUTES = 10
HIGH_VALUE_THRESHOLD = 2000.0


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


async def _load_validated_cart(db: AsyncSession, user: User) -> tuple[Cart, Restaurant, list[dict], float, int]:
    cart = (
        await db.execute(
            select(Cart)
            .options(selectinload(Cart.items).selectinload(CartItem.dish))
            .where(Cart.user_id == user.id)
        )
    ).scalar_one_or_none()

    if cart is None or not cart.items:
        raise ValueError("Cart is empty.")

    restaurant = await db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise LookupError("Restaurant not found.")

    items_snapshot = []
    subtotal = 0.0
    max_prep = 0
    for item in sorted(cart.items, key=lambda i: i.dish_id):
        _validate_dish_for_user(item.dish, restaurant, user)
        line_total = round(item.dish.price * item.quantity, 2)
        subtotal = round(subtotal + line_total, 2)
        max_prep = max(max_prep, item.dish.prep_minutes)
        items_snapshot.append(
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish.name,
                "quantity": item.quantity,
                "unit_price": item.dish.price,
                "line_total": line_total,
            }
        )

    profile = user.profile
    delivery_lat = profile.lat if profile else restaurant.lat
    delivery_lng = profile.lng if profile else restaurant.lng
    eta = calculate_eta(restaurant.lat, restaurant.lng, delivery_lat, delivery_lng, max_prep)

    return cart, restaurant, items_snapshot, subtotal, eta.total_eta_minutes


async def preview_order(db: AsyncSession, user: User) -> dict:
    cart, restaurant, items_snapshot, subtotal, eta_minutes = await _load_validated_cart(db, user)
    total_amount = round(subtotal + DELIVERY_FEE, 2)
    confirmation_id = secrets.token_urlsafe(32)
    expires_at = _utcnow() + timedelta(minutes=CONFIRMATION_TTL_MINUTES)

    snapshot = {
        "restaurant_id": restaurant.id,
        "items": [{"dish_id": i["dish_id"], "quantity": i["quantity"]} for i in items_snapshot],
        "total_amount": total_amount,
    }

    confirmation = OrderConfirmation(
        id=confirmation_id,
        user_id=user.id,
        cart_snapshot=snapshot,
        total_amount=total_amount,
        expires_at=expires_at,
    )
    db.add(confirmation)
    await db.commit()

    return {
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "items": items_snapshot,
        "subtotal": subtotal,
        "delivery_fee": DELIVERY_FEE,
        "total_amount": total_amount,
        "eta_minutes": eta_minutes,
        "requires_renewed_confirmation": total_amount > HIGH_VALUE_THRESHOLD,
    }


async def place_order(
    db: AsyncSession,
    user: User,
    confirmation_id: str,
    high_value_confirmed: bool = False,
) -> dict:
    if not confirmation_id or not confirmation_id.strip():
        raise ValueError("Confirmation ID is required.")

    now = _utcnow()

    # Atomic single-use claim: prevents concurrent duplicate orders
    claim_stmt = (
        update(OrderConfirmation)
        .where(
            OrderConfirmation.id == confirmation_id,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.used_at.is_(None),
        )
        .values(used_at=now)
    )
    result = await db.execute(claim_stmt)
    if result.rowcount != 1:
        await db.rollback()
        raise ValueError("Invalid, already used, or unauthorized confirmation ID.")

    confirmation = await db.get(OrderConfirmation, confirmation_id)
    if confirmation is None or _ensure_utc(confirmation.expires_at) < now:
        await db.rollback()
        raise ValueError("Confirmation ID has expired.")

    try:
        cart, restaurant, items_snapshot, subtotal, eta_minutes = await _load_validated_cart(db, user)
    except Exception:
        await db.rollback()
        raise

    current_snapshot = {
        "restaurant_id": restaurant.id,
        "items": [{"dish_id": i["dish_id"], "quantity": i["quantity"]} for i in items_snapshot],
        "total_amount": round(subtotal + DELIVERY_FEE, 2),
    }
    if current_snapshot != confirmation.cart_snapshot:
        await db.rollback()
        raise ValueError("Cart was modified after preview. Please preview your order again.")

    total_amount = round(subtotal + DELIVERY_FEE, 2)
    if total_amount > HIGH_VALUE_THRESHOLD and not high_value_confirmed:
        await db.rollback()
        raise ValueError(
            f"Order total ₹{total_amount:.2f} exceeds ₹{HIGH_VALUE_THRESHOLD:.0f}. "
            "Explicit high_value_confirmed=true is required."
        )

    delivery_address = user.profile.delivery_address if user.profile else ""

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        status="PLACED",
        total_amount=total_amount,
        eta_minutes=eta_minutes,
        delivery_address=delivery_address,
    )
    db.add(order)
    await db.flush()

    for item in items_snapshot:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name=item["dish_name"],
                quantity=item["quantity"],
                unit_price=item["unit_price"],
            )
        )

    db.add(OrderStatusHistory(order_id=order.id, status="PLACED", note="Order placed by user"))

    # Clear cart only after order creation succeeds (pure SQL, no ORM lazy-load)
    await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    await db.execute(update(Cart).where(Cart.id == cart.id).values(restaurant_id=None))
    await db.commit()

    return {
        "order_id": order.id,
        "status": order.status,
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "total_amount": total_amount,
        "eta_minutes": eta_minutes,
        "items": items_snapshot,
    }


CANCELLABLE_STATUSES = ("PLACED", "ACCEPTED", "PREPARING")


async def list_orders(db: AsyncSession, user: User, limit: int = 20, offset: int = 0) -> dict:
    from sqlalchemy import func

    total = await db.scalar(select(func.count(Order.id)).where(Order.user_id == user.id)) or 0
    orders = (
        await db.execute(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.user_id == user.id)
            .order_by(Order.created_at.desc(), Order.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "order_id": o.id,
                "restaurant_id": o.restaurant_id,
                "status": o.status,
                "total_amount": o.total_amount,
                "eta_minutes": o.eta_minutes,
                "created_at": o.created_at.isoformat(),
                "item_count": sum(i.quantity for i in o.items),
            }
            for o in orders
        ],
    }


async def get_order(db: AsyncSession, user: User, order_id: int) -> dict:
    order = (
        await db.execute(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.id == order_id, Order.user_id == user.id)
        )
    ).scalar_one_or_none()
    if order is None:
        raise LookupError(f"Order {order_id} not found.")

    restaurant = await db.get(Restaurant, order.restaurant_id)
    return {
        "order_id": order.id,
        "status": order.status,
        "restaurant": {
            "id": restaurant.id if restaurant else order.restaurant_id,
            "name": restaurant.name if restaurant else "",
            "city": restaurant.city if restaurant else "",
        },
        "items": [
            {
                "dish_id": i.dish_id,
                "dish_name": i.dish_name,
                "quantity": i.quantity,
                "unit_price": i.unit_price,
                "line_total": round(i.unit_price * i.quantity, 2),
            }
            for i in order.items
        ],
        "total_amount": order.total_amount,
        "eta_minutes": order.eta_minutes,
        "delivery_address": order.delivery_address,
        "cancelled_at": order.cancelled_at.isoformat() if order.cancelled_at else None,
        "cancellation_reason": order.cancellation_reason,
        "created_at": order.created_at.isoformat(),
    }


async def track_order(db: AsyncSession, user: User, order_id: int) -> dict:
    order = (
        await db.execute(
            select(Order)
            .options(selectinload(Order.status_history))
            .where(Order.id == order_id, Order.user_id == user.id)
        )
    ).scalar_one_or_none()
    if order is None:
        raise LookupError(f"Order {order_id} not found.")

    return {
        "order_id": order.id,
        "status": order.status,
        "eta_minutes": order.eta_minutes,
        "history": [
            {
                "status": h.status,
                "note": h.note,
                "timestamp": h.created_at.isoformat(),
            }
            for h in order.status_history
        ],
    }


async def cancel_order(db: AsyncSession, user: User, order_id: int, reason: str = "") -> dict:
    order = (
        await db.execute(select(Order).where(Order.id == order_id, Order.user_id == user.id))
    ).scalar_one_or_none()
    if order is None:
        raise LookupError(f"Order {order_id} not found.")

    current_status = order.status
    now = _utcnow()
    # Atomic conditional update to prevent races with the lifecycle simulator
    stmt = (
        update(Order)
        .where(
            Order.id == order_id,
            Order.user_id == user.id,
            Order.status.in_(CANCELLABLE_STATUSES),
        )
        .values(status="CANCELLED", cancelled_at=now, cancellation_reason=reason or "Cancelled by user")
    )
    res = await db.execute(stmt)
    if res.rowcount != 1:
        await db.rollback()
        raise ValueError(f"Order {order_id} in status '{current_status}' cannot be cancelled.")

    db.add(
        OrderStatusHistory(
            order_id=order_id,
            status="CANCELLED",
            note=reason or "Cancelled by user",
        )
    )
    await db.commit()
    return {"order_id": order_id, "status": "CANCELLED", "cancelled_at": now.isoformat()}
