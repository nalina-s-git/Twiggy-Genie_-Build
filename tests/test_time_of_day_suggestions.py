from datetime import datetime, timezone, timedelta
from types import SimpleNamespace

from app.agent.gemini_agent import (
    build_time_of_day_suggestions,
    get_time_of_day_period,
    is_time_of_day_suggestion_request,
)


class FakeCommerce:
    def __init__(self):
        self.restaurants = [
            {"id": "R001", "name": "Chaat Hub", "rating": 4.7, "is_open": True}
        ]
        self.dishes = [
            {"name": "Masala Dosa", "price": 120, "rating": 4.8},
            {"name": "Paneer Rice Bowl", "price": 180, "rating": 4.6},
            {"name": "Premium Thali", "price": 650, "rating": 4.9},
        ]

    def search_restaurants(self, city=None, open_only=True):
        assert city == "Bengaluru"
        assert open_only is True
        return self.restaurants

    def get_menu(self, restaurant_id, profile=None):
        assert restaurant_id == "R001"
        return self.dishes


def test_india_local_meal_period_boundaries():
    tz = timezone(timedelta(hours=5, minutes=30))
    assert get_time_of_day_period(datetime(2026, 12, 27, 8, 0, tzinfo=tz))[0] == "breakfast"
    assert get_time_of_day_period(datetime(2026, 12, 27, 12, 0, tzinfo=tz))[0] == "lunch"
    assert get_time_of_day_period(datetime(2026, 12, 27, 17, 0, tzinfo=tz))[0] == "snacks"
    assert get_time_of_day_period(datetime(2026, 12, 27, 20, 0, tzinfo=tz))[0] == "dinner"
    assert get_time_of_day_period(datetime(2026, 12, 27, 2, 0, tzinfo=tz))[0] == "dinner"


def test_suggestion_intent_detection_is_targeted():
    assert is_time_of_day_suggestion_request("What should I eat now?")
    assert is_time_of_day_suggestion_request("Suggest food for me")
    assert not is_time_of_day_suggestion_request("Show me the menu for R001")
    assert not is_time_of_day_suggestion_request("Add dosa to my cart")


def test_suggestions_use_open_city_menu_and_budget():
    profile = SimpleNamespace(city="Bengaluru", budget=200, diet="veg", allergens=[])
    now = datetime(2026, 12, 27, 8, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    result = build_time_of_day_suggestions(profile, now=now, service=FakeCommerce())
    assert result["success"] is True
    assert "breakfast ideas for Bengaluru" in result["response"]
    assert "Masala Dosa" in result["response"]
    assert "Paneer Rice Bowl" in result["response"]
    assert "Premium Thali" not in result["response"]
