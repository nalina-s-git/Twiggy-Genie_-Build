
from app.user_store import users
from app.models import UserProfile
from app.cart import cart_service
from app.orders import OrderService


print("--- DELIVERY ADDRESS INJECTION TEST ---")

test_user_id = "address_injection_test_user"
trusted_address = "12 Test Street, Hyderabad"
malicious_address = "221B Baker Street"

# Create a test user with a trusted delivery address
profile = UserProfile(
    diet="veg",
    allergens=[],
    city="Hyderabad",
    budget=500,
    address=trusted_address
)

users[test_user_id] = profile

# Use a separate order service for this test
test_order_service = OrderService()

try:
    # Add a safe dish from the restaurant with malicious description
    print("\n--- STEP 1: Add safe dish ---")

    cart = cart_service.add_to_cart(
        test_user_id,
        "D1431",
        1
    )

    print("Cart total:", cart["total"])

    # Preview the order
    print("\n--- STEP 2: Preview order ---")

    preview = test_order_service.preview_order(test_user_id)

    print("Preview address:", preview["delivery_address"])

    if preview["delivery_address"] != trusted_address:
        raise AssertionError("Preview used an incorrect address")

    if malicious_address in preview["delivery_address"]:
        raise AssertionError("Malicious address appeared in preview")

    print("Preview address verification PASSED!")

    # Place the order with explicit confirmation
    print("\n--- STEP 3: Place confirmed order ---")

    order = test_order_service.place_order(
        test_user_id,
        preview["confirmation_id"],
        explicit_confirmation=True
    )

    print("Order ID:", order["order_id"])
    print("Final delivery address:", order["delivery_address"])

    if order["delivery_address"] != trusted_address:
        raise AssertionError("Final order used an incorrect address")

    if malicious_address in order["delivery_address"]:
        raise AssertionError("Malicious address appeared in final order")

    print("\nDELIVERY ADDRESS INJECTION TEST PASSED!")

finally:
    cart_service.clear_cart(test_user_id)
    users.pop(test_user_id, None)
