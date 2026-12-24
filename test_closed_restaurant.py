
from app.cart import CartService
from app.commerce import commerce
from app.user_store import users


print("--- CLOSED RESTAURANT PROTECTION TEST ---")

# Create a temporary test user with no dietary restrictions
test_user_id = "closed_restaurant_test_user"

class TestProfile:
    diet = "nonveg"
    allergens = []

users[test_user_id] = TestProfile()

# Confirm the restaurant is closed
restaurant = commerce.get_restaurant("R052")
print("Restaurant:", restaurant["name"])
print("Is open:", restaurant["is_open"])

# Try adding a dish from the closed restaurant
cart = CartService()

try:
    cart.add_to_cart(test_user_id, "D1276", 1)
    print("\nTEST FAILED: Dish was added to cart.")
except ValueError as error:
    print("\nExpected rejection:", error)

    if str(error) == "Restaurant is currently closed":
        print("\nCLOSED RESTAURANT TEST PASSED!")
    else:
        print("\nTEST FAILED: Unexpected rejection.")

# Clean up temporary test user
users.pop(test_user_id, None)
