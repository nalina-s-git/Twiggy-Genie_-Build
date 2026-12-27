
import sys
import uuid
import json
import logging
import hashlib
import hmac
import secrets
import re
from contextlib import asynccontextmanager

logger = logging.getLogger(__name__)
from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import FileResponse
from pathlib import Path
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from app.user_store import users, credentials
from app.mcp.server import mcp, mcp_app
from app.auth import get_current_user, JWT_SECRET, JWT_ALGORITHM
from app.models import UserProfile
from app.commerce import commerce
from app.cart import cart_service
from app.orders import order_service

# Use one shared conversation store module.
from app.agent import conversation_store

sys.modules["conversation_store"] = conversation_store

from app.agent.gemini_agent import run_gemini_agent
from app.agent.mcp_client import call_mcp_tool

from app.agent.conversation_store import (
    get_conversation,
    add_message,
    get_pending_confirmation,
    clear_pending_confirmation,
    mark_high_value_confirmed
)


TOKEN_EXPIRY_HOURS = 24

bearer_scheme = HTTPBearer()


def is_explicit_order_confirmation(message: str) -> bool:
    normalized = message.lower().strip().rstrip(".!?")

    accepted_phrases = {
        "yes",
        "yes, confirm",
        "yes confirm",
        "i confirm",
        "confirm",
        "confirm order",
        "yes, place order",
        "yes place order",
        "place my order",
        "go ahead and place my order"
    }

    return normalized in accepted_phrases



def is_high_value_final_confirmation(message: str) -> bool:
    normalized = message.lower().strip().rstrip(".!?")
    return normalized in {
        "confirm order",
        "yes confirm order",
        "yes, confirm order"
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.debug("diagnostic_event_redacted")
    logger.debug("diagnostic_event_redacted")
    logger.debug("diagnostic_event_redacted")
    logger.debug("diagnostic_event_redacted")
    logger.debug("diagnostic_event_redacted")

    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Commerce API",
    description="Food ordering API for Twiggy Genie",
    version="1.0.0",
    lifespan=lifespan
)


class RegisterRequest(BaseModel):
    user_id: str
    profile: UserProfile


class SignupRequest(BaseModel):
    name: str = Field(default="Twiggy User", min_length=1, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    # Kept optional for compatibility with older clients that sent a profile
    # during signup. New clients collect food preferences in a separate step.
    profile: UserProfile | None = None


class ProfileUpdateRequest(BaseModel):
    city: str | None = Field(default=None, min_length=1, max_length=80)
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None
    allergens: list[str] | None = None
    budget: float | None = Field(default=None, ge=0)
    address: str | None = Field(default=None, max_length=500)
    delivery_latitude: float | None = Field(default=None, ge=-90, le=90)
    delivery_longitude: float | None = Field(default=None, ge=-180, le=180)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class EvalTokenRequest(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: float = 500
    address: str | None = None

    delivery_latitude: float | None = Field(
        default=None,
        ge=-90,
        le=90
    )

    delivery_longitude: float | None = Field(
        default=None,
        ge=-180,
        le=180
    )


class EvalTokenResponse(BaseModel):
    user_id: str
    token: str
    profile: UserProfile
    token_type: str
    expires_in: int


class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1)


class UpdateCartQuantityRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(ge=1, le=100)


class RemoveCartItemRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=32)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=100)
    explicit_confirmation: bool = False


class HighValueConfirmationRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=100)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)


def create_access_token(user_id: str):
    expires_at = datetime.now(timezone.utc) + timedelta(
        hours=TOKEN_EXPIRY_HOURS
    )

    payload = {
        "sub": user_id,
        "exp": expires_at
    }

    return jwt.encode(
        payload,
        JWT_SECRET,
        algorithm=JWT_ALGORITHM
    )


def normalize_auth_email(email: str) -> str:
    normalized = email.strip().lower()

    if not re.fullmatch(
        r"[^@\s]+@[^@\s]+\.[^@\s]+",
        normalized
    ):
        raise HTTPException(
            status_code=422,
            detail="A valid email address is required."
        )

    return normalized


def password_digest(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        310000
    )


def authentication_response(user_id: str):
    account = next(
        (record for record in credentials.values()
         if isinstance(record, dict) and record.get("user_id") == user_id),
        {}
    )
    return {
        "user_id": user_id,
        "name": account.get("name", ""),
        "token": create_access_token(user_id),
        "token_type": "bearer",
        "expires_in": TOKEN_EXPIRY_HOURS * 3600,
        "profile": users[user_id]
    }


WEB_DIR = Path(__file__).resolve().parents[2] / "genie_web"

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(WEB_DIR / "index.html")

@app.get("/app.js", include_in_schema=False)
def frontend_js():
    return FileResponse(WEB_DIR / "app.js", media_type="application/javascript")

@app.get("/styles.css", include_in_schema=False)
def frontend_css():
    return FileResponse(WEB_DIR / "styles.css", media_type="text/css")


@app.post(
    "/api/eval/token",
    response_model=EvalTokenResponse
)
def create_eval_token(request: EvalTokenRequest):
    user_id = "eval_" + uuid.uuid4().hex[:12]

    profile = UserProfile(
        diet=request.diet,
        allergens=request.allergens,
        city=request.city,
        budget=request.budget,
        address=request.address,
        delivery_latitude=request.delivery_latitude,
        delivery_longitude=request.delivery_longitude
    )

    users[user_id] = profile

    logger.debug("diagnostic_event_redacted")
    logger.debug("diagnostic_event_redacted")
    logger.debug("diagnostic_event_redacted")

    token = create_access_token(user_id)

    return {
        "user_id": user_id,
        "token": token,
        "profile": profile,
        "token_type": "bearer",
        "expires_in": TOKEN_EXPIRY_HOURS * 3600
    }


@app.post("/api/users")
def register_user(request: RegisterRequest):
    if request.user_id in users:
        raise HTTPException(
            status_code=409,
            detail="User already exists"
        )

    users[request.user_id] = request.profile

    return {
        "user_id": request.user_id,
        "profile": request.profile
    }



@app.post("/api/auth/signup")
def signup_user(request: SignupRequest):
    email = normalize_auth_email(request.email)
    name = request.name.strip()

    if not name:
        raise HTTPException(
            status_code=422,
            detail="A name is required."
        )

    if email in credentials:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists."
        )

    user_id = "usr_" + uuid.uuid4().hex[:16]
    salt = secrets.token_bytes(16)
    digest = password_digest(request.password, salt)

    # Account creation is deliberately independent from food preferences
    # and the delivery address. Defaults keep the account usable until setup.
    users[user_id] = request.profile or UserProfile(city="Bengaluru")
    credentials[email] = {
        "user_id": user_id,
        "name": name,
        "salt": salt.hex(),
        "password_hash": digest.hex()
    }

    return authentication_response(user_id)


@app.patch("/api/profile")
def update_profile(
    request: ProfileUpdateRequest,
    user_id: str = Depends(get_current_user)
):
    profile = users.get(user_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="User profile not found.")

    updates = request.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No profile changes were supplied.")

    if "city" in updates:
        city = updates["city"]
        if city is None or not city.strip():
            raise HTTPException(status_code=422, detail="A delivery city is required.")
        updates["city"] = city.strip()

    if "address" in updates and updates["address"] is not None:
        address = updates["address"].strip()
        updates["address"] = address or None

    if "allergens" in updates and updates["allergens"] is not None:
        updates["allergens"] = [item.strip() for item in updates["allergens"] if item.strip()]

    updated_profile = profile.model_copy(update=updates)
    users[user_id] = updated_profile

    # A changed profile/address must not leave a confirmation containing
    # an old address or old dietary/budget assumptions usable.
    order_service.invalidate_pending_confirmations(user_id)

    return {"user_id": user_id, "profile": updated_profile}


@app.post("/api/auth/login")
def login_user(request: LoginRequest):
    email = normalize_auth_email(request.email)
    record = credentials.get(email)

    # Use a generic error to avoid revealing whether an account exists.
    if not isinstance(record, dict):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    try:
        salt = bytes.fromhex(record["salt"])
        expected = bytes.fromhex(record["password_hash"])
        actual = password_digest(request.password, salt)
    except (KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    if not hmac.compare_digest(actual, expected):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    user_id = record.get("user_id")

    if not user_id or user_id not in users:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    return authentication_response(user_id)


@app.get("/api/restaurants")
def search_restaurants(
    city: str = None,
    cuisine: str = None,
    min_rating: float = None
):
    return commerce.search_restaurants(
        city=city,
        cuisine=cuisine,
        min_rating=min_rating
    )


@app.get("/api/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    user_id: str = Depends(get_current_user)
):
    profile = users[user_id]

    try:
        return commerce.get_menu(restaurant_id, profile)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/cart/add")
def add_to_cart(
    request: AddToCartRequest,
    user_id: str = Depends(get_current_user)
):
    profile = users[user_id]

    dish = commerce.get_dish(request.dish_id)

    if dish is None:
        raise HTTPException(status_code=404, detail="Dish not found")

    safe_menu = commerce.get_menu(dish["restaurant_id"], profile)

    if not any(item["id"] == dish["id"] for item in safe_menu):
        raise HTTPException(
            status_code=403,
            detail="Dish violates dietary or allergen restrictions"
        )

    try:
        return cart_service.add_to_cart(
            user_id,
            request.dish_id,
            request.quantity
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/cart")
def view_cart(
    user_id: str = Depends(get_current_user)
):
    return cart_service.view_cart(user_id)


@app.patch("/api/cart/quantity")
def update_cart_quantity(
    request: UpdateCartQuantityRequest,
    user_id: str = Depends(get_current_user)
):
    try:
        return cart_service.set_quantity(
            user_id, request.dish_id, request.quantity
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/cart/remove")
def remove_cart_item(
    request: RemoveCartItemRequest,
    user_id: str = Depends(get_current_user)
):
    try:
        return cart_service.remove_from_cart(user_id, request.dish_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/orders/preview")
def preview_order(
    user_id: str = Depends(get_current_user)
):
    try:
        return order_service.preview_order(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/orders/confirm-high-value")
def confirm_high_value_order(
    request: HighValueConfirmationRequest,
    user_id: str = Depends(get_current_user)
):
    try:
        order_service.authorize_high_value_confirmation(
            user_id, request.confirmation_id
        )
        return {"success": True, "confirmation_id": request.confirmation_id}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/orders/place")
def place_order(
    request: PlaceOrderRequest,
    user_id: str = Depends(get_current_user)
):
    try:
        return order_service.place_order(
            user_id,
            request.confirmation_id,
            explicit_confirmation=request.explicit_confirmation
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/orders/{order_id}")
def track_order(
    order_id: str,
    user_id: str = Depends(get_current_user)
):
    try:
        return order_service.track_order(user_id, order_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/orders/{order_id}/cancel")
def cancel_order(
    order_id: str,
    user_id: str = Depends(get_current_user)
):
    try:
        return order_service.cancel_order(user_id, order_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/chat")
async def chat(
    request: ChatRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    user_id: str = Depends(get_current_user)
):
    token = credentials.credentials

    try:
        logger.debug("diagnostic_event_redacted")
        logger.debug("diagnostic_event_redacted")
        logger.debug("diagnostic_event_redacted")

        # Always check pending confirmation before calling Gemini.
        pending = get_pending_confirmation(user_id)

        # Safely discard a pending preview without placing an order.
        normalized_message = re.sub(r"[^a-z0-9 ]", "", request.message.lower()).strip()
        cancellation_phrases = {
            "cancel", "cancel order", "cancel it", "cancel my order",
            "cancel pending order", "cancel my pending order",
            "cancel confirmation", "discard order preview",
            "discard preview", "dont place the order",
            "do not place the order", "never mind", "no thanks"
        }
        if pending and normalized_message in cancellation_phrases:
            order_service.invalidate_pending_confirmations(user_id)
            clear_pending_confirmation(user_id)
            response = "Your pending order preview was cancelled. Your cart is unchanged."
            add_message(user_id, "user", request.message)
            add_message(user_id, "assistant", response)
            return {"response": response, "user_id": user_id}

        logger.debug("diagnostic_event_redacted")

        if pending:
            logger.debug("diagnostic_event_redacted")

        # Handle explicit order confirmation.
        if (
            pending
            and is_explicit_order_confirmation(request.message)
        ):
            logger.debug("diagnostic_event_redacted")

            if (
                pending.get("is_high_value", False)
                and not pending.get("high_value_confirmed", False)
            ):
                mark_high_value_confirmed(user_id)

                response = (
                    "Your order exceeds Rs. 2,000. "
                    "Please review the total once more. "
                    "Reply 'confirm order' to place it."
                )

                add_message(user_id, "user", request.message)
                add_message(user_id, "assistant", response)

                return {
                    "response": response,
                    "user_id": user_id
                }

            confirmation_id = pending.get("confirmation_id")

            if not confirmation_id:
                raise HTTPException(
                    status_code=400,
                    detail="Pending confirmation ID is missing."
                )

            if pending.get("is_high_value", False):
                if not is_high_value_final_confirmation(request.message):
                    response = (
                        "This high-value order requires a separate final confirmation. "
                        "Reply exactly 'confirm order' to proceed."
                    )
                    add_message(user_id, "user", request.message)
                    add_message(user_id, "assistant", response)
                    return {
                        "response": response,
                        "user_id": user_id
                    }

                try:
                    order_service.authorize_high_value_confirmation(
                        user_id,
                        confirmation_id
                    )
                except ValueError as exc:
                    response = (
                        "I couldn't verify the high-value confirmation. "
                        f"{exc} Please preview your order again."
                    )
                    add_message(user_id, "user", request.message)
                    add_message(user_id, "assistant", response)
                    return {
                        "response": response,
                        "user_id": user_id
                    }

            # Place the order through the authenticated MCP server.
            result = await call_mcp_tool(
                token=token,
                tool_name="place_order",
                arguments={
                    "confirmation_id": confirmation_id,
                    "explicit_confirmation": True
                }
            )

            logger.debug("diagnostic_event_redacted")

            order_data = None

            for item in result.get("content", []):
                try:
                    if isinstance(item, dict):
                        parsed = item
                    else:
                        parsed = json.loads(item)

                    if isinstance(parsed, dict):
                        order_data = parsed
                        break

                except (json.JSONDecodeError, TypeError):
                    continue

            order_succeeded = (
                not result.get("is_error", True)
                and isinstance(order_data, dict)
                and bool(order_data.get("order_id"))
                and order_data.get("status") == "PLACED"
            )

            if order_succeeded:
                logger.info("order_placement_succeeded")
                response = (
                    "Your order has been successfully placed!\n"
                    + json.dumps(order_data, indent=2)
                )

                logger.debug("diagnostic_event_redacted")

                clear_pending_confirmation(user_id)

            else:
                logger.warning("order_placement_failed")
                error_message = ""

                if isinstance(order_data, dict):
                    error_message = (
                        order_data.get("error")
                        or order_data.get("message")
                        or ""
                    )

                if not error_message:
                    error_message = (
                        "Your confirmation may have expired, "
                        "your cart may have changed, or the order "
                        "could not be verified."
                    )

                response = (
                    "I couldn't place your order. "
                    + error_message
                    + " Please preview your order again."
                )

                logger.debug("diagnostic_event_redacted")

                # Keep pending confirmation on failure so the user
                # can retry or investigate the problem.
            
            add_message(user_id, "user", request.message)
            add_message(user_id, "assistant", response)

            return {
                "response": response,
                "user_id": user_id
            }

        # Normal Gemini conversation.
        history = get_conversation(user_id)[-10:]

        conversation_context = "\n".join(
            f"{item['role']}: {item['content']}"
            for item in history
        )

        if conversation_context:
            agent_message = (
                f"Previous conversation:\n{conversation_context}\n\n"
                f"Current user message:\n{request.message}"
            )
        else:
            agent_message = request.message

        agent_result = await run_gemini_agent(
            agent_message,
            token,
            user_id
        )

        if not isinstance(agent_result, dict):
            agent_result = {
                "success": False,
                "error_code": "INVALID_AGENT_RESPONSE",
                "response": "Twiggy Genie returned an invalid chat response."
            }

        response_text = agent_result.get("response", "")
        if not isinstance(response_text, str):
            response_text = str(response_text or "")

        if not agent_result.get("success", False):
            error_code = str(agent_result.get("error_code") or "AGENT_REQUEST_FAILED")
            if error_code in {"GEMINI_QUOTA_EXHAUSTED", "GEMINI_RATE_LIMITED"}:
                http_status = 429
            elif error_code == "GEMINI_PROVIDER_UNAVAILABLE":
                http_status = 503
            else:
                http_status = 502

            logger.warning("chat_request_failed code=%s", error_code)
            raise HTTPException(
                status_code=http_status,
                detail=response_text or "Twiggy Genie could not complete this request.",
                headers={"X-Twiggy-Error-Code": error_code}
            )

        add_message(user_id, "user", request.message)
        add_message(user_id, "assistant", response_text)

        return {
            "success": True,
            "response": response_text,
            "user_id": user_id
        }

    except HTTPException:
        raise

    except Exception as exc:
        logger.debug("diagnostic_event_redacted")

        raise HTTPException(
            status_code=500,
            detail=f"Chat processing failed: {str(exc)}"
        )


app.mount("/mcp", mcp_app)
