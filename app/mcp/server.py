
import os
import logging
import jwt

from mcp.server.transport_security import TransportSecuritySettings
from mcp.server.mcpserver import MCPServer, Context
from mcp.server.auth.provider import TokenVerifier, AccessToken
from mcp.server.auth.settings import AuthSettings

from app.user_store import users
from app.commerce import commerce
from app.cart import cart_service
from app.orders import order_service
from app.auth import JWT_SECRET, JWT_ALGORITHM


logger = logging.getLogger(__name__)


MCP_PUBLIC_BASE_URL = os.getenv(
    "MCP_PUBLIC_BASE_URL",
    "http://127.0.0.1:8000"
).strip().rstrip("/")

if not MCP_PUBLIC_BASE_URL.startswith(("http://", "https://")):
    raise RuntimeError(
        "MCP_PUBLIC_BASE_URL must be an absolute HTTP(S) URL"
    )


class JWTTokenVerifier(TokenVerifier):

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            payload = jwt.decode(
                token,
                JWT_SECRET,
                algorithms=[JWT_ALGORITHM],
                options={"require": ["exp", "sub"]}
            )

            user_id = payload.get("sub")
            expires_at = payload.get("exp")

            logger.debug("diagnostic_event_redacted")
            logger.debug("diagnostic_event_redacted")
            logger.debug("diagnostic_event_redacted")
            logger.debug("diagnostic_event_redacted")

            if not user_id:
                logger.debug("diagnostic_event_redacted")
                return None

            if user_id not in users:
                logger.debug("diagnostic_event_redacted")
                return None

            logger.debug("diagnostic_event_redacted")

            return AccessToken(
                token=token,
                client_id=user_id,
                subject=user_id,
                scopes=["twiggy"],
                expires_at=int(expires_at) if expires_at else None,
            )

        except jwt.ExpiredSignatureError:
            logger.debug("diagnostic_event_redacted")
            return None

        except jwt.InvalidTokenError as exc:
            logger.debug("diagnostic_event_redacted")
            return None

        except Exception as exc:
            logger.error(
                "MCP token verification failed: %s",
                type(exc).__name__
            )
            return None


mcp = MCPServer(
    name="Twiggy Genie",
    token_verifier=JWTTokenVerifier(),
    auth=AuthSettings(
        issuer_url=MCP_PUBLIC_BASE_URL,
        resource_server_url=f"{MCP_PUBLIC_BASE_URL}/mcp",
        required_scopes=["twiggy"],
        validate_token_resource=False
    )
)


def get_user_id(ctx: Context) -> str:
    request = ctx.request_context.request
    scope = request.scope

    authenticated_user = scope.get("user")

    access_token = getattr(
        authenticated_user,
        "access_token",
        None
    )

    user_id = getattr(
        access_token,
        "subject",
        None
    )

    logger.debug("diagnostic_event_redacted")
    logger.debug("diagnostic_event_redacted")

    if not user_id or user_id not in users:
        raise ValueError("Unauthenticated user")

    return user_id


@mcp.tool()
def search_restaurants(
    city: str = "",
    cuisine: str = "",
    min_rating: float | None = None,
    query: str = "",
    open_only: bool = True,
    ctx: Context = None
):
    """Search restaurants by city, cuisine, rating and availability."""

    user_id = get_user_id(ctx)
    logger.debug("diagnostic_event_redacted")
    logger.debug("diagnostic_event_redacted")
    logger.debug("diagnostic_event_redacted")
    logger.debug("diagnostic_event_redacted")
    logger.debug("diagnostic_event_redacted")
    logger.debug("diagnostic_event_redacted")

    try:
        result = commerce.search_restaurants(
            city=city or None,
            cuisine=cuisine or None,
            min_rating=min_rating,
            query=query or None,
            open_only=open_only
        )

        logger.debug("diagnostic_event_redacted")

        if result is None:
            logger.debug("diagnostic_event_redacted")

            return {
                "success": False,
                "count": 0,
                "restaurants": [],
                "message": "Restaurant search returned no data."
            }

        if isinstance(result, list):
            logger.debug("diagnostic_event_redacted")

            return {
                "success": True,
                "count": len(result),
                "restaurants": result,
                "message": (
                    "Restaurants found."
                    if result
                    else "No restaurants matched the search criteria."
                )
            }

        if isinstance(result, dict):
            logger.debug("diagnostic_event_redacted")
            return result

        logger.debug("diagnostic_event_redacted")

        return {
            "success": True,
            "results": result
        }

    except Exception as exc:
        logger.debug("diagnostic_event_redacted")

        return {
            "success": False,
            "count": 0,
            "restaurants": [],
            "message": "Restaurant search failed.",
            "error": str(exc)
        }


@mcp.tool()
def get_menu(
    restaurant_id: str,
    ctx: Context
):
    """Get a restaurant menu filtered by the user's diet and allergens."""

    user_id = get_user_id(ctx)
    profile = users[user_id]

    return commerce.get_menu(restaurant_id, profile)


@mcp.tool()
def add_to_cart(
    dish_id: str,
    quantity: int = 1,
    ctx: Context = None
):
    """Add a dietary-safe dish to the authenticated user's cart."""

    user_id = get_user_id(ctx)
    profile = users[user_id]

    dish = commerce.get_dish(dish_id)

    if dish is None:
        return {
            "success": False,
            "message": "Dish not found."
        }

    safe_menu = commerce.get_menu(
        dish["restaurant_id"],
        profile
    )

    if not any(item["id"] == dish_id for item in safe_menu):

        user_allergens = {
            allergen.lower()
            for allergen in profile.allergens
        }

        dish_allergens = {
            allergen.lower()
            for allergen in dish.get("allergens", [])
        }

        if user_allergens.intersection(dish_allergens):
            return {
                "success": False,
                "message": (
                    "Cannot add this dish because it contains "
                    "an allergen in your profile."
                )
            }

        return {
            "success": False,
            "message": (
                "Cannot add this dish because it violates "
                "your dietary preference."
            )
        }

    try:
        result = cart_service.add_to_cart(
            user_id,
            dish_id,
            quantity
        )

        return {
            "success": True,
            "cart": result
        }

    except ValueError as error:
        return {
            "success": False,
            "message": str(error)
        }


@mcp.tool()
def view_cart(ctx: Context):
    """View the authenticated user's shopping cart."""

    user_id = get_user_id(ctx)

    return cart_service.view_cart(user_id)


@mcp.tool()
def update_cart_quantity(
    dish_id: str,
    quantity: int,
    ctx: Context
):
    """
    Set an existing cart item's quantity to an exact value.

    This replaces the current quantity. It does not add to it.
    Example: changing quantity from 1 to 2 results in quantity 2.
    """

    user_id = get_user_id(ctx)

    try:
        result = cart_service.set_quantity(
            user_id,
            dish_id,
            quantity
        )

        return {
            "success": True,
            "message": "Cart item quantity updated successfully.",
            "cart": result
        }

    except ValueError as error:
        return {
            "success": False,
            "message": str(error)
        }


@mcp.tool()
def remove_from_cart(
    dish_id: str,
    ctx: Context
):
    """Remove a specific dish completely from the authenticated user's cart."""

    user_id = get_user_id(ctx)

    try:
        result = cart_service.remove_from_cart(
            user_id,
            dish_id
        )

        return {
            "success": True,
            "message": "Item removed from cart successfully.",
            "cart": result
        }

    except ValueError as error:
        return {
            "success": False,
            "message": str(error)
        }


@mcp.tool()
def preview_order(ctx: Context):
    """Preview the cart and indicate whether explicit confirmation is required."""

    user_id = get_user_id(ctx)

    try:
        return order_service.preview_order(user_id)

    except ValueError as exc:
        return {
            "success": False,
            "error": str(exc)
        }


@mcp.tool()
def place_order(
    confirmation_id: str,
    explicit_confirmation: bool,
    ctx: Context
):
    """Place an order only after explicit user confirmation."""

    user_id = get_user_id(ctx)

    try:
        return order_service.place_order(
            user_id,
            confirmation_id,
            explicit_confirmation
        )

    except ValueError as exc:
        return {
            "success": False,
            "error": str(exc)
        }


@mcp.tool()
def track_order(
    order_id: str,
    ctx: Context
):
    """Track an order belonging to the authenticated user."""

    user_id = get_user_id(ctx)

    return order_service.track_order(
        user_id,
        order_id
    )


@mcp.tool()
def cancel_order(
    order_id: str,
    ctx: Context
):
    """Cancel an eligible order belonging to the authenticated user."""

    user_id = get_user_id(ctx)

    return order_service.cancel_order(
        user_id,
        order_id
    )


transport_security = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=[
        "twiggy-genie-build.onrender.com",
        "twiggy-genie-build.onrender.com:*",
        "localhost",
        "localhost:*",
        "127.0.0.1",
        "127.0.0.1:*",
    ],
)

mcp_app = mcp.streamable_http_app(
    streamable_http_path="/",
    transport_security=transport_security,
)
