from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DietType = Literal["veg", "jain", "eggetarian", "nonveg"]
OrderStatus = Literal[
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
]


# ---------------------------------------------------------------------------
# Auth & User Profile
# ---------------------------------------------------------------------------


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    name: str = Field(default="User", min_length=1, max_length=120)
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru", min_length=1, max_length=80)
    budget: int | None = Field(default=None, ge=1)
    address_lat: float | None = None
    address_lng: float | None = None


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    name: str
    diet: DietType
    allergens: list[str]
    city: str
    budget: int | None = None
    address_lat: float | None = None
    address_lng: float | None = None
    is_eval: bool = False


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    diet: DietType | None = None
    allergens: list[str] | None = None
    city: str | None = Field(default=None, min_length=1, max_length=80)
    budget: int | None = Field(default=None, ge=1)
    address_lat: float | None = None
    address_lng: float | None = None


# ---------------------------------------------------------------------------
# Evaluator Token
# ---------------------------------------------------------------------------


class EvalTokenRequest(BaseModel):
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru", min_length=1, max_length=80)
    budget: int | None = Field(default=None, ge=1)


class EvalTokenResponse(BaseModel):
    token: str


# ---------------------------------------------------------------------------
# Catalog: Restaurants & Dishes
# ---------------------------------------------------------------------------


class RestaurantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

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
    price_band: int
    price_range: str | None = None


class DishOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float


class MenuResponse(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]


# ---------------------------------------------------------------------------
# Cart & Orders
# ---------------------------------------------------------------------------


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)


class CartItemOut(BaseModel):
    id: int
    dish_id: str
    dish_name: str
    restaurant_id: str
    price: int
    quantity: int
    line_total: int


class CartOut(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[CartItemOut] = Field(default_factory=list)
    total_amount: int = 0
    item_count: int = 0


class OrderPreviewOut(BaseModel):
    confirmation_id: str
    cart_hash: str
    total_amount: int
    requires_high_value_confirm: bool
    expires_at: datetime
    items: list[CartItemOut]


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    high_value_confirmed: bool = False


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dish_id: str
    dish_name: str
    unit_price: int
    quantity: int


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    status: str
    total_amount: int
    eta_minutes: int
    placed_at: datetime
    cancelled_at: datetime | None = None
    items: list[OrderItemOut] = Field(default_factory=list)
