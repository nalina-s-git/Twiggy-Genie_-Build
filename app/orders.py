
import uuid
import time
import math
import os
from functools import wraps
from threading import RLock

from app.cart import cart_service
from app.commerce import commerce
from app.user_store import users


def _order_operation_locked(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            with cart_service._lock:
                return method(self, *args, **kwargs)
    return wrapped


class OrderService:
    def __init__(self):
        self.orders = {}
        self.pending_confirmations = {}
        self._lock = RLock()
        self.confirmation_expiry_seconds = 300
        self.high_value_threshold = 2000

        # These are configurable estimates, not live routing data.
        self.road_distance_factor = float(
            os.getenv("TWIGGY_ROAD_DISTANCE_FACTOR", "1.3")
        )
        self.average_delivery_speed_kmph = float(
            os.getenv("TWIGGY_ESTIMATED_DELIVERY_SPEED_KMPH", "20")
        )

    @_order_operation_locked
    def invalidate_pending_confirmations(self, user_id):
        """Invalidate outstanding previews after an authenticated profile change."""
        stale_ids = [
            confirmation_id
            for confirmation_id, confirmation in self.pending_confirmations.items()
            if confirmation.get("user_id") == user_id and not confirmation.get("used")
        ]
        for confirmation_id in stale_ids:
            self.pending_confirmations.pop(confirmation_id, None)
        return len(stale_ids)

    def _validate_delivery_city(self, user_id, restaurant):
        """Ensure restaurant and delivery address belong to the same city."""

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

    @staticmethod
    def _validate_order_budget(profile, total):
        budget = getattr(profile, "budget", None)
        if budget is not None and float(total) > float(budget):
            raise ValueError(
                f"Order total ?{float(total):.2f} exceeds your budget "
                f"?{float(budget):.2f}. Please update your cart."
            )

    def _calculate_distance_km(
        self,
        latitude1,
        longitude1,
        latitude2,
        longitude2
    ):
        """Calculate straight-line distance using the Haversine formula."""

        earth_radius_km = 6371.0

        lat1 = math.radians(latitude1)
        lon1 = math.radians(longitude1)
        lat2 = math.radians(latitude2)
        lon2 = math.radians(longitude2)

        delta_lat = lat2 - lat1
        delta_lon = lon2 - lon1

        a = (
            math.sin(delta_lat / 2) ** 2
            + math.cos(lat1)
            * math.cos(lat2)
            * math.sin(delta_lon / 2) ** 2
        )

        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

        return earth_radius_km * c

    def _calculate_delivery_eta(
        self,
        profile,
        restaurant,
        cart_items
    ):
        """
        Estimate preparation time plus travel time.

        Travel time uses straight-line distance adjusted by a road factor
        and configurable average speed. It is not a live route estimate.
        """

        delivery_latitude = getattr(
            profile,
            "delivery_latitude",
            None
        )
        delivery_longitude = getattr(
            profile,
            "delivery_longitude",
            None
        )

        restaurant_latitude = restaurant.get("lat")
        restaurant_longitude = restaurant.get("lng")

        if (
            delivery_latitude is None
            or delivery_longitude is None
            or restaurant_latitude is None
            or restaurant_longitude is None
        ):
            return {
                "delivery_eta_minutes": None,
                "prep_minutes": None,
                "estimated_travel_minutes": None,
                "estimated_road_distance_km": None,
                "eta_status": "unavailable_missing_coordinates",
                "eta_method": None
            }

        if self.average_delivery_speed_kmph <= 0:
            raise ValueError(
                "Estimated delivery speed must be greater than zero"
            )

        distance_km = self._calculate_distance_km(
            float(restaurant_latitude),
            float(restaurant_longitude),
            float(delivery_latitude),
            float(delivery_longitude)
        )

        estimated_road_distance_km = (
            distance_km * self.road_distance_factor
        )

        travel_minutes = math.ceil(
            estimated_road_distance_km
            / self.average_delivery_speed_kmph
            * 60
        )

        preparation_times = []

        for item in cart_items:
            dish = commerce.get_dish(item["dish_id"])

            if dish is not None:
                prep_time = dish.get("prep_minutes")

                if prep_time is not None:
                    preparation_times.append(int(prep_time))

        if not preparation_times:
            # Simulator fallback: disclose the default rather than
            # returning no ETA when a dish record lacks prep_minutes.
            prep_minutes = 20
            total_eta = prep_minutes + travel_minutes
            return {
                "delivery_eta_minutes": total_eta,
                "prep_minutes": prep_minutes,
                "estimated_travel_minutes": travel_minutes,
                "estimated_road_distance_km": round(
                    estimated_road_distance_km, 2
                ),
                "eta_status": "estimated_with_default_preparation_time",
                "eta_method": "coordinate_based_approximation"
            }

        # Assumes dishes from one restaurant can be prepared in parallel.
        prep_minutes = max(preparation_times)

        total_eta = prep_minutes + travel_minutes

        return {
            "delivery_eta_minutes": total_eta,
            "prep_minutes": prep_minutes,
            "estimated_travel_minutes": travel_minutes,
            "estimated_road_distance_km": round(
                estimated_road_distance_km, 2
            ),
            "eta_status": "estimated",
            "eta_method": "coordinate_based_approximation"
        }

    @_order_operation_locked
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

        profile = self._validate_delivery_city(
            user_id,
            restaurant
        )
        self._validate_order_budget(profile, cart["total"])

        delivery_address = profile.address

        eta_details = self._calculate_delivery_eta(
            profile,
            restaurant,
            cart["items"]
        )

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
                "delivery_address": delivery_address,
                "eta_details": eta_details.copy()
            },
            "created_at": time.time(),
            "used": False,
            "is_high_value": is_high_value,
            "high_value_confirmed": False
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

        if eta_details["delivery_eta_minutes"] is not None:
            message += (
                f" Estimated delivery time: "
                f"{eta_details['delivery_eta_minutes']} minutes."
            )
        else:
            message += (
                " Delivery ETA is unavailable because "
                "delivery coordinates or preparation time are missing."
            )

        return {
            "confirmation_id": confirmation_id,
            "restaurant": restaurant["name"],
            "items": cart["items"],
            "total": cart["total"],
            "delivery_address": delivery_address,
            **eta_details,
            "is_high_value": is_high_value,
            "requires_explicit_confirmation": True,
            "message": message
        }

    @_order_operation_locked
    def authorize_high_value_confirmation(self, user_id, confirmation_id):
        """Record the second confirmation received through the authenticated chat API."""
        confirmation = self.pending_confirmations.get(confirmation_id)

        if confirmation is None:
            raise ValueError("Invalid confirmation ID")
        if confirmation.get("user_id") != user_id:
            raise ValueError("Confirmation does not belong to this user")
        if confirmation.get("used"):
            raise ValueError("Confirmation ID has already been used")

        age = time.time() - confirmation.get("created_at", 0)
        if age > self.confirmation_expiry_seconds:
            self.pending_confirmations.pop(confirmation_id, None)
            raise ValueError("Confirmation ID has expired")
        if not confirmation.get("is_high_value"):
            raise ValueError("This order does not require high-value confirmation")

        confirmation["high_value_confirmed"] = True
        return True

    @_order_operation_locked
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
            confirmation.get("is_high_value", False)
            and not confirmation.get("high_value_confirmed", False)
        ):
            raise ValueError(
                "A separate high-value confirmation is required before placing this order"
            )

        snapshot = confirmation["cart_snapshot"]
        delivery_address = snapshot.get("delivery_address")
        if not isinstance(delivery_address, str) or not delivery_address.strip():
            raise ValueError(
                "A delivery address is required before placing an order. "
                "Save your address and preview the order again."
            )

        restaurant = commerce.get_restaurant(
            snapshot["restaurant_id"]
        )

        if restaurant is None or not restaurant["is_open"]:
            raise ValueError("Restaurant is currently closed")

        # Revalidate delivery eligibility at placement time.
        profile = self._validate_delivery_city(
            user_id,
            restaurant
        )
        self._validate_order_budget(profile, snapshot["total"])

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
            **snapshot["eta_details"],
            "status": "PLACED",
            "created_at": time.time()
        }

        self.orders[order_id] = order
        confirmation["used"] = True

        cart_service.clear_cart(user_id)

        return order

    def _advance_order_lifecycle(self, order):
        """Advance simulated delivery state using elapsed time since placement.

        The simulator is polling-based: track_order (and cancellation checks)
        refresh the state. It does not create background threads.
        """
        status = order.get("status")
        if status in {"CANCELLED", "DELIVERED"}:
            return order

        try:
            elapsed = max(0.0, time.time() - float(order.get("created_at")))
        except (TypeError, ValueError):
            return order

        def _duration(env_name, default):
            try:
                return max(0.0, float(os.getenv(env_name, str(default))))
            except (TypeError, ValueError):
                return float(default)

        # Time spent in each state. Defaults complete the demo lifecycle in 35s.
        placed_s = _duration("TWIGGY_ORDER_PLACED_SECONDS", 5)
        accepted_s = _duration("TWIGGY_ORDER_ACCEPTED_SECONDS", 5)
        preparing_s = _duration("TWIGGY_ORDER_PREPARING_SECONDS", 10)
        out_for_delivery_s = _duration("TWIGGY_ORDER_OUT_FOR_DELIVERY_SECONDS", 15)

        accepted_at = placed_s
        preparing_at = accepted_at + accepted_s
        out_for_delivery_at = preparing_at + preparing_s
        delivered_at = out_for_delivery_at + out_for_delivery_s

        if elapsed >= delivered_at:
            next_status = "DELIVERED"
        elif elapsed >= out_for_delivery_at:
            next_status = "OUT_FOR_DELIVERY"
        elif elapsed >= preparing_at:
            next_status = "PREPARING"
        elif elapsed >= accepted_at:
            next_status = "ACCEPTED"
        else:
            next_status = "PLACED"

        if next_status != status:
            now = time.time()
            history = order.setdefault("status_history", [])
            if not history and status:
                history.append({"status": status, "timestamp": order.get("created_at", now)})
            order["status"] = next_status
            history.append({"status": next_status, "timestamp": now})
        return order

    def track_order(self, user_id, order_id):
        with self._lock:
            order = self.orders.get(order_id)
            if order is None or order.get("user_id") != user_id:
                raise ValueError("Order not found")
            self._advance_order_lifecycle(order)
            return order

    @_order_operation_locked
    def cancel_order(self, user_id, order_id):
        order = self.orders.get(order_id)

        if order is None or order["user_id"] != user_id:
            raise ValueError("Order not found")

        self._advance_order_lifecycle(order)
        if order["status"] not in ["PLACED", "ACCEPTED"]:
            raise ValueError("This order can no longer be cancelled")

        order["status"] = "CANCELLED"

        return order


order_service = OrderService()
