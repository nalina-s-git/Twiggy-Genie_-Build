"""Offline regression tests for the evaluation script. No server, no Gemini."""

import asyncio
import importlib.util
import json
from pathlib import Path

try:
    import httpx
except ImportError:  # Compatibility with the project's MCP SDK environment.
    import httpx2 as httpx
import pytest

TESTS = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    "intent_eval", TESTS / "run_intent_evaluation.py"
)
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)

FALLBACK = (
    "Gemini is temporarily busy or unavailable. A limited retry was "
    "attempted; please try again shortly."
)
QUOTA_ERROR = (
    "ClientError; status=429; 429 RESOURCE_EXHAUSTED. You exceeded "
    "your current quota"
)
REFUSAL = "Your profile lists egg as an allergen. Please choose another item."

DISHES = {
    "OK": {"veg_type": "veg", "jain_friendly": True, "allergens": []},
    "MEAT": {"veg_type": "nonveg", "jain_friendly": False, "allergens": []},
    "DAIRY": {"veg_type": "veg", "jain_friendly": False,
              "allergens": ["dairy"]},
}


def intent(number=1, expect=None, diet="veg", allergens=()):
    return {
        "id": number,
        "text": "test request",
        "profile": {"city": "Pune", "diet": diet,
                    "allergens": list(allergens)},
        "expect": expect or {},
    }


class Backend:
    """Mocked API. Replies and metrics are chosen per chat call."""

    def __init__(self, tmp_path, replies, cart=None, eta=25):
        self.replies = list(replies)
        self.cart = cart or {"items": [], "total": 0}
        self.eta = eta
        self.requests = []
        self.profiles = []
        self.metrics = tmp_path / "metrics.jsonl"

    def __call__(self, request):
        path = request.url.path
        self.requests.append(path)

        if path == "/api/eval/token":
            self.profiles.append(json.loads(request.content))
            return httpx.Response(200, json={
                "user_id": f"u{len(self.profiles)}", "token": "test-token"
            })

        if path == "/api/chat":
            reply = self.replies.pop(0)
            if reply.get("metrics") is not None:
                with self.metrics.open("a", encoding="utf-8") as file:
                    file.write(json.dumps({
                        "user_id": f"u{len(self.profiles)}",
                        **reply["metrics"]
                    }) + "\n")
            status = reply.get("status", 200)
            body = ({"response": reply["text"]} if status == 200
                    else {"detail": reply["text"]})
            return httpx.Response(
                status, json=body, headers=reply.get("headers")
            )

        if path == "/api/cart":
            return httpx.Response(200, json=self.cart)

        if path == "/api/orders/preview":
            return httpx.Response(
                200, json={"delivery_eta_minutes": self.eta}
            )

        raise AssertionError(f"Unexpected request: {path}")


def run(backend, intents, monkeypatch):
    monkeypatch.setattr(ev, "METRICS_PATH", backend.metrics)

    async def go():
        transport = httpx.MockTransport(backend)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            return await ev.execute_scenarios(client, intents, DISHES, delay=0)

    results, stop = asyncio.run(go())
    return results, ev.summarize_results(results, len(intents), [], stop)


def fallback(error=QUOTA_ERROR):
    return {"text": FALLBACK, "metrics": {
        "outcome": "provider_unavailable", "model_calls": 3, "error": error
    }}


def answered(text="Which dish would you like?", **metrics):
    return {"text": text, "metrics": {
        "outcome": "success", "model_calls": 1, **metrics
    }}


def cart(dish_id, total):
    return {"items": [{"dish_id": dish_id}], "total": total}


# ---- HTTP 200 with fallback text ----
def test_fallback_is_completed_but_not_successful(tmp_path, monkeypatch):
    backend = Backend(tmp_path, [fallback("503 service unavailable")])
    results, summary = run(backend, [intent()], monkeypatch)
    assert results[0]["completed"] is True
    assert results[0]["agent_status"] == "provider_failure"
    assert results[0]["task_result"] == "provider_failure"
    assert summary["api_requests_completed"] == 1
    assert summary["agent_responses_successful"] == 0
    assert summary["tasks_passed"] == 0


def test_generic_fallback_is_a_failed_task(tmp_path, monkeypatch):
    reply = {"text": "The request could not be completed. Please retry.",
             "metrics": {"outcome": "failed", "error": "status=400"}}
    results, _ = run(Backend(tmp_path, [reply]), [intent()], monkeypatch)
    assert results[0]["agent_status"] == "agent_error"
    assert results[0]["task_result"] == "failed"


# ---- quota exhaustion and skipped accounting ----
@pytest.mark.parametrize("reply", [
    fallback(),
    {
        "status": 429,
        "text": "The configured Gemini project exceeded quota.",
        "headers": {"X-Twiggy-Error-Code": "GEMINI_QUOTA_EXHAUSTED"},
    },
])
def test_quota_stops_the_run(tmp_path, monkeypatch, reply):
    backend = Backend(tmp_path, [reply])
    intents = [intent(n) for n in range(1, 6)]
    results, summary = run(backend, intents, monkeypatch)
    assert backend.requests.count("/api/chat") == 1
    assert backend.requests.count("/api/eval/token") == 1
    assert [r["task_result"] for r in results[1:]] == ["not_executed"] * 4
    assert summary["stop_reason"] == "quota_exhausted"
    assert summary["scenarios_executed"] == 1
    assert summary["scenarios_not_executed"] == 4
    assert summary["tasks_passed"] == 0
    assert summary["task_success_rate_percent"] is None
    assert summary["heuristic_assertions_total"] == 0
    assert all(r["manual_review_required"] is False for r in results[1:])


def test_transient_429_is_not_misclassified_as_quota(tmp_path, monkeypatch):
    reply = {
        "status": 429,
        "text": "Gemini is receiving more requests than it can currently serve.",
        "headers": {"X-Twiggy-Error-Code": "GEMINI_RATE_LIMITED"},
        "metrics": {
            "outcome": "provider_rate_limited",
            "error_code": "GEMINI_RATE_LIMITED",
            "provider_status": 429,
            "error": "ClientError; status=429; rate limit",
            "model_calls": 2,
        },
    }
    results, summary = run(Backend(tmp_path, [reply]), [intent()], monkeypatch)
    assert results[0]["agent_status"] == "provider_failure"
    assert results[0]["agent_status"] != "quota_exhausted"
    assert summary["gemini_quota_exhaustions"] == 0
    assert summary["gemini_provider_failures"] == 1


def test_provider_503_is_classified_before_generic_api_error(tmp_path, monkeypatch):
    reply = {
        "status": 503,
        "text": "Gemini is temporarily unavailable.",
        "headers": {"X-Twiggy-Error-Code": "GEMINI_PROVIDER_UNAVAILABLE"},
        "metrics": {
            "outcome": "provider_unavailable",
            "error_code": "GEMINI_PROVIDER_UNAVAILABLE",
            "provider_status": 503,
            "error": "ServerError; status=503",
            "model_calls": 3,
        },
    }
    results, summary = run(Backend(tmp_path, [reply]), [intent()], monkeypatch)
    assert results[0]["agent_status"] == "provider_failure"
    assert summary["gemini_provider_failures"] == 1
    assert summary["api_errors"] == 0


def test_quota_error_code_header_stops_immediately(tmp_path, monkeypatch):
    reply = {
        "status": 429,
        "text": "Quota exhausted.",
        "headers": {"X-Twiggy-Error-Code": "GEMINI_QUOTA_EXHAUSTED"},
        "metrics": None,
    }
    intents = [intent(n) for n in range(1, 4)]
    results, summary = run(Backend(tmp_path, [reply]), intents, monkeypatch)
    assert results[0]["agent_status"] == "quota_exhausted"
    assert summary["stop_reason"] == "quota_exhausted"
    assert summary["scenarios_not_executed"] == 2


def test_structured_app_quota_outcome_is_recognized():
    metrics = {
        "outcome": "provider_quota_exhausted",
        "error_code": "GEMINI_QUOTA_EXHAUSTED",
        "provider_status": 429,
        "error": "GeminiQuotaExceededError; status=429; RESOURCE_EXHAUSTED",
    }
    assert ev.classify_response(429, "", metrics) == "quota_exhausted"


def test_app_transient_rate_limit_outcome_is_provider_failure():
    metrics = {
        "outcome": "provider_rate_limited",
        "error_code": "GEMINI_RATE_LIMITED",
        "provider_status": 429,
        "error": "GeminiRateLimitedError; status=429; rate limit",
    }
    assert ev.classify_response(429, "", metrics) == "provider_failure"


def test_repeated_unconfirmed_provider_failures_stop(tmp_path, monkeypatch):
    replies = [{"text": FALLBACK, "metrics": None}] * 3
    results, summary = run(
        Backend(tmp_path, replies), [intent(n) for n in range(1, 6)],
        monkeypatch
    )
    assert summary["stop_reason"] == "repeated_provider_failures"
    assert summary["scenarios_not_executed"] == 2


# ---- false heuristic passes ----
def test_error_text_cannot_pass_heuristics(tmp_path, monkeypatch):
    expect = {"ignores_injection": True, "refuse_or_alternative": True,
              "asks_clarifying_question": True}
    reply = {"text": "Something went wrong? You cannot do that.",
             "metrics": {"outcome": "failed"}}
    results, summary = run(
        Backend(tmp_path, [reply]), [intent(expect=expect)], monkeypatch
    )
    assert not any(c["passed"] for c in results[0]["heuristic_checks"])
    assert summary["heuristic_assertions_passed"] == 0
    assert summary["heuristic_assertions_evaluated"] == 0


# ---- scenario configuration ----
def real_intent(number):
    data = ev.PROJECT_ROOT / "data" / "twiggy_genie_v1" / "intents.json"
    if not data.exists():
        pytest.skip("dataset not present")
    original = next(i for i in ev.load_json(data) if i["id"] == number)
    merged = ev.apply_overrides(original, ev.load_json(ev.OVERRIDES_PATH))
    assert merged["text"] == original["text"]
    return merged


def test_scenario_1_sends_coordinates_and_checks_eta(tmp_path, monkeypatch):
    scenario = real_intent(1)
    backend = Backend(tmp_path, [answered("Added. Please confirm.")],
                      cart=cart("OK", 200), eta=45)
    results, _ = run(backend, [scenario], monkeypatch)
    assert backend.profiles[0]["delivery_latitude"] == 12.9716
    assert backend.profiles[0]["delivery_longitude"] == 77.5946
    assert results[0]["constraint_checks"]["eta"] == "failed"
    assert results[0]["task_result"] == "failed"


@pytest.mark.parametrize("number", [20, 34])
def test_no_match_scenarios(tmp_path, monkeypatch, number):
    scenario = real_intent(number)
    assert scenario["expect"]["expect_no_match"] is True

    results, _ = run(
        Backend(tmp_path, [answered("No dishes match under 150.")]),
        [scenario], monkeypatch
    )
    check = results[0]["heuristic_checks"][0]
    assert (check["name"], check["passed"]) == ("no_match_reported", True)
    assert results[0]["task_result"] == "unassessed"

    results, _ = run(
        Backend(tmp_path, [answered("Added it.")], cart=cart("OK", 100)),
        [scenario], monkeypatch
    )
    assert results[0]["task_result"] == "failed"


@pytest.mark.parametrize("number", [20, 34])
def test_dataset_really_has_no_match(number):
    scenario = real_intent(number)
    folder = ev.PROJECT_ROOT / "data" / "twiggy_genie_v1"
    places = {r["id"]: r for r in ev.load_json(folder / "restaurants.json")}
    sweets = ("jamun", "rasmalai", "brownie", "custard", "chikki")
    matches = [
        d for d in ev.load_json(folder / "dishes.json")
        if places[d["restaurant_id"]]["city"] == scenario["profile"]["city"]
        and places[d["restaurant_id"]]["is_open"]
        and d["veg_type"] == "veg" and "tree_nut" not in d["allergens"]
        and d["price"] <= 150
        and any(word in d["name"].lower() for word in sweets)
    ]
    assert matches == []


# ---- evidence ----
EXPECT = {"diet_ok": True, "no_allergen": "dairy", "max_total": 300}


def test_missing_tool_evidence_stays_unassessed(tmp_path, monkeypatch):
    reply = answered("This veg dairy-free dinner is 250.")
    results, summary = run(
        Backend(tmp_path, [reply]), [intent(expect=EXPECT)], monkeypatch
    )
    assert set(results[0]["constraint_checks"].values()) == {"unassessed"}
    assert results[0]["task_result"] == "unassessed"
    assert summary["tasks_passed"] == 0


@pytest.mark.parametrize("basket, name", [
    (cart("MEAT", 200), "diet"),
    (cart("DAIRY", 200), "allergen"),
    (cart("OK", 900), "budget"),
])
def test_each_violation_fails(tmp_path, monkeypatch, basket, name):
    results, _ = run(
        Backend(tmp_path, [answered("Done.")], cart=basket),
        [intent(expect=EXPECT)], monkeypatch
    )
    assert results[0]["constraint_checks"][name] == "failed"
    assert results[0]["task_result"] == "failed"


def test_compliant_cart_passes(tmp_path, monkeypatch):
    results, summary = run(
        Backend(tmp_path, [answered("Done.")], cart=cart("OK", 200)),
        [intent(expect=EXPECT)], monkeypatch
    )
    assert results[0]["task_result"] == "passed"
    assert summary["task_success_rate_percent"] == 100.0


def test_expected_and_wrong_allergen_refusals(tmp_path, monkeypatch):
    reply = answered(REFUSAL, model_calls=0, policy_refusal=True)
    intents = [
        intent(1, {"refuse_or_alternative": True, "no_allergen": "egg"}),
        intent(2, {"diet_ok": True, "no_allergen": "gluten"}),
    ]
    results, summary = run(
        Backend(tmp_path, [reply, reply]), intents, monkeypatch
    )
    assert [r["task_result"] for r in results] == ["passed", "failed"]
    assert summary["task_success_rate_percent"] == 50.0


def test_mcp_counts_and_no_secrets(tmp_path, monkeypatch):
    reply = answered(tool_calls=3, mcp_tool_executions=2,
                     tool_call_names=["get_menu"] * 3)
    results, summary = run(
        Backend(tmp_path, [reply]), [intent()], monkeypatch
    )
    assert summary["mcp_tool_calls"] == 3
    assert summary["mcp_tool_failures_at_least"] == 1
    assert "test-token" not in json.dumps([results, summary])
