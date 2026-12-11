"""Synthetic tests for the opt-in free API demonstration: no real HTTP calls."""

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from examples import free_ai_api as demo


class Reply:
    def __init__(self, value):
        self.payload = json.dumps(value).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, size=-1):
        return self.payload if size < 0 else self.payload[:size]


def answer(text="Synthetic answer"):
    return Reply({"choices": [{"message": {"content": text}}]})


class FreeAiApiExampleTests(unittest.TestCase):
    def setUp(self):
        self.env = {"GROQ_API_KEY": "synthetic-groq-key",
                    "OPENROUTER_API_KEY": "synthetic-openrouter-key"}

    def test_preview_does_not_send_or_disclose_prompt_and_keys(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("network used")):
            report = demo.preview("PRIVATE SYNTHETIC PROMPT", environ=self.env)
        dumped = json.dumps(report)
        self.assertEqual(report["status"], "preview")
        self.assertEqual(report["prompt_bytes"], len("PRIVATE SYNTHETIC PROMPT".encode()))
        self.assertEqual(report["available_providers"], ["groq", "openrouter"])
        for secret in (*self.env.values(), "PRIVATE SYNTHETIC PROMPT"):
            self.assertNotIn(secret, dumped)

    def test_preview_names_the_first_actually_configured_provider(self):
        only_openrouter = demo.preview("Synthetic", environ={
            "OPENROUTER_API_KEY": "synthetic-openrouter-key",
        })
        self.assertEqual(only_openrouter["default_provider"], "openrouter")
        self.assertEqual(only_openrouter["available_providers"], ["openrouter"])
        self.assertIsNone(demo.preview("Synthetic", environ={})["default_provider"])

    def test_execute_needs_explicit_consent(self):
        with self.assertRaises(demo.ApiDemoError), patch(
            "urllib.request.urlopen", side_effect=AssertionError("network used")
        ):
            demo.run("Synthetic prompt", environ=self.env)

    def test_no_keys_fail_closed_before_network(self):
        with self.assertRaises(demo.ApiDemoError), patch(
            "urllib.request.urlopen", side_effect=AssertionError("network used")
        ):
            demo.run("Synthetic prompt", environ={}, consent=True, allow_fallback=True)

    def test_only_first_provider_on_success(self):
        seen = []

        def opener(request, *, timeout):
            seen.append((request, timeout))
            return answer()

        result = demo.run("Synthetic prompt", environ=self.env, consent=True,
                          allow_fallback=True, urlopen=opener)
        self.assertEqual(result["provider"], "groq")
        self.assertEqual(result["text"], "Synthetic answer")
        self.assertEqual(len(seen), 1)
        request, timeout = seen[0]
        self.assertEqual(request.full_url, "https://api.groq.com/openai/v1/chat/completions")
        self.assertIn("synthetic-groq-key", request.get_header("Authorization"))
        posted = json.loads(request.data)
        self.assertEqual(posted["model"], "openai/gpt-oss-120b")
        self.assertEqual(posted["max_completion_tokens"], demo.MAX_COMPLETION_TOKENS)
        self.assertEqual(posted["messages"], [{"role": "user", "content": "Synthetic prompt"}])
        self.assertGreater(timeout, 0)

    def test_429_can_fall_back_only_with_explicit_permission(self):
        visited = []

        def opener(request, *, timeout):
            visited.append(request.full_url)
            if len(visited) == 1:
                raise HTTPError(request.full_url, 429, "synthetic limit", {}, None)
            return answer("Second route")

        result = demo.run("Synthetic prompt", environ=self.env, consent=True,
                          allow_fallback=True, urlopen=opener)
        self.assertEqual(result["provider"], "openrouter")
        self.assertEqual(result["text"], "Second route")
        self.assertEqual(visited, [
            "https://api.groq.com/openai/v1/chat/completions",
            "https://openrouter.ai/api/v1/chat/completions",
        ])

    def test_without_fallback_429_never_uses_another_service(self):
        visited = []

        def opener(request, *, timeout):
            visited.append(request.full_url)
            raise HTTPError(request.full_url, 429, "synthetic limit", {}, None)

        with self.assertRaises(demo.ApiDemoError):
            demo.run("Synthetic prompt", environ=self.env, consent=True,
                     allow_fallback=False, urlopen=opener)
        self.assertEqual(len(visited), 1)

    def test_invalid_key_does_not_trigger_fallback(self):
        visited = []

        def opener(request, *, timeout):
            visited.append(request.full_url)
            raise HTTPError(request.full_url, 401, "synthetic rejection", {}, None)

        with self.assertRaises(demo.ApiDemoError):
            demo.run("Synthetic prompt", environ=self.env, consent=True,
                     allow_fallback=True, urlopen=opener)
        self.assertEqual(len(visited), 1)

    def test_transport_timeout_can_fall_back(self):
        visited = []

        def opener(request, *, timeout):
            visited.append(request.full_url)
            if len(visited) == 1:
                raise URLError("synthetic network outage")
            return answer()

        result = demo.run("Synthetic prompt", environ=self.env, consent=True,
                          allow_fallback=True, urlopen=opener)
        self.assertEqual(result["provider"], "openrouter")
        self.assertEqual(len(visited), 2)

    def test_invalid_reply_fails_closed_without_second_disclosure(self):
        visited = []

        def opener(request, *, timeout):
            visited.append(request.full_url)
            return Reply({"choices": [{"message": {"content": None}}]})

        with self.assertRaises(demo.ApiDemoError):
            demo.run("Synthetic prompt", environ=self.env, consent=True,
                     allow_fallback=True, urlopen=opener)
        self.assertEqual(len(visited), 1)

    def test_reject_oversized_empty_or_non_text_prompts(self):
        for prompt in ("", " ", "x" * (demo.MAX_PROMPT_BYTES + 1), None):
            with self.subTest(prompt_type=type(prompt).__name__):
                with self.assertRaises(demo.ApiDemoError):
                    demo.preview(prompt, environ=self.env)

    def test_cli_is_dry_run_by_default_and_no_keys_are_required(self):
        script = Path(__file__).resolve().parents[1] / "examples" / "free_ai_api.py"
        env = os.environ.copy()
        env.pop("GROQ_API_KEY", None)
        env.pop("OPENROUTER_API_KEY", None)
        completed = subprocess.run([sys.executable, "-S", str(script), "Test message"],
                                   text=True, capture_output=True, env=env, timeout=15)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(completed.stdout)["status"], "preview")
        self.assertNotIn("Test message", completed.stdout)


if __name__ == "__main__":
    unittest.main()
