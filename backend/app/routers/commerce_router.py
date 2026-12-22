from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.database import get_db
from app.guardrails import GuardrailError
from app.models import User
from app.schemas import (
    AddToCartRequest,
    CartOut,
    MenuResponse,
    OrderOut,
    OrderPreviewOut,
    PlaceOrderRequest,
    RestaurantOut,
)
from app.services import commerce
from app.services.commerce import CommerceError


router=APIRouter(prefix="/api/commerce",tags=["commerce"])
def _raise_http(exc: GuardrailError | CommerceError) -> None:
    """Convert domain/guardrail exceptions into structured FastAPI HTTPExceptions."""
    status_code = exc.status_code if isinstance(exc, CommerceError) else status.HTTP_400_BAD_REQUEST
    raise HTTPException(
        status_code=status_code,
        detail={"code": exc.code, "message": exc.message},
    ) from exc


@router.get("/restaurants",response_model=list[RestaurantOut])
async def list_restaurants(
    city:str|None=Query(default=None),
    cuisine:str|None=Query(default=None),
    query:str|None=Query(default=None),
    open_only:bool=Query(default=None),
    max_price_band:int|None=Query(default=None, ge=1, le=4),
    limit: int = Query(default=20, ge=1, le=100),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
)->list[RestaurantOut]:
    """Search restaurants by city, cuisine, keyword, open status, and price band."""
    return await commerce.search_restaurants(
        db=db,
        city=city,
        cuisine=cuisine,
        query=query,
        open_only=open_only,
        max_price_band=max_price_band,
        limit=limit,
    )

@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
async def restaurant_menu(
    restaurant_id: str,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MenuResponse:
    """Fetch a restaurant's details and full dish menu."""
    try:
        return await commerce.get_menu(db=db, restaurant_id=restaurant_id)
    except (GuardrailError, CommerceError) as exc:
        _raise_http(exc)


@router.get("/cart",response_model=CartOut)
async def get_cart(current_user:User=Depends(get_current_user),db:AsyncSession=Depends(get_db))->CartOut:
    return await commerce.view_cart(db=db,user_id=current_user.id)



@router.post("/cart/items",response_model=CartOut)
async def add_cart_item(
 payload: AddToCartRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),   
)->CartOut:
    try:
        return await commerce.add_to_cart(
            db=db,
            user=current_user,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
        )
    except (GuardrailError, CommerceError) as exc:
        _raise_http(exc)


@router.delete("/cart", response_model=CartOut)
async def clear_user_cart(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CartOut:
    """Clear all items from the authenticated user's cart."""
    return await commerce.clear_cart(db=db, user_id=current_user.id)


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------


@router.post("/orders/preview", response_model=OrderPreviewOut)
async def preview_user_order(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderPreviewOut:
    """Generate an expiring confirmation_id bound to the current cart hash."""
    try:
        return await commerce.preview_order(db=db, user_id=current_user.id)
    except (GuardrailError, CommerceError) as exc:
        _raise_http(exc)


@router.post("/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
async def place_user_order(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderOut:
    """Place an order using a valid confirmation_id (and high_value_confirmed if > ₹2,000)."""
    try:
        return await commerce.place_order(
            db=db,
            user_id=current_user.id,
            confirmation_id=payload.confirmation_id,
            high_value_confirmed=payload.high_value_confirmed,
        )
    except (GuardrailError, CommerceError) as exc:
        _raise_http(exc)


@router.get("/orders", response_model=list[OrderOut])
async def list_user_orders(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OrderOut]:
    """List all orders for the authenticated user with live simulated statuses."""
    return await commerce.list_orders(db=db, user_id=current_user.id)


@router.get("/orders/{order_id}", response_model=OrderOut)
async def track_user_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderOut:
    """Track a specific order with its timestamp-simulated status."""
    try:
        return await commerce.track_order(db=db, user_id=current_user.id, order_id=order_id)
    except (GuardrailError, CommerceError) as exc:
        _raise_http(exc)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
async def cancel_user_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OrderOut:
    """Cancel an order if it is still in a cancellable lifecycle stage."""
    try:
        return await commerce.cancel_order(db=db, user_id=current_user.id, order_id=order_id)
    except (GuardrailError, CommerceError) as exc:
        _raise_http(exc)