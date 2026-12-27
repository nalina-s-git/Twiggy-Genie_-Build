import pytest

from app.orders import OrderService


def make_order_service(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("app.orders.time.time", lambda: now[0])
    monkeypatch.setenv("TWIGGY_ORDER_PLACED_SECONDS", "5")
    monkeypatch.setenv("TWIGGY_ORDER_ACCEPTED_SECONDS", "5")
    monkeypatch.setenv("TWIGGY_ORDER_PREPARING_SECONDS", "10")
    monkeypatch.setenv("TWIGGY_ORDER_OUT_FOR_DELIVERY_SECONDS", "15")

    service = OrderService()
    service.orders["ORD-LIFECYCLE"] = {
        "order_id": "ORD-LIFECYCLE",
        "user_id": "user-1",
        "status": "PLACED",
        "created_at": now[0],
    }
    return service, now


def test_order_status_progresses_through_full_lifecycle(monkeypatch):
    service, now = make_order_service(monkeypatch)
    expected = [
        (0, "PLACED"),
        (5, "ACCEPTED"),
        (10, "PREPARING"),
        (20, "OUT_FOR_DELIVERY"),
        (35, "DELIVERED"),
    ]
    for elapsed, status in expected:
        now[0] = 1000.0 + elapsed
        result = service.track_order("user-1", "ORD-LIFECYCLE")
        assert result["status"] == status

    assert [entry["status"] for entry in result["status_history"]] == [
        "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"
    ]


def test_cancel_refreshes_lifecycle_before_allowing_cancellation(monkeypatch):
    service, now = make_order_service(monkeypatch)
    now[0] = 1015.0  # PREPARING has started; cancellation must be rejected.
    with pytest.raises(ValueError):
        service.cancel_order("user-1", "ORD-LIFECYCLE")
    assert service.orders["ORD-LIFECYCLE"]["status"] == "PREPARING"


def test_tracking_hides_another_users_order(monkeypatch):
    service, _ = make_order_service(monkeypatch)
    with pytest.raises(ValueError, match="Order not found"):
        service.track_order("user-2", "ORD-LIFECYCLE")
