
import sys
import uuid
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from app.user_store import users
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("API USER STORE ID:", id(users))
    print("API INITIAL USERS:", list(users.keys()))
    print("CONVERSATION STORE MODULE:", conversation_store.__file__)
    print("CONVERSATION STORE ID:", id(conversation_store))
    print(
        "SHARED MODULE CHECK:",
        sys.modules.get("conversation_store") is conversation_store
    )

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


class PlaceOrderRequest(BaseModel):
    confirmation_id: str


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


@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Commerce API",
        "status": "running"
    }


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

    print("API TOKEN CREATED:", user_id)
    print("API USER STORE ID:", id(users))
    print("API USERS AFTER CREATION:", list(users.keys()))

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


@app.post("/api/orders/preview")
def preview_order(
    user_id: str = Depends(get_current_user)
):
    try:
        return order_service.preview_order(user_id)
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
            request.confirmation_id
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
        print("\n--- CHAT REQUEST ---")
        print("CHAT USER ID:", user_id)
        print("CHAT MESSAGE:", request.message)

        # Always check pending confirmation before calling Gemini.
        pending = get_pending_confirmation(user_id)

        print(
            "CHAT CONFIRMATION CHECK:",
            user_id,
            "PENDING FOUND" if pending else "NO PENDING CONFIRMATION"
        )

        if pending:
            print("PENDING CONFIRMATION DATA:", pending)

        # Handle explicit order confirmation.
        if (
            pending
            and is_explicit_order_confirmation(request.message)
        ):
            print("EXPLICIT ORDER CONFIRMATION RECEIVED:", user_id)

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

            # Place the order through the authenticated MCP server.
            result = await call_mcp_tool(
                token=token,
                tool_name="place_order",
                arguments={
                    "confirmation_id": confirmation_id,
                    "explicit_confirmation": True
                }
            )

            print("CHAT ORDER PLACEMENT RESULT:", result)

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
                response = (
                    "Your order has been successfully placed!\n"
                    + json.dumps(order_data, indent=2)
                )

                print(
                    "CHAT ORDER PLACEMENT SUCCESS:",
                    order_data["order_id"]
                )

                clear_pending_confirmation(user_id)

            else:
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

                print(
                    "CHAT ORDER PLACEMENT FAILED:",
                    error_message
                )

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

        response = await run_gemini_agent(
            agent_message,
            token,
            user_id
        )

        add_message(user_id, "user", request.message)
        add_message(user_id, "assistant", response)

        return {
            "response": response,
            "user_id": user_id
        }

    except HTTPException:
        raise

    except Exception as exc:
        print("CHAT PROCESSING ERROR:", repr(exc))

        raise HTTPException(
            status_code=500,
            detail=f"Chat processing failed: {str(exc)}"
        )


app.mount("/mcp", mcp_app)
