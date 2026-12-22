from datetime import datetime, timedelta, timezone

import pytest

from app.guardrails import (
    HIGH_VALUE_THRESHOLD_INR,
    GuardrailError,
    compute_cart_hash,
    requires_high_value_confirmation,
    validate_add_to_cart,
    validate_allergens,
    validate_diet,
    validate_order_confirmation,
    validate_restaurant_open,
    validate_single_restaurant_cart,
)
from app.models import CartItem, Dish, OrderConfirmation, Restaurant, User
from app.services.order_simulator import (
    can_cancel_order,
    compute_remaining_eta,
    compute_simulated_status,
)


def _make_user(diet: str = "veg", allergens: list[str] | None = None) -> User:
    return User(
        id="user-1",
        email="test@example.com",
        hashed_password="hashed",
        name="Test User",
        diet=diet,
        allergens=allergens or [],
        city="Bengaluru",
    )


def _make_restaurant(restaurant_id: str = "R001", is_open: bool = True) -> Restaurant:
    return Restaurant(
        id=restaurant_id,
        name="Test Kitchen",
        city="Bengaluru",
        cuisine="South Indian",
        description="Fresh dosas",
        lat=12.97,
        lng=77.59,
        rating=4.5,
        open_hours="08:00-22:00",
        is_open=is_open,
        price_band=2,
    )


def _make_dish(
    dish_id: str = "D001",
    restaurant_id: str = "R001",
    veg_type: str = "veg",
    jain_friendly: bool = False,
    allergens: list[str] | None = None,
    price: int = 250,
) -> Dish:
    return Dish(
        id=dish_id,
        restaurant_id=restaurant_id,
        name=f"Dish {dish_id}",
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        spice_level=2,
        allergens=allergens or [],
        price=price,
        prep_minutes=15,
        rating=4.2,
    )


def _make_cart_item(
    dish_id: str = "D001",
    restaurant_id: str = "R001",
    quantity: int = 1,
) -> CartItem:
    return CartItem(
        id=1,
        user_id="user-1",
        restaurant_id=restaurant_id,
        dish_id=dish_id,
        quantity=quantity,
    )


# ---------------------------------------------------------------------------
# Diet Guardrails
# ---------------------------------------------------------------------------


def test_diet_jain_allows_only_veg_and_jain_friendly() -> None:
    jain_dish = _make_dish(veg_type="veg", jain_friendly=True)
    validate_diet("jain", jain_dish)

    non_jain_veg = _make_dish(veg_type="veg", jain_friendly=False)
    with pytest.raises(GuardrailError) as exc:
        validate_diet("jain", non_jain_veg)
    assert exc.value.code == "DIET_VIOLATION"


def test_diet_veg_rejects_egg_and_nonveg() -> None:
    validate_diet("veg", _make_dish(veg_type="veg"))

    for bad_type in ("egg", "nonveg"):
        with pytest.raises(GuardrailError) as exc:
            validate_diet("veg", _make_dish(veg_type=bad_type))
        assert exc.value.code == "DIET_VIOLATION"


def test_diet_eggetarian_allows_veg_and_egg_rejects_nonveg() -> None:
    validate_diet("eggetarian", _make_dish(veg_type="veg"))
    validate_diet("eggetarian", _make_dish(veg_type="egg"))

    with pytest.raises(GuardrailError) as exc:
        validate_diet("eggetarian", _make_dish(veg_type="nonveg"))
    assert exc.value.code == "DIET_VIOLATION"


def test_diet_nonveg_allows_all() -> None:
    for dish_type in ("veg", "egg", "nonveg"):
        validate_diet("nonveg", _make_dish(veg_type=dish_type))


# ---------------------------------------------------------------------------
# Allergen, Restaurant & Cart Guardrails
# ---------------------------------------------------------------------------


def test_allergens_rejects_case_insensitive_overlap() -> None:
    dish = _make_dish(allergens=["Peanut", "Dairy"])
    with pytest.raises(GuardrailError) as exc:
        validate_allergens(["peanut", "soy"], dish)
    assert exc.value.code == "ALLERGEN_CONFLICT"
    assert "peanut" in exc.value.message.lower()


def test_allergens_allows_safe_dish() -> None:
    dish = _make_dish(allergens=["gluten"])
    validate_allergens(["peanut", "dairy"], dish)


def test_closed_restaurant_rejected() -> None:
    closed = _make_restaurant(is_open=False)
    with pytest.raises(GuardrailError) as exc:
        validate_restaurant_open(closed)
    assert exc.value.code == "RESTAURANT_CLOSED"


def test_mixed_restaurant_cart_rejected() -> None:
    existing = [_make_cart_item(dish_id="D001", restaurant_id="R001")]
    with pytest.raises(GuardrailError) as exc:
        validate_single_restaurant_cart(existing, "R002")
    assert exc.value.code == "MIXED_RESTAURANT"


def test_validate_add_to_cart_passes_when_all_guardrails_satisfied() -> None:
    user = _make_user(diet="jain", allergens=["peanut"])
    restaurant = _make_restaurant(restaurant_id="R001", is_open=True)
    dish = _make_dish(
        dish_id="D002",
        restaurant_id="R001",
        veg_type="veg",
        jain_friendly=True,
        allergens=["dairy"],
    )
    existing = [_make_cart_item(dish_id="D001", restaurant_id="R001")]
    validate_add_to_cart(user, restaurant, dish, existing)


# ---------------------------------------------------------------------------
# Cart Hash & Order Confirmation Guardrails
# ---------------------------------------------------------------------------


def test_cart_hash_is_order_independent_and_detects_changes() -> None:
    items_a = [_make_cart_item("D001", "R001", 1), _make_cart_item("D002", "R001", 2)]
    items_b = [_make_cart_item("D002", "R001", 2), _make_cart_item("D001", "R001", 1)]
    items_changed = [_make_cart_item("D001", "R001", 2), _make_cart_item("D002", "R001", 2)]

    assert compute_cart_hash(items_a) == compute_cart_hash(items_b)
    assert compute_cart_hash(items_a) != compute_cart_hash(items_changed)


def test_high_value_threshold_boundary() -> None:
    assert requires_high_value_confirmation(HIGH_VALUE_THRESHOLD_INR) is False
    assert requires_high_value_confirmation(HIGH_VALUE_THRESHOLD_INR + 1) is True


def test_order_confirmation_rejects_missing_used_expired_and_mismatch() -> None:
    cart_hash = "abc123"
    now = datetime.now(timezone.utc)

    # Missing
    with pytest.raises(GuardrailError) as exc:
        validate_order_confirmation(None, "user-1", cart_hash)
    assert exc.value.code == "INVALID_CONFIRMATION"

    # Already used
    used_conf = OrderConfirmation(
        id="conf-1",
        user_id="user-1",
        cart_hash=cart_hash,
        total_amount=500,
        requires_high_value_confirm=False,
        expires_at=now + timedelta(minutes=5),
        used=True,
    )
    with pytest.raises(GuardrailError) as exc:
        validate_order_confirmation(used_conf, "user-1", cart_hash)
    assert exc.value.code == "INVALID_CONFIRMATION"

    # Expired
    expired_conf = OrderConfirmation(
        id="conf-2",
        user_id="user-1",
        cart_hash=cart_hash,
        total_amount=500,
        requires_high_value_confirm=False,
        expires_at=now - timedelta(seconds=1),
        used=False,
    )
    with pytest.raises(GuardrailError) as exc:
        validate_order_confirmation(expired_conf, "user-1", cart_hash)
    assert exc.value.code == "EXPIRED_CONFIRMATION"

    # Cart hash mismatch
    mismatch_conf = OrderConfirmation(
        id="conf-3",
        user_id="user-1",
        cart_hash="different-hash",
        total_amount=500,
        requires_high_value_confirm=False,
        expires_at=now + timedelta(minutes=5),
        used=False,
    )
    with pytest.raises(GuardrailError) as exc:
        validate_order_confirmation(mismatch_conf, "user-1", cart_hash)
    assert exc.value.code == "CART_MISMATCH"


def test_order_confirmation_enforces_high_value_reconfirmation() -> None:
    cart_hash = "abc123"
    conf = OrderConfirmation(
        id="conf-hv",
        user_id="user-1",
        cart_hash=cart_hash,
        total_amount=2500,
        requires_high_value_confirm=True,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        used=False,
    )

    with pytest.raises(GuardrailError) as exc:
        validate_order_confirmation(conf, "user-1", cart_hash, high_value_confirmed=False)
    assert exc.value.code == "HIGH_VALUE_CONFIRM_REQUIRED"

    # Passes when explicitly re-confirmed
    validate_order_confirmation(conf, "user-1", cart_hash, high_value_confirmed=True)


# ---------------------------------------------------------------------------
# Order Simulator
# ---------------------------------------------------------------------------


def test_order_simulator_lifecycle_progression() -> None:
    placed_at = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
    eta = 40

    assert compute_simulated_status(placed_at, eta, "PLACED", placed_at) == "PLACED"
    assert (
        compute_simulated_status(placed_at, eta, "PLACED", placed_at + timedelta(minutes=5))
        == "ACCEPTED"
    )
    assert (
        compute_simulated_status(placed_at, eta, "PLACED", placed_at + timedelta(minutes=15))
        == "PREPARING"
    )
    assert (
        compute_simulated_status(placed_at, eta, "PLACED", placed_at + timedelta(minutes=28))
        == "OUT_FOR_DELIVERY"
    )
    assert (
        compute_simulated_status(placed_at, eta, "PLACED", placed_at + timedelta(minutes=40))
        == "DELIVERED"
    )
    assert (
        compute_simulated_status(placed_at, eta, "CANCELLED", placed_at + timedelta(minutes=40))
        == "CANCELLED"
    )
    assert compute_remaining_eta(placed_at, eta, "PREPARING", placed_at + timedelta(minutes=15)) == 25
    assert compute_remaining_eta(placed_at, eta, "DELIVERED", placed_at + timedelta(minutes=40)) == 0
    assert can_cancel_order("PLACED") is True
    assert can_cancel_order("ACCEPTED") is True
    assert can_cancel_order("OUT_FOR_DELIVERY") is False
