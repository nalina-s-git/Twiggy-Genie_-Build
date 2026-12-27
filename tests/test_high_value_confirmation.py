import time

import pytest

from app.orders import OrderService


def _service_with_confirmation(*, user_id="user-a", is_high_value=True,
                               created_at=None, high_value_confirmed=False):
    service = OrderService()
    confirmation_id = "test-confirmation"
    service.pending_confirmations[confirmation_id] = {
        "user_id": user_id,
        "created_at": time.time() if created_at is None else created_at,
        "used": False,
        "is_high_value": is_high_value,
        "high_value_confirmed": high_value_confirmed,
    }
    return service, confirmation_id


def _assert_rejected(call):
    try:
        result = call()
    except (ValueError, PermissionError, RuntimeError) as exc:
        assert str(exc).strip(), "Rejection should explain why the operation was blocked."
        return

    assert isinstance(result, dict), f"Expected rejection, got: {result!r}"
    rejected = (
        result.get("success") is False
        or bool(result.get("error"))
        or bool(result.get("detail"))
    )
    assert rejected, f"Expected operation to be rejected, got: {result!r}"


def test_valid_owner_can_authorize_high_value_confirmation():
    service, confirmation_id = _service_with_confirmation()

    service.authorize_high_value_confirmation("user-a", confirmation_id)

    assert service.pending_confirmations[confirmation_id]["high_value_confirmed"] is True


def test_another_user_cannot_authorize_high_value_confirmation():
    service, confirmation_id = _service_with_confirmation()

    _assert_rejected(
        lambda: service.authorize_high_value_confirmation("user-b", confirmation_id)
    )
    assert service.pending_confirmations[confirmation_id]["high_value_confirmed"] is False


def test_expired_confirmation_cannot_be_authorized():
    service, confirmation_id = _service_with_confirmation(
        created_at=time.time() - 3600
    )

    _assert_rejected(
        lambda: service.authorize_high_value_confirmation("user-a", confirmation_id)
    )
    # Expired confirmations may be removed during rejection; if retained,
    # they must remain unauthorized.
    pending = service.pending_confirmations.get(confirmation_id)
    assert pending is None or pending["high_value_confirmed"] is False


def test_non_high_value_confirmation_cannot_use_high_value_authorization():
    service, confirmation_id = _service_with_confirmation(is_high_value=False)

    _assert_rejected(
        lambda: service.authorize_high_value_confirmation("user-a", confirmation_id)
    )
    assert service.pending_confirmations[confirmation_id]["high_value_confirmed"] is False


def test_high_value_order_cannot_be_placed_without_separate_confirmation():
    service, confirmation_id = _service_with_confirmation()

    _assert_rejected(
        lambda: service.place_order(
            "user-a", confirmation_id, explicit_confirmation=True
        )
    )