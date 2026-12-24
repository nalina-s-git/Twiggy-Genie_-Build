
from pydantic import BaseModel, Field
from typing import Optional


class UserProfile(BaseModel):
    diet: str = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: float = 500
    address: Optional[str] = None

    # Optional delivery coordinates for ETA calculation.
    delivery_latitude: Optional[float] = Field(
        default=None,
        ge=-90,
        le=90
    )

    delivery_longitude: Optional[float] = Field(
        default=None,
        ge=-180,
        le=180
    )


class CartItem(BaseModel):
    dish_id: str
    restaurant_id: str
    name: str
    quantity: int = 1
    price: float


class OrderItem(BaseModel):
    dish_id: str
    name: str
    quantity: int
    price: float


class Order(BaseModel):
    order_id: str
    user_id: str
    restaurant_id: str
    items: list[OrderItem]
    total: float
    status: str = "PLACED"
    confirmation_id: Optional[str] = None

    # Estimated delivery time in minutes.
    # None means ETA is currently unavailable.
    delivery_eta_minutes: Optional[int] = Field(
        default=None,
        ge=0
    )
