"""Focused regressions for the final Twiggy Genie agent fixes (no network calls)."""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "app/agent/gemini_agent.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def _function(name):
    return next(node for node in TREE.body if isinstance(node, ast.FunctionDef) and node.name == name)


def test_explicit_dish_id_is_parsed_without_changing_normal_parser_shape():
    node = _function("extract_add_to_cart_details")
    namespace = {"re": re, "normalize_text": lambda value: " ".join(str(value).lower().split()),
                 "extract_quantity": lambda value: int(value) if str(value).isdigit() else {"one": 1, "two": 2}.get(str(value).lower())}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "gemini_agent.py", "exec"), namespace)
    parse = namespace["extract_add_to_cart_details"]
    assert parse("Add D0003 from Chaat Hub 1 to my cart") == {
        "dish_name": "D0003", "quantity": 1, "restaurant_name": "Chaat Hub 1"}
    assert parse("Add 2 dosa from Chaat Hub 1 to my cart") == {
        "dish_name": "dosa", "quantity": 2, "restaurant_name": "Chaat Hub 1"}


def test_explicit_dish_id_uses_exact_catalog_match_not_fuzzy_match():
    node = _function("resolve_dish_for_cart")
    namespace = {"re": re, "call_mcp_tool": lambda *a, **k: {"structuredContent": {
        "dishes": [{"id": "D0003", "name": "Rava Upma"}, {"id": "D0004", "name": "Rava Upma"}] }},
        "parse_tool_payload": lambda result: result["structuredContent"],
        "extract_menu_items": lambda payload: payload["dishes"], "normalize_text": lambda x: str(x).lower().strip()}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "gemini_agent.py", "exec"), namespace)
    assert namespace["resolve_dish_for_cart"]("R001", "D0003", None)["dish"]["id"] == "D0003"
    missing = namespace["resolve_dish_for_cart"]("R001", "D0009", None)
    assert missing["success"] is False and "D0009" in missing["error"]


def test_latest_order_tracking_is_user_scoped_and_calls_authenticated_mcp_tool():
    node = _function("handle_latest_order_tracking")
    source = ast.get_source_segment(SOURCE, node)
    assert 'order.get("user_id") == user_id' in source
    assert 'call_mcp_tool("track_order", {"order_id": order_id})' in source
    assert 'with order_service._lock' in source
    process = _function("process_gemini_user_request")
    body = ast.get_source_segment(SOURCE, process)
    assert body.index("handle_latest_order_tracking") < body.index("get_user_pending_order")



def test_latest_order_tracking_selects_latest_order_for_same_user_only():
    from threading import RLock
    node = _function("handle_latest_order_tracking")
    calls = []
    class FakeOrderService:
        _lock = RLock()
        orders = {
            "A-OLD": {"order_id": "A-OLD", "user_id": "user-a", "created_at": 10},
            "A-NEW": {"order_id": "A-NEW", "user_id": "user-a", "created_at": 20},
            "B-NEW": {"order_id": "B-NEW", "user_id": "user-b", "created_at": 99},
        }
    class FakeCommerce:
        @staticmethod
        def get_restaurant(_restaurant_id):
            return {"name": "Chaat Hub 1"}
    namespace = {
        "normalize_text": lambda value: " ".join(str(value).lower().split()),
        "re": re,
        "order_service": FakeOrderService(),
        "commerce_service": FakeCommerce(),
        "call_mcp_tool": lambda name, args: (calls.append((name, args)) or {
            "structuredContent": {"order_id": args["order_id"], "restaurant_id": "R001",
                                  "items": [{"name": "Dosa", "quantity": 1}],
                                  "total": 343, "status": "PLACED"}}),
        "parse_tool_payload": lambda result: result["structuredContent"],
        "is_structured_failure": lambda payload: False,
        "_log_output": lambda *args, **kwargs: None,
    }
    exec(compile(ast.Module(body=[node], type_ignores=[]), "gemini_agent.py", "exec"), namespace)
    result = namespace["handle_latest_order_tracking"]("Track my latest order", "user-a", {})
    assert calls == [("track_order", {"order_id": "A-NEW"})]
    assert result["success"] is True
    assert "A-NEW" in result["response"] and "Chaat Hub 1" in result["response"]

def test_jain_and_response_language_rules_are_fail_closed():
    assert "jain_friendly" in SOURCE
    assert "missing, null, false" in SOURCE
    assert "same language as the latest user message" in SOURCE
    assert "never switch to Hindi unless requested" in SOURCE


def test_restaurant_fallback_is_exact_and_city_scoped():
    node = _function("retrieve_restaurant_menu")
    source = ast.get_source_segment(SOURCE, node)
    assert 'normalize_text(item.get(\"name\")) == normalized_name' in source
    assert "commerce_service.normalize_city" in source
