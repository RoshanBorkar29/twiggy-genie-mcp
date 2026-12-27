from datetime import datetime, timezone

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.guardrails import (
    compute_cart_hash,
    confirmation_expiry,
    requires_high_value_confirmation,
    validate_add_to_cart,
    validate_order_confirmation,
)
from app.models import (
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
)
from app.schemas import (
    CartItemOut,
    CartOut,
    DishOut,
    MenuResponse,
    OrderOut,
    OrderPreviewOut,
    RestaurantOut,
)
from app.services.order_simulator import (
    can_cancel_order,
    estimate_eta_minutes,
    sync_order_status,
)

class CommerceError(Exception):
    def __init__(self,code:str,message:str,status_code:int=400)->None:
        self.code=code
        self.message=message
        self.status_code=status_code
        super().__init__(message)


async def _load_cart_items(db:AsyncSession,user_id:str)->list[CartItem]:
    result = await db.execute(
        select(CartItem)
        .where(CartItem.user_id == user_id)
        .options(selectinload(CartItem.dish), selectinload(CartItem.restaurant))
        .order_by(CartItem.id)
    )
    return list(result.scalars().all())

def _build_cart_out(cart_items: list[CartItem]) -> CartOut:
    """Serialize CartItem rows into a CartOut schema."""
    if not cart_items:
        return CartOut()

    items_out = [
        CartItemOut(
            id=item.id,
            dish_id=item.dish_id,
            dish_name=item.dish.name,
            restaurant_id=item.restaurant_id,
            price=item.dish.price,
            quantity=item.quantity,
            line_total=item.dish.price * item.quantity,
        )
        for item in cart_items
    ]
    total_amount = sum(i.line_total for i in items_out)
    item_count = sum(i.quantity for i in items_out)
    first_restaurant = cart_items[0].restaurant

    return CartOut(
        restaurant_id=first_restaurant.id,
        restaurant_name=first_restaurant.name,
        items=items_out,
        total_amount=total_amount,
        item_count=item_count,
    )
async def _load_user_order(db:AsyncSession,user_id:str,order_id:str)->Order:
    result=await db.execute(select(Order).where(Order.id==order_id,Order.user_id==user_id).options(selectinload(Order.items)))
    order=result.scalar_one_or_none()

    if order is None:
        raise CommerceError("ORDER_NOT_FOUND", f"Order '{order_id}' not found.", status_code=404)
    return order

async def search_restaurants(
    db: AsyncSession,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    veg_type: str | None = None,
    open_only: bool = False,
    max_price_band: int | None = None,
    limit: int = 20,
) -> list[RestaurantOut]:
    """Search restaurants with optional city, cuisine, keyword, veg_type, open status, and price filters."""
    stmt = select(Restaurant)

    if city:
        stmt = stmt.where(Restaurant.city.ilike(f"%{city.strip()}%"))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))

    # Normalize dietary keywords if passed in query (e.g. "non veg" -> veg_type="nonveg").
    effective_veg_type = veg_type.strip().lower() if veg_type else None
    effective_query = query.strip() if query else None
    if effective_query and effective_query.lower().replace("-", "").replace(" ", "") in (
        "nonveg",
        "veg",
        "egg",
    ):
        normalized = effective_query.lower().replace("-", "").replace(" ", "")
        effective_veg_type = effective_veg_type or normalized
        effective_query = None

    if effective_veg_type:
        stmt = stmt.where(Restaurant.dishes.any(Dish.veg_type == effective_veg_type))
    if effective_query:
        pattern = f"%{effective_query}%"
        stmt = stmt.where(
            or_(
                Restaurant.name.ilike(pattern),
                Restaurant.cuisine.ilike(pattern),
                Restaurant.description.ilike(pattern),
                Restaurant.dishes.any(Dish.name.ilike(pattern)),
            )
        )
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if max_price_band is not None:
        stmt = stmt.where(Restaurant.price_band <= max_price_band)

    stmt = stmt.order_by(Restaurant.rating.desc()).limit(limit)
    result = await db.execute(stmt)
    restaurants = list(result.scalars().all())
    if not restaurants:
        return []

    rest_ids = [r.id for r in restaurants]
    price_rows = await db.execute(
        select(Dish.restaurant_id, func.min(Dish.price), func.max(Dish.price))
        .where(Dish.restaurant_id.in_(rest_ids))
        .group_by(Dish.restaurant_id)
    )
    price_map = {
        rid: f"₹{min_p}–₹{max_p}" for rid, min_p, max_p in price_rows.all() if min_p is not None
    }

    out: list[RestaurantOut] = []
    for r in restaurants:
        item = RestaurantOut.model_validate(r)
        item.price_range = price_map.get(r.id)
        out.append(item)
    return out


async def search_dishes(
    db: AsyncSession,
    query: str | None = None,
    city: str | None = None,
    veg_type: str | None = None,
    open_only: bool = True,
    max_price: int | None = None,
    limit: int = 12,
) -> list[dict]:
    """Search dishes by name and/or veg_type across restaurants."""
    tokens = [t for t in (query or "").strip().split() if t]
    stmt = select(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    if tokens:
        stmt = stmt.where(and_(*(Dish.name.ilike(f"%{t}%") for t in tokens)))
    if veg_type:
        stmt = stmt.where(Dish.veg_type == veg_type.strip().lower())
    if city:
        stmt = stmt.where(Restaurant.city.ilike(f"%{city.strip()}%"))
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)

    stmt = stmt.order_by(Dish.rating.desc(), Dish.price.asc()).limit(limit * 3)
    rows = (await db.execute(stmt)).all()
    seen: set[tuple[str, str]] = set()
    unique_dishes: list[dict] = []
    for dish, rest in rows:
        key = (rest.id, dish.name.strip().lower())
        if key in seen:
            continue
        seen.add(key)
        unique_dishes.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "price": dish.price,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "allergens": dish.allergens,
                "rating": dish.rating,
                "restaurant_id": rest.id,
                "restaurant_name": rest.name,
                "is_open": rest.is_open,
            }
        )
        if len(unique_dishes) >= limit:
            break
    return unique_dishes


async def find_dish_cities(db: AsyncSession, query: str) -> list[str]:
    """Return sorted cities that have open restaurants serving a dish matching query."""
    tokens = [t for t in query.strip().split() if t]
    stmt = (
        select(Restaurant.city)
        .join(Dish, Dish.restaurant_id == Restaurant.id)
        .where(Restaurant.is_open.is_(True))
        .distinct()
    )
    if tokens:
        stmt = stmt.where(and_(*(Dish.name.ilike(f"%{t}%") for t in tokens)))
    cities = (await db.execute(stmt.order_by(Restaurant.city))).scalars().all()
    return list(cities)


async def get_menu(db: AsyncSession, restaurant_id: str) -> MenuResponse:
    """Return a restaurant and its full list of dishes."""
    result = await db.execute(
        select(Restaurant)
        .where(Restaurant.id == restaurant_id)
        .options(selectinload(Restaurant.dishes))
    )
    restaurant = result.scalar_one_or_none()
    if restaurant is None:
        raise CommerceError(
            "RESTAURANT_NOT_FOUND",
            f"Restaurant '{restaurant_id}' not found.",
            status_code=404,
        )

    sorted_dishes = sorted(restaurant.dishes, key=lambda d: (-d.rating, d.price, d.name))
    seen_names: set[str] = set()
    unique_dishes = []
    for dish in sorted_dishes:
        key = dish.name.strip().lower()
        if key in seen_names:
            continue
        seen_names.add(key)
        unique_dishes.append(dish)

    return MenuResponse(
        restaurant=RestaurantOut.model_validate(restaurant),
        dishes=[DishOut.model_validate(d) for d in unique_dishes],
    )


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------


async def add_to_cart(
    db: AsyncSession,
    user: User,
    dish_id: str,
    quantity: int = 1,
) -> CartOut:
    """Validate guardrails and add (or increment) a dish in the user's cart."""
    # 1. Fetch dish and its parent restaurant.
    result = await db.execute(
        select(Dish).where(Dish.id == dish_id).options(selectinload(Dish.restaurant))
    )
    dish = result.scalar_one_or_none()
    if dish is None:
        raise CommerceError("DISH_NOT_FOUND", f"Dish '{dish_id}' not found.", status_code=404)

    # 2. Load existing cart items and enforce all code-level guardrails.
    existing_items = await _load_cart_items(db, user.id)
    validate_add_to_cart(user, dish.restaurant, dish, existing_items)

    # 3. Increment quantity if dish is already in cart; otherwise insert a new row.
    existing_match = next((item for item in existing_items if item.dish_id == dish_id), None)
    if existing_match is not None:
        existing_match.quantity += quantity
    else:
        new_item = CartItem(
            user_id=user.id,
            restaurant_id=dish.restaurant_id,
            dish_id=dish.id,
            quantity=quantity,
        )
        new_item.dish = dish
        new_item.restaurant = dish.restaurant
        db.add(new_item)
        existing_items.append(new_item)

    await db.commit()
    return _build_cart_out(existing_items)


async def view_cart(db: AsyncSession, user_id: str) -> CartOut:
    """Return the user's current cart."""
    cart_items = await _load_cart_items(db, user_id)
    return _build_cart_out(cart_items)


async def clear_cart(db: AsyncSession, user_id: str) -> CartOut:
    """Remove all items from the user's cart."""
    await db.execute(delete(CartItem).where(CartItem.user_id == user_id))
    await db.commit()
    return CartOut()


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------


async def preview_order(db: AsyncSession, user_id: str) -> OrderPreviewOut:
    """Generate an expiring confirmation_id bound to the current cart hash."""
    # 1. Ensure cart is non-empty.
    cart_items = await _load_cart_items(db, user_id)
    if not cart_items:
        raise CommerceError("EMPTY_CART", "Cannot preview order: your cart is empty.")

    # 2. Compute deterministic cart hash, total, and high-value flag.
    cart_out = _build_cart_out(cart_items)
    cart_hash = compute_cart_hash(cart_items)
    high_value = requires_high_value_confirmation(cart_out.total_amount)
    expires_at = confirmation_expiry()

    # 3. Persist the OrderConfirmation token.
    confirmation = OrderConfirmation(
        user_id=user_id,
        cart_hash=cart_hash,
        total_amount=cart_out.total_amount,
        requires_high_value_confirm=high_value,
        expires_at=expires_at,
    )
    db.add(confirmation)
    await db.commit()
    await db.refresh(confirmation)

    return OrderPreviewOut(
        confirmation_id=confirmation.id,
        cart_hash=cart_hash,
        total_amount=cart_out.total_amount,
        requires_high_value_confirm=high_value,
        expires_at=confirmation.expires_at,
        items=cart_out.items,
    )


async def place_order(
    db: AsyncSession,
    user_id: str,
    confirmation_id: str,
    high_value_confirmed: bool = False,
) -> OrderOut:
    """Validate confirmation_id and convert the active cart into a placed Order."""
    # 1. Ensure cart is non-empty and compute current cart hash.
    cart_items = await _load_cart_items(db, user_id)
    if not cart_items:
        raise CommerceError("EMPTY_CART", "Cannot place order: your cart is empty.")

    current_cart_hash = compute_cart_hash(cart_items)

    # 2. Fetch and validate the OrderConfirmation against guardrails.
    conf_result = await db.execute(
        select(OrderConfirmation).where(OrderConfirmation.id == confirmation_id)
    )
    confirmation = conf_result.scalar_one_or_none()
    validate_order_confirmation(
        confirmation=confirmation,
        user_id=user_id,
        current_cart_hash=current_cart_hash,
        high_value_confirmed=high_value_confirmed,
    )

    # 3. Create the Order and snapshot OrderItems.
    total_amount = sum(item.dish.price * item.quantity for item in cart_items)
    max_prep = max(item.dish.prep_minutes for item in cart_items)
    eta_minutes = estimate_eta_minutes(max_prep)

    placed_at = datetime.now(timezone.utc)
    order = Order(
        user_id=user_id,
        restaurant_id=cart_items[0].restaurant_id,
        status="PLACED",
        total_amount=total_amount,
        eta_minutes=eta_minutes,
        confirmation_id=confirmation.id,
        placed_at=placed_at,
    )
    order_items_out = []
    for item in cart_items:
        order.items.append(
            OrderItem(
                dish_id=item.dish_id,
                dish_name=item.dish.name,
                unit_price=item.dish.price,
                quantity=item.quantity,
            )
        )
        order_items_out.append(
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish.name,
                "unit_price": item.dish.price,
                "quantity": item.quantity,
            }
        )

    # 4. Mark confirmation as used, clear the cart, and commit atomically.
    confirmation.used = True
    db.add(order)
    await db.execute(delete(CartItem).where(CartItem.user_id == user_id))
    await db.commit()

    # 5. Return OrderOut directly without a redundant SELECT round-trip.
    return OrderOut(
        id=order.id,
        restaurant_id=order.restaurant_id,
        status=order.status,
        total_amount=order.total_amount,
        eta_minutes=order.eta_minutes,
        placed_at=placed_at,
        cancelled_at=None,
        items=order_items_out,
    )


async def track_order(db: AsyncSession, user_id: str, order_id: str) -> OrderOut:
    """Return an order with its simulated lifecycle status synced to current time."""
    order = await _load_user_order(db, user_id, order_id)
    previous_status = order.status
    sync_order_status(order)

    if order.status != previous_status:
        await db.commit()
        await db.refresh(order)

    return OrderOut.model_validate(order)


async def list_orders(db: AsyncSession, user_id: str) -> list[OrderOut]:
    """List all orders for a user with statuses synced to current time."""
    result = await db.execute(
        select(Order)
        .where(Order.user_id == user_id)
        .options(selectinload(Order.items))
        .order_by(Order.placed_at.desc())
    )
    orders = list(result.scalars().all())
    changed = False
    for order in orders:
        prev = order.status
        sync_order_status(order)
        if order.status != prev:
            changed = True

    if changed:
        await db.commit()

    return [OrderOut.model_validate(o) for o in orders]


async def cancel_order(db: AsyncSession, user_id: str, order_id: str) -> OrderOut:
    """Cancel an order if it has not yet progressed past the cancellable stages."""
    order = await _load_user_order(db, user_id, order_id)
    sync_order_status(order)

    if not can_cancel_order(order.status):
        raise CommerceError(
            "ORDER_NOT_CANCELLABLE",
            f"Order '{order_id}' cannot be cancelled in status '{order.status}'.",
            status_code=409,
        )

    order.status = "CANCELLED"
    order.cancelled_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(order)
    return OrderOut.model_validate(order)