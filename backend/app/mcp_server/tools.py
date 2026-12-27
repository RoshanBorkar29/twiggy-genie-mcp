from contextvars import ContextVar
from typing import Any

from mcp.server.mcpserver import MCPServer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.guardrails import GuardrailError
from app.models import User
from app.services import commerce
from app.services.commerce import CommerceError


def _error_payload(exc: GuardrailError | CommerceError) -> dict[str, Any]:
    """Return a consistent, structured error dict for MCP tool callers."""
    return {"error": True, "code": exc.code, "message": exc.message}


async def _get_authenticated_user(
    db: AsyncSession, user_id_var: ContextVar[str | None]
) -> User:
    """Resolve the current MCP request's user_id into a User ORM row."""
    user_id = user_id_var.get()
    if not user_id:
        raise CommerceError("UNAUTHORIZED", "Missing authenticated user context.", status_code=401)

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise CommerceError("USER_NOT_FOUND", "Authenticated user not found.", status_code=401)
    return user


def register_tools(mcp: MCPServer, user_id_var: ContextVar[str | None]) -> None:
    """Register all 8 Twiggy Genie commerce tools on the given MCPServer."""

    @mcp.tool()
    async def search_restaurants(
        city: str | None = None,
        cuisine: str | None = None,
        query: str | None = None,
        open_only: bool = False,
        max_price_band: int | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """Search restaurants by city, cuisine, keyword, open status, or price band (1-4)."""
        try:
            async with AsyncSessionLocal() as db:
                await _get_authenticated_user(db, user_id_var)
                restaurants = await commerce.search_restaurants(
                    db=db,
                    city=city,
                    cuisine=cuisine,
                    query=query,
                    open_only=open_only,
                    max_price_band=max_price_band,
                    limit=limit,
                )
            return {"restaurants": [r.model_dump(mode="json") for r in restaurants]}
        except (GuardrailError, CommerceError) as exc:
            return _error_payload(exc)

    @mcp.tool()
    async def get_menu(restaurant_id: str) -> dict[str, Any]:
        """Get a restaurant's details and its full menu of dishes."""
        try:
            async with AsyncSessionLocal() as db:
                await _get_authenticated_user(db, user_id_var)
                menu = await commerce.get_menu(db=db, restaurant_id=restaurant_id)
            return menu.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_payload(exc)

    @mcp.tool()
    async def add_to_cart(dish_id: str, quantity: int = 1) -> dict[str, Any]:
        """Add a dish to your cart (enforces diet, allergen, and open-restaurant guardrails)."""
        try:
            async with AsyncSessionLocal() as db:
                user = await _get_authenticated_user(db, user_id_var)
                cart = await commerce.add_to_cart(
                    db=db, user=user, dish_id=dish_id, quantity=quantity
                )
            return cart.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_payload(exc)

    @mcp.tool()
    async def view_cart() -> dict[str, Any]:
        """View all items currently in your cart and the total amount."""
        try:
            async with AsyncSessionLocal() as db:
                user = await _get_authenticated_user(db, user_id_var)
                cart = await commerce.view_cart(db=db, user_id=user.id)
            return cart.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_payload(exc)

    @mcp.tool()
    async def preview_order() -> dict[str, Any]:
        """Preview your cart and generate an expiring confirmation_id bound to the cart hash."""
        try:
            async with AsyncSessionLocal() as db:
                user = await _get_authenticated_user(db, user_id_var)
                preview = await commerce.preview_order(db=db, user_id=user.id)
            return preview.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_payload(exc)

    @mcp.tool()
    async def place_order(
        confirmation_id: str,
        high_value_confirmed: bool = False,
    ) -> dict[str, Any]:
        """Place an order using a valid confirmation_id (orders > ₹2,000 require high_value_confirmed=True)."""
        try:
            async with AsyncSessionLocal() as db:
                user = await _get_authenticated_user(db, user_id_var)
                order = await commerce.place_order(
                    db=db,
                    user_id=user.id,
                    confirmation_id=confirmation_id,
                    high_value_confirmed=high_value_confirmed,
                )
            return order.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_payload(exc)

    @mcp.tool()
    async def track_order(order_id: str) -> dict[str, Any]:
        """Track the live simulated status of an order by order_id."""
        try:
            async with AsyncSessionLocal() as db:
                user = await _get_authenticated_user(db, user_id_var)
                order = await commerce.track_order(db=db, user_id=user.id, order_id=order_id)
            return order.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_payload(exc)

    @mcp.tool()
    async def cancel_order(order_id: str) -> dict[str, Any]:
        """Cancel an order if it has not yet progressed past cancellable stages."""
        try:
            async with AsyncSessionLocal() as db:
                user = await _get_authenticated_user(db, user_id_var)
                order = await commerce.cancel_order(db=db, user_id=user.id, order_id=order_id)
            return order.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_payload(exc)