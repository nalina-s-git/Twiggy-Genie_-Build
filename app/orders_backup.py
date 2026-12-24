import uuid
import time

from app.cart import cart_service
from app.commerce import commerce
from app.user_store import users


class OrderService:
    def __init__(self):
        self.orders = {}
        self.pending_confirmations = {}
        self.confirmation_expiry_seconds = 300
        self.high_value_threshold = 2000

    def _validate_delivery_city(self, user_id, restaurant):
        """Ensure the restaurant and delivery address belong to the same city."""

        profile = users.get(user_id)

        if profile is None:
            raise ValueError("User profile not found")

        user_city = getattr(profile, "city", None)
        restaurant_city = restaurant.get("city")

        if not user_city or not restaurant_city:
            raise ValueError(
                "User delivery city or restaurant city is unavailable"
            )

        if user_city.strip().casefold() != restaurant_city.strip().casefold():
            raise ValueError(
                f"{restaurant['name']} is located in {restaurant_city} "
                f"and cannot serve a delivery address in {user_city}. "
                f"Please choose a restaurant in {user_city}."
            )

        return profile

    def preview_order(self, user_id):
        cart = cart_service.view_cart(user_id)

        if not cart["items"]:
            raise ValueError("Cannot preview an empty cart")

        restaurant = commerce.get_restaurant(
            cart["restaurant_id"]
        )

        if restaurant is None:
            raise ValueError("Restaurant not found")

        if not restaurant["is_open"]:
            raise ValueError("Restaurant is currently closed")

        # Verify delivery city before creating a confirmation ID.
        profile = self._validate_delivery_city(
            user_id,
            restaurant
        )

        delivery_address = profile.address

        confirmation_id = str(uuid.uuid4())
        is_high_value = cart["total"] > self.high_value_threshold

        self.pending_confirmations[confirmation_id] = {
            "user_id": user_id,
            "cart_snapshot": {
                "restaurant_id": cart["restaurant_id"],
                "items": [
                    item.copy() for item in cart["items"]
                ],
                "total": cart["total"],
                "delivery_address": delivery_address
            },
            "created_at": time.time(),
            "used": False,
            "is_high_value": is_high_value
        }

        if is_high_value:
            message = (
                "HIGH-VALUE ORDER: Your cart exceeds ₹2,000. "
                "Please review the total and explicitly confirm "
                "before placing this order."
            )
        else:
            message = (
                "Please review your cart and explicitly confirm "
                "before placing this order."
            )

        return {
            "confirmation_id": confirmation_id,
            "restaurant": restaurant["name"],
            "items": cart["items"],
            "total": cart["total"],
            "delivery_address": delivery_address,
            "is_high_value": is_high_value,
            "requires_explicit_confirmation": True,
            "message": message
        }

    def place_order(
        self,
        user_id,
        confirmation_id,
        explicit_confirmation=False
    ):
        confirmation = self.pending_confirmations.get(
            confirmation_id
        )

        if confirmation is None:
            raise ValueError("Invalid confirmation ID")

        if confirmation["user_id"] != user_id:
            raise ValueError("Confirmation does not belong to this user")

        if confirmation["used"]:
            raise ValueError("Confirmation ID has already been used")

        age = time.time() - confirmation["created_at"]

        if age > self.confirmation_expiry_seconds:
            self.pending_confirmations.pop(confirmation_id)
            raise ValueError("Confirmation ID has expired")

        if not explicit_confirmation:
            raise ValueError(
                "Explicit user confirmation is required before placing an order"
            )

        if (
            confirmation["is_high_value"]
            and not explicit_confirmation
        ):
            raise ValueError(
                "Orders above ₹2,000 require explicit confirmation"
            )

        snapshot = confirmation["cart_snapshot"]

        restaurant = commerce.get_restaurant(
            snapshot["restaurant_id"]
        )

        if restaurant is None or not restaurant["is_open"]:
            raise ValueError("Restaurant is currently closed")

        # Recheck delivery eligibility at the moment of order placement.
        self._validate_delivery_city(
            user_id,
            restaurant
        )

        current_cart = cart_service.view_cart(user_id)

        if (
            current_cart["restaurant_id"] != snapshot["restaurant_id"]
            or current_cart["items"] != snapshot["items"]
            or current_cart["total"] != snapshot["total"]
        ):
            raise ValueError("Cart changed. Please preview again.")

        order_id = "ORD-" + uuid.uuid4().hex[:10].upper()

        order = {
            "order_id": order_id,
            "user_id": user_id,
            "restaurant_id": snapshot["restaurant_id"],
            "items": snapshot["items"],
            "total": snapshot["total"],
            "delivery_address": snapshot["delivery_address"],
            "status": "PLACED",
            "created_at": time.time()
        }

        self.orders[order_id] = order
        confirmation["used"] = True

        cart_service.clear_cart(user_id)

        return order

    def track_order(self, user_id, order_id):
        order = self.orders.get(order_id)

        if order is None or order["user_id"] != user_id:
            raise ValueError("Order not found")

        return order

    def cancel_order(self, user_id, order_id):
        order = self.orders.get(order_id)

        if order is None or order["user_id"] != user_id:
            raise ValueError("Order not found")

        if order["status"] not in ["PLACED", "ACCEPTED"]:
            raise ValueError("This order can no longer be cancelled")

        order["status"] = "CANCELLED"

        return order


order_service = OrderService()