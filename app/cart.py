
from app.commerce import commerce
from app.user_store import users
from functools import wraps
from threading import RLock


def _cart_operation_locked(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapped


class CartService:
    def __init__(self):
        self.carts = {}
        self._lock = RLock()

    def _validate_budget(self, profile, items):
        budget = getattr(profile, "budget", None)
        if budget is None:
            return

        total = sum(
            float(item["price"]) * int(item["quantity"])
            for item in items
        )

        if total > float(budget):
            raise ValueError(
                f"Cart total ?{total:.2f} exceeds your budget "
                f"?{float(budget):.2f}"
            )

    @_cart_operation_locked
    def add_to_cart(self, user_id, dish_id, quantity=1):
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
            raise ValueError("Quantity must be a positive integer")

        dish = commerce.get_dish(dish_id)

        if dish is None:
            raise ValueError("Dish not found")

        restaurant = commerce.get_restaurant(dish["restaurant_id"])

        if restaurant is None:
            raise ValueError("Restaurant not found")

        if not restaurant["is_open"]:
            raise ValueError("Restaurant is currently closed")

        # User profile safety checks
        profile = users.get(user_id)

        if profile is None:
            raise ValueError("User profile not found")

        # Validate restaurant city against user's delivery city.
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

        diet = profile.diet.lower()
        veg_type = dish["veg_type"].lower()

        if diet == "veg" and veg_type != "veg":
            raise ValueError(
                "This dish does not match your vegetarian diet"
            )

        if diet == "jain":
            if veg_type != "veg" or not dish["jain_friendly"]:
                raise ValueError(
                    "This dish is not suitable for a Jain diet"
                )

        if diet == "eggetarian" and veg_type == "nonveg":
            raise ValueError(
                "This dish does not match your eggetarian diet"
            )

        user_allergens = {
            allergen.lower()
            for allergen in profile.allergens
        }

        dish_allergens = {
            allergen.lower()
            for allergen in dish.get("allergens", [])
        }

        if user_allergens.intersection(dish_allergens):
            raise ValueError(
                "This dish contains an allergen in your profile"
            )

        existing_cart = self.carts.get(user_id)

        if (
            existing_cart
            and existing_cart["restaurant_id"] != restaurant["id"]
        ):
            raise ValueError(
                "Your cart already contains items from another restaurant. "
                "Clear the cart before switching restaurants."
            )

        proposed_items = (
            [item.copy() for item in existing_cart["items"]]
            if existing_cart else []
        )

        existing = next(
            (item for item in proposed_items if item["dish_id"] == dish_id),
            None
        )

        if existing:
            existing["quantity"] += quantity
        else:
            proposed_items.append({
                "dish_id": dish["id"],
                "restaurant_id": restaurant["id"],
                "name": dish["name"],
                "quantity": quantity,
                "price": dish["price"]
            })

        self._validate_budget(profile, proposed_items)

        user_cart = self.carts.setdefault(user_id, {
            "restaurant_id": restaurant["id"],
            "items": []
        })
        user_cart["items"] = proposed_items

        return self.view_cart(user_id)

    @_cart_operation_locked
    def set_quantity(self, user_id, dish_id, quantity):
        """
        Set an existing cart item's quantity to an exact value.
        Unlike add_to_cart(), this does not increment the quantity.
        """

        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
            raise ValueError("Quantity must be a positive integer")

        cart = self.carts.get(user_id)

        if cart is None:
            raise ValueError("Cart is empty")

        existing = next(
            (
                item for item in cart["items"]
                if item["dish_id"] == dish_id
            ),
            None
        )

        if existing is None:
            raise ValueError("Dish not found in your cart")

        profile = users.get(user_id)
        if profile is None:
            raise ValueError("User profile not found")

        proposed_items = [item.copy() for item in cart["items"]]
        proposed_item = next(
            item for item in proposed_items
            if item["dish_id"] == dish_id
        )
        proposed_item["quantity"] = quantity

        self._validate_budget(profile, proposed_items)

        existing["quantity"] = quantity

        return self.view_cart(user_id)

    def update_quantity(self, user_id, dish_id, quantity):
        """
        Alias for set_quantity(), for compatibility with callers
        that use the update_quantity method name.
        """
        return self.set_quantity(user_id, dish_id, quantity)

    @_cart_operation_locked
    def view_cart(self, user_id):
        cart = self.carts.get(user_id)

        if cart is None:
            return {
                "user_id": user_id,
                "restaurant_id": None,
                "items": [],
                "total": 0
            }

        total = sum(
            item["price"] * item["quantity"]
            for item in cart["items"]
        )

        return {
            "user_id": user_id,
            "restaurant_id": cart["restaurant_id"],
            "items": cart["items"],
            "total": total
        }

    @_cart_operation_locked
    def remove_from_cart(self, user_id, dish_id):
        cart = self.carts.get(user_id)

        if cart is None:
            raise ValueError("Cart is empty")

        original_count = len(cart["items"])

        cart["items"] = [
            item for item in cart["items"]
            if item["dish_id"] != dish_id
        ]

        if len(cart["items"]) == original_count:
            raise ValueError("Dish not found in your cart")

        if not cart["items"]:
            self.carts.pop(user_id, None)

        return self.view_cart(user_id)

    @_cart_operation_locked
    def clear_cart(self, user_id):
        self.carts.pop(user_id, None)
        return self.view_cart(user_id)


cart_service = CartService()
