
from types import SimpleNamespace
import pytest

from app.commerce import commerce
from app.cart import CartService
from app.user_store import users
from app.orders import OrderService


@pytest.fixture(autouse=True)
def isolated_commerce_data():
    old_restaurants = commerce.restaurants
    old_dishes = commerce.dishes
    old_index = commerce.dishes_by_restaurant
    old_users = dict(users)

    commerce.restaurants = [
        {"id": "R_OPEN", "name": "Open Kitchen", "city": "Bengaluru",
         "is_open": True, "lat": 12.9, "lng": 77.6},
        {"id": "R_CLOSED", "name": "Closed Kitchen", "city": "Bengaluru",
         "is_open": False, "lat": 12.9, "lng": 77.6},
    ]

    commerce.dishes = [
        {"id": "D_VEG", "restaurant_id": "R_OPEN", "name": "Veg Rice",
         "veg_type": "veg", "jain_friendly": True,
         "allergens": [], "price": 50, "prep_minutes": 10},
        {"id": "D_NONVEG", "restaurant_id": "R_OPEN", "name": "Chicken",
         "veg_type": "nonveg", "jain_friendly": False,
         "allergens": [], "price": 80, "prep_minutes": 10},
        {"id": "D_NONJAIN", "restaurant_id": "R_OPEN", "name": "Onion Dish",
         "veg_type": "veg", "jain_friendly": False,
         "allergens": [], "price": 60, "prep_minutes": 10},
        {"id": "D_PEANUT", "restaurant_id": "R_OPEN", "name": "Peanut Dish",
         "veg_type": "veg", "jain_friendly": True,
         "allergens": ["peanuts"], "price": 50, "prep_minutes": 10},
        {"id": "D_CLOSED", "restaurant_id": "R_CLOSED", "name": "Closed Dish",
         "veg_type": "veg", "jain_friendly": True,
         "allergens": [], "price": 50, "prep_minutes": 10},
    ]

    commerce.dishes_by_restaurant = {"R_OPEN": commerce.dishes[:4],
                                     "R_CLOSED": commerce.dishes[4:]}
    users.clear()

    yield

    commerce.restaurants = old_restaurants
    commerce.dishes = old_dishes
    commerce.dishes_by_restaurant = old_index
    users.clear()
    users.update(old_users)


def make_user(user_id, diet="veg", allergens=None, budget=500):
    users[user_id] = SimpleNamespace(
        diet=diet,
        allergens=allergens or [],
        city="Bengaluru",
        budget=budget,
        address="Test Address",
        delivery_latitude=12.9,
        delivery_longitude=77.6,
    )
    return user_id


def test_vegetarian_rejects_nonveg():
    service = CartService()
    uid = make_user("u_veg", diet="veg")
    with pytest.raises(ValueError, match="vegetarian"):
        service.add_to_cart(uid, "D_NONVEG")


def test_jain_rejects_non_jain_dish():
    service = CartService()
    uid = make_user("u_jain", diet="jain")
    with pytest.raises(ValueError, match="Jain"):
        service.add_to_cart(uid, "D_NONJAIN")


def test_allergen_is_rejected():
    service = CartService()
    uid = make_user("u_allergy", allergens=["peanuts"])
    with pytest.raises(ValueError, match="allergen"):
        service.add_to_cart(uid, "D_PEANUT")


def test_budget_rejects_add_and_preserves_cart():
    service = CartService()
    uid = make_user("u_budget", budget=100)
    service.add_to_cart(uid, "D_VEG")
    with pytest.raises(ValueError, match="exceeds your budget"):
        service.add_to_cart(uid, "D_VEG", quantity=2)
    assert service.view_cart(uid)["total"] == 50


def test_quantity_update_cannot_exceed_budget():
    service = CartService()
    uid = make_user("u_quantity", budget=100)
    service.add_to_cart(uid, "D_VEG")
    with pytest.raises(ValueError, match="exceeds your budget"):
        service.set_quantity(uid, "D_VEG", 3)
    assert service.view_cart(uid)["items"][0]["quantity"] == 1


def test_closed_restaurant_rejects_add():
    service = CartService()
    uid = make_user("u_closed")
    with pytest.raises(ValueError, match="currently closed"):
        service.add_to_cart(uid, "D_CLOSED")


def test_order_budget_defense():
    profile = SimpleNamespace(budget=100)
    with pytest.raises(ValueError, match="exceeds your budget"):
        OrderService._validate_order_budget(profile, 150)
