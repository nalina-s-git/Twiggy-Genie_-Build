
import uuid
import time
import math
import os

from app.cart import cart_service
from app.commerce import commerce
from app.user_store import users


class OrderService:
    def __init__(self):
        self.orders = {}
        self.pending_confirmations = {}
        self.confirmation_expiry_seconds = 300
        self.high_value_threshold = 2000

        # These are configurable estimates, not live routing data.
        self.road_distance_factor = float(
            os.getenv("TWIGGY_ROAD_DISTANCE_FACTOR", "1.3")
        )
        self.average_delivery_speed_kmph = float(
            os.getenv("TWIGGY_ESTIMATED_DELIVERY_SPEED_KMPH", "20")
        )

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
            return {
                "delivery_eta_minutes": None,
                "prep_minutes": None,
                "estimated_travel_minutes": travel_minutes,
                "estimated_road_distance_km": round(
                    estimated_road_distance_km, 2
                ),
                "eta_status": "unavailable_missing_preparation_time",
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

        snapshot = confirmation["cart_snapshot"]

        restaurant = commerce.get_restaurant(
            snapshot["restaurant_id"]
        )

        if restaurant is None or not restaurant["is_open"]:
            raise ValueError("Restaurant is currently closed")

        # Revalidate delivery eligibility at placement time.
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
            **snapshot["eta_details"],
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
