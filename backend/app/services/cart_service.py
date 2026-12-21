from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Cart, CartItem, Dish, Restaurant, User
from app.services.diet_allergen import has_allergen_conflict, is_diet_compatible

DELIVERY_FEE = 30.0


async def _get_or_create_cart(db: AsyncSession, user_id: int) -> Cart:
    cart = (
        await db.execute(
            select(Cart)
            .options(selectinload(Cart.items).selectinload(CartItem.dish))
            .where(Cart.user_id == user_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if cart is None:
        cart = Cart(user_id=user_id, items=[])
        db.add(cart)
        await db.flush()
    return cart


def _validate_dish_for_user(dish: Dish, restaurant: Restaurant, user: User) -> None:
    if not restaurant.is_open:
        raise ValueError(f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed.")
    profile = user.profile
    user_diet = profile.diet if profile else "veg"
    user_allergens = profile.allergens if profile else []

    if not is_diet_compatible(user_diet, dish.veg_type, dish.jain_friendly):
        raise ValueError(
            f"Dish '{dish.name}' ({dish.veg_type}, jain_friendly={dish.jain_friendly}) "
            f"is not compatible with your '{user_diet}' diet."
        )
    if has_allergen_conflict(user_allergens, dish.allergens):
        raise ValueError(
            f"Dish '{dish.name}' contains or may contain a declared allergen ({dish.allergens})."
        )


def _format_cart(cart: Cart, restaurant: Restaurant | None) -> dict:
    items_out = []
    subtotal = 0.0
    for item in cart.items:
        line_total = round(item.dish.price * item.quantity, 2)
        subtotal = round(subtotal + line_total, 2)
        items_out.append(
            {
                "id": item.id,
                "dish_id": item.dish_id,
                "dish_name": item.dish.name,
                "quantity": item.quantity,
                "unit_price": item.dish.price,
                "line_total": line_total,
            }
        )
    delivery_fee = DELIVERY_FEE if items_out else 0.0
    return {
        "cart_id": cart.id,
        "restaurant_id": cart.restaurant_id,
        "restaurant_name": restaurant.name if restaurant else None,
        "items": items_out,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": round(subtotal + delivery_fee, 2),
    }


async def get_cart(db: AsyncSession, user: User) -> dict:
    cart = await _get_or_create_cart(db, user.id)
    restaurant = await db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    return _format_cart(cart, restaurant)


async def add_to_cart(db: AsyncSession, user: User, dish_id: str, quantity: int) -> dict:
    if quantity <= 0:
        raise ValueError("Quantity must be a positive integer.")

    dish = await db.get(Dish, dish_id)
    if dish is None:
        raise LookupError(f"Dish '{dish_id}' not found.")

    restaurant = await db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise LookupError(f"Restaurant '{dish.restaurant_id}' not found.")

    _validate_dish_for_user(dish, restaurant, user)

    cart = await _get_or_create_cart(db, user.id)
    if cart.restaurant_id is not None and cart.restaurant_id != restaurant.id and cart.items:
        raise ValueError(
            f"Cart already contains items from '{cart.restaurant_id}'. "
            "Clear your cart before ordering from a different restaurant."
        )

    cart.restaurant_id = restaurant.id
    existing_item = next((i for i in cart.items if i.dish_id == dish_id), None)
    if existing_item:
        existing_item.quantity += quantity
    else:
        db.add(CartItem(cart_id=cart.id, dish_id=dish_id, quantity=quantity))

    await db.commit()
    return await get_cart(db, user)


async def update_cart_item(db: AsyncSession, user: User, item_id: int, quantity: int) -> dict:
    if quantity <= 0:
        raise ValueError("Quantity must be a positive integer.")

    cart = await _get_or_create_cart(db, user.id)
    item = next((i for i in cart.items if i.id == item_id), None)
    if item is None:
        raise LookupError(f"Cart item {item_id} not found.")

    item.quantity = quantity
    await db.commit()
    return await get_cart(db, user)


async def remove_cart_item(db: AsyncSession, user: User, item_id: int) -> dict:
    cart = await _get_or_create_cart(db, user.id)
    item = next((i for i in cart.items if i.id == item_id), None)
    if item is None:
        raise LookupError(f"Cart item {item_id} not found.")

    await db.delete(item)
    await db.flush()
    if len(cart.items) <= 1:
        cart.restaurant_id = None
    await db.commit()
    return await get_cart(db, user)


async def clear_cart(db: AsyncSession, user: User) -> dict:
    cart = await _get_or_create_cart(db, user.id)
    await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id = None
    await db.commit()
    return await get_cart(db, user)
