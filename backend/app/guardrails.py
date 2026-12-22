from datetime import datetime,timezone,timedelta
import json
import hashlib

from app.models import CartItem,Dish,OrderConfirmation,Restaurant,User


HIGH_VALUE_THRESHOLD_INR=2000
CONFIRMATION_TTL_MINUTES=10

class GuardrailError(Exception):
    """Raised when a commerce action violates a deterministic code-level guardrail."""
    def __init__(self,code:str,message:str)->None:
        self.code=code
        self.message=message
        super().__init__(message)


def validate_diet(user_diet:str,dish:Dish)->None:
    diet=(user_diet or "veg").strip().lower()
    dish_veg_type=(dish.veg_type or "").strip().lower()

    if diet=="jain":
        if dish_veg_type != "veg" or not dish.jain_friendly:
            raise GuardrailError(
                "DIET_VIOLATION",
                f"Dish '{dish.name}' is not Jain-friendly.",
            )
        return
    if diet == "veg":
        if dish_veg_type != "veg":
            raise GuardrailError(
                "DIET_VIOLATION",
                f"Dish '{dish.name}' ({dish.veg_type}) violates vegetarian diet.",
            )
        return
        
    if diet == "eggetarian":
        if dish_veg_type not in ("veg", "egg", "eggetarian"):
            raise GuardrailError(
                "DIET_VIOLATION",
                f"Dish '{dish.name}' ({dish.veg_type}) violates eggetarian diet.",
            )
        return
    if diet != "nonveg":
        raise GuardrailError("DIET_VIOLATION", f"Unsupported diet preference: '{user_diet}'.")



def validate_allergens(user_allergens:list[str],dish:Dish)->None:
    """Reject a dish if any of its allergens overlap with the user's restricted allergens."""
    user_set = {a.strip().lower() for a in (user_allergens or []) if a and a.strip()}
    dish_set = {a.strip().lower() for a in (dish.allergens or []) if a and a.strip()}

    conflicts=sorted(user_set & dish_set)

    if conflicts:
        raise GuardrailError(
            "ALLERGEN_CONFLICT",
            f"Dish '{dish.name}' contains restricted allergen(s): {', '.join(conflicts)}.",
        )
def validate_restaurant_open(restaurant: Restaurant) -> None:
    """Reject orders or cart additions from closed restaurants."""
    if not restaurant.is_open:
        raise GuardrailError(
            "RESTAURANT_CLOSED",
            f"Restaurant '{restaurant.name}' is currently closed.",
        )

def validate_single_restaurant_cart(
    existing_items: list[CartItem], target_restaurant_id: str
) -> None:
    """Ensure a cart only contains items from a single restaurant."""
    if existing_items and any(item.restaurant_id != target_restaurant_id for item in existing_items):
        raise GuardrailError(
            "MIXED_RESTAURANT",
            "Your cart already has items from another restaurant. Clear the cart first.",
        )

def validate_add_to_cart(
    user: User,
    restaurant: Restaurant,
    dish: Dish,
    existing_items: list[CartItem],
) -> None:
    """Run all pre-cart guardrails before adding a dish to the user's cart."""
    validate_restaurant_open(restaurant)
    validate_single_restaurant_cart(existing_items, restaurant.id)
    validate_diet(user.diet, dish)
    validate_allergens(user.allergens, dish)

def compute_cart_hash(cart_items: list[CartItem]) -> str:
    """Compute a deterministic SHA-256 hash representing the current cart contents."""
    # 1. Sort items by dish_id so hash is independent of DB row order.
    normalized = sorted(
        (
            {
                "restaurant_id": item.restaurant_id,
                "dish_id": item.dish_id,
                "quantity": item.quantity,
            }
            for item in cart_items
        ),
        key=lambda x: x["dish_id"],
    )
    # 2. Serialize canonically and return the SHA-256 hex digest.
    payload = json.dumps(normalized, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def requires_high_value_confirmation(total_amount: int) -> bool:
    """Return True if the order total exceeds the high-value threshold (₹2,000)."""
    return total_amount > HIGH_VALUE_THRESHOLD_INR


def confirmation_expiry() -> datetime:
    """Return the UTC expiration timestamp for a newly created OrderConfirmation."""
    return datetime.now(timezone.utc) + timedelta(minutes=CONFIRMATION_TTL_MINUTES)


def validate_order_confirmation(
    confirmation: OrderConfirmation | None,
    user_id: str,
    current_cart_hash: str,
    high_value_confirmed: bool = False,
) -> None:
    """Validate confirmation_id existence, ownership, expiry, cart hash, and high-value cap."""
    # 1. Verify confirmation exists, belongs to this user, and hasn't been used.
    if confirmation is None or confirmation.user_id != user_id:
        raise GuardrailError(
            "INVALID_CONFIRMATION",
            "Invalid confirmation_id. Please preview your order first.",
        )
    if confirmation.used:
        raise GuardrailError(
            "INVALID_CONFIRMATION",
            "This confirmation_id has already been used. Please preview your order again.",
        )

    # 2. Verify confirmation has not expired (normalize naive datetimes to UTC if needed).
    expires_at = confirmation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        raise GuardrailError(
            "EXPIRED_CONFIRMATION",
            "confirmation_id has expired. Please preview your order again.",
        )

    # 3. Verify the cart has not changed since preview_order was called.
    if confirmation.cart_hash != current_cart_hash:
        raise GuardrailError(
            "CART_MISMATCH",
            "Your cart changed after previewing the order. Please preview your order again.",
        )

    # 4. Enforce explicit re-confirmation for high-value orders (> ₹2,000).
    if confirmation.requires_high_value_confirm and not high_value_confirmed:
        raise GuardrailError(
            "HIGH_VALUE_CONFIRM_REQUIRED",
            (
                f"Order total (₹{confirmation.total_amount}) exceeds ₹{HIGH_VALUE_THRESHOLD_INR}. "
                "Explicit high_value_confirmed=True is required to place this order."
            ),
        )
