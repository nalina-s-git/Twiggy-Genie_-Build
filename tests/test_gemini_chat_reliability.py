"""Offline regression tests for the Twiggy Gemini reliability patch.

These tests load only the relevant function definitions from gemini_agent.py;
they do not initialize the Gemini SDK, require an API key, or call the network.
Run from the project root with: python -m unittest tests.test_gemini_chat_reliability
"""
from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
AGENT_PATH = PROJECT_ROOT / "app" / "agent" / "gemini_agent.py"
SOURCE = AGENT_PATH.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def load_nodes(names, namespace):
    wanted = []
    for node in TREE.body:
        name = getattr(node, "name", None)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and name in names:
            wanted.append(node)
        elif isinstance(node, ast.Assign):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
            if any(target in names for target in targets):
                wanted.append(node)
    exec(compile(ast.Module(body=wanted, type_ignores=[]), str(AGENT_PATH), "exec"), namespace)


class ApiError(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


class FakeModels:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def generate_content(self, **kwargs):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class GeminiRetryTests(unittest.TestCase):
    def setUp(self):
        self.sleep = Mock()
        self.clock = SimpleNamespace(perf_counter=Mock(side_effect=[0.0, 0.01, 0.02, 0.03, 0.04, 0.05]), sleep=self.sleep)
        self.namespace = {
            "time": self.clock,
            "logger": Mock(),
            "re": re,
            "GEMINI_MODEL": "test-model",
            "normalize_gemini_contents": lambda x: x,
        }
        load_nodes(
            {
                "GeminiQuotaExceededError",
                "GeminiRateLimitedError",
                "_provider_error_status",
                "_provider_error_text",
                "_is_explicit_quota_exhaustion",
                "_log_output",
                "generate_response",
            },
            self.namespace,
        )

    def call(self, outcomes, metrics=None):
        models = FakeModels(outcomes)
        self.namespace["client"] = SimpleNamespace(models=models)
        result = self.namespace["generate_response"](
            contents=[{"role": "user", "parts": [{"text": "hello"}]}],
            metrics=metrics,
        )
        return result, models

    def test_explicit_quota_is_not_retried(self):
        models = FakeModels([ApiError(429, "You exceeded your current quota. Please check your plan and billing details.")])
        self.namespace["client"] = SimpleNamespace(models=models)
        metrics = {}
        with self.assertRaises(self.namespace["GeminiQuotaExceededError"]):
            self.namespace["generate_response"]([{"role": "user", "parts": [{"text": "hi"}]}], metrics=metrics)
        self.assertEqual(models.calls, 1)
        self.sleep.assert_not_called()
        self.assertEqual(metrics["outcome"], "provider_quota_exhausted")
        self.assertEqual(metrics["error_code"], "GEMINI_QUOTA_EXHAUSTED")

    def test_capacity_429_gets_one_backoff_retry(self):
        ok = SimpleNamespace(usage_metadata=None)
        result, models = self.call([ApiError(429, "RESOURCE_EXHAUSTED due to temporary shared capacity"), ok])
        self.assertIs(result, ok)
        self.assertEqual(models.calls, 2)
        self.sleep.assert_called_once_with(1.0)

    def test_server_error_keeps_bounded_exponential_backoff(self):
        ok = SimpleNamespace(usage_metadata=None)
        result, models = self.call([ApiError(503, "503 Service Unavailable"), ApiError(503, "503 Service Unavailable"), ok])
        self.assertIs(result, ok)
        self.assertEqual(models.calls, 3)
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [1.0, 2.0])


class AllergenLanguageTests(unittest.TestCase):
    def setUp(self):
        self.namespace = {"re": re}
        load_nodes(
            {
                "ALLERGEN_ALIASES",
                "normalize_allergen_name",
                "get_profile_allergens",
                "detect_direct_allergen_conflict",
            },
            self.namespace,
        )
        self.namespace["get_authenticated_profile_context"] = lambda p: p

    def test_gluten_free_is_not_mistaken_for_gluten_request(self):
        profile = {"allergens": ["gluten"]}
        detect = self.namespace["detect_direct_allergen_conflict"]
        self.assertIsNone(detect("I want Jain food, gluten free", profile))
        self.assertIsNone(detect("I want Jain food, gluten-free", profile))
        self.assertEqual(detect("I want gluten noodles", profile), "wheat")

    def test_dairy_free_is_not_mistaken_for_dairy_request(self):
        profile = {"allergens": ["dairy"]}
        detect = self.namespace["detect_direct_allergen_conflict"]
        self.assertIsNone(detect("dairy free food", profile))
        self.assertIsNone(detect("dairy-free food", profile))
        self.assertEqual(detect("cheese pizza", profile), "milk")

    def test_dataset_tree_nut_alias_detects_cashew(self):
        profile = {"allergens": ["tree_nut"]}
        detect = self.namespace["detect_direct_allergen_conflict"]
        self.assertEqual(detect("cashew curry", profile), "tree nuts")


if __name__ == "__main__":
    unittest.main()
