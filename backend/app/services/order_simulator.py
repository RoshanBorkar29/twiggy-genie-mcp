from datetime import datetime,timezone

from app.models import Order

CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED"}
TERMINAL_STATUSES = {"DELIVERED", "CANCELLED"}
DELIVERY_BUFFER_MINUTES = 15

def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes to UTC so subtraction never raises TypeError."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt

def estimate_eta_minutes(max_prep_minutes: int) -> int:
    """Estimate total delivery ETA in minutes from the slowest dish's prep time."""
    return max(15, max_prep_minutes + DELIVERY_BUFFER_MINUTES)


def compute_simulated_status(placed_at:datetime,eta_minutes:int,current_status:str,now:datetime|None=None)->str:
    if current_status in TERMINAL_STATUSES:
        return current_status

    current_Time=_ensure_utc(now or datetime.now(timezone.utc))
    placed_time=_ensure_utc(placed_at)
    elapsed_minutes=max(0.0,(current_Time-placed_time).total_seconds()/60.0)
    progress=elapsed_minutes/max(eta_minutes,1)

    if progress >= 1.0:
        return "DELIVERED"
    if progress >= 0.65:
        return "OUT_FOR_DELIVERY"
    if progress >= 0.30:
        return "PREPARING"
    if progress >= 0.10:
        return "ACCEPTED"
    return "PLACED"





def compute_remaining_eta(
    placed_at: datetime,
    eta_minutes: int,
    status: str,
    now: datetime | None = None,
) -> int:
    """Return remaining ETA in minutes (0 for terminal states)."""
    if status in TERMINAL_STATUSES:
        return 0

    current_time = _ensure_utc(now or datetime.now(timezone.utc))
    placed_time = _ensure_utc(placed_at)
    elapsed_minutes = max(0.0, (current_time - placed_time).total_seconds() / 60.0)
    return max(0, round(eta_minutes - elapsed_minutes))

def can_cancel_order(status: str) -> bool:
    """Return True if the order is still early enough in its lifecycle to cancel."""
    return status in CANCELLABLE_STATUSES


def sync_order_status(order: Order, now: datetime | None = None) -> Order:
    """Advance an Order's status in-place based on the current timestamp."""
    order.status = compute_simulated_status(
        placed_at=order.placed_at,
        eta_minutes=order.eta_minutes,
        current_status=order.status,
        now=now,
    )
    return order
