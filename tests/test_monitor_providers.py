#!/usr/bin/env python3
"""Which LLM the ontology coverage monitor asks, and what it sends to Meta's Model API (REQ-032).

The request tests run the real OpenAI SDK with only the network replaced, by a stand-in server
that accepts what Meta's documentation says its Chat Completions endpoint accepts
(https://dev.meta.ai/docs/protocols/chat-completions) and refuses the rest. They need the
`monitor` dependency group (`uv sync --group monitor`) and are skipped without it, unless
REQUIRE_MONITOR_SDK=1 (set in CI), so they can't be skipped there unnoticed.
"""

import contextlib
import importlib.util
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

from tools import monitor_aws_changes, propose_ontology_updates
from tools.propose_ontology_updates import (
    FINDINGS_SCHEMA,
    PROVIDER_KEYS,
    call_llm,
    check_findings,
    provider,
)

SETTINGS = (
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "MODEL_API_KEY",
    "MONITOR_PROVIDER",
    "OPENAI_MODEL",
    "META_MODEL",
    "OPENAI_BASE_URL",
)
FINDING = {
    "service_name": "AWS Example Service",
    "is_new": True,
    "rationale": "A service the ontology has no class for.",
    "candidate_classes": ["ExampleThing"],
    "candidate_properties": ["hasExampleThing"],
    "example_arn_format": None,
    "source_link": "https://aws.amazon.com/about-aws/whats-new/example",
}


def settings(**values):
    """Set the monitor's settings to exactly these; the rest are unset, whatever the shell has."""
    kept = {k: v for k, v in os.environ.items() if k not in SETTINGS}
    return mock.patch.dict(os.environ, {**kept, **values}, clear=True)


class TestProviderChoice(unittest.TestCase):
    def test_the_first_key_in_order_is_used(self):
        for keys, expected in (
            (("MODEL_API_KEY",), "meta"),
            (("OPENAI_API_KEY",), "openai"),
            (("ANTHROPIC_API_KEY",), "claude"),
            (("OPENAI_API_KEY", "MODEL_API_KEY"), "openai"),
            (("ANTHROPIC_API_KEY", "MODEL_API_KEY"), "claude"),
            (("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "MODEL_API_KEY"), "claude"),
        ):
            with self.subTest(keys=keys), settings(**dict.fromkeys(keys, "k")):
                self.assertEqual(provider(), expected)

    def test_monitor_provider_overrides_the_order(self):
        every = {"ANTHROPIC_API_KEY": "k", "OPENAI_API_KEY": "k", "MODEL_API_KEY": "k"}
        for named, expected in (("meta", "meta"), ("openai", "openai"), (" Meta ", "meta")):
            with self.subTest(named=named), settings(MONITOR_PROVIDER=named, **every):
                self.assertEqual(provider(), expected)

    def test_an_empty_setting_counts_as_unset(self):
        """GitHub passes a secret or variable that doesn't exist as an empty string."""
        with settings(ANTHROPIC_API_KEY="", OPENAI_API_KEY="", MODEL_API_KEY="k"):
            self.assertEqual(provider(), "meta")
        with settings(MONITOR_PROVIDER="", OPENAI_API_KEY="k", MODEL_API_KEY="k"):
            self.assertEqual(provider(), "openai")

    def test_a_named_provider_without_its_key_is_an_error_not_a_fallback(self):
        with settings(MONITOR_PROVIDER="meta", OPENAI_API_KEY="k", ANTHROPIC_API_KEY="k"):
            with self.assertRaisesRegex(ValueError, "MODEL_API_KEY is not set"):
                provider()

    def test_an_unknown_provider_is_an_error_that_lists_the_choices(self):
        with settings(MONITOR_PROVIDER="gemini", OPENAI_API_KEY="k"):
            with self.assertRaisesRegex(ValueError, "claude, openai, meta"):
                provider()

    def test_no_key_is_an_error_that_names_all_three(self):
        with settings(), self.assertRaisesRegex(ValueError, "MODEL_API_KEY"):
            provider()

    def test_the_tool_stops_before_reading_anything_when_no_provider_can_be_used(self):
        for values in ({}, {"MONITOR_PROVIDER": "meta", "OPENAI_API_KEY": "k"}):
            with (
                self.subTest(values=values),
                settings(**values),
                mock.patch.object(propose_ontology_updates, "setup_tool_logging"),
                mock.patch.object(propose_ontology_updates, "AWSChangeMonitor") as monitor,
                mock.patch.object(sys, "argv", ["tool"]),
                self.assertLogs(level="ERROR") as logs,
            ):
                self.assertEqual(propose_ontology_updates.main(), 1)
                monitor.assert_not_called()
                self.assertIn("MODEL_API_KEY", "\n".join(logs.output))

    def test_only_the_chosen_provider_is_asked(self):
        every = {"ANTHROPIC_API_KEY": "k", "OPENAI_API_KEY": "k", "MODEL_API_KEY": "k"}
        for named in ("claude", "openai", "meta"):
            with (
                self.subTest(named=named),
                settings(MONITOR_PROVIDER=named, **every),
                mock.patch.multiple(
                    propose_ontology_updates,
                    call_claude=mock.DEFAULT,
                    call_openai=mock.DEFAULT,
                    call_meta=mock.DEFAULT,
                ) as calls,
                self.assertLogs(level="INFO") as logs,
            ):
                calls[f"call_{named}"].return_value = {"findings": [FINDING]}
                self.assertEqual(call_llm("prompt"), {"findings": [FINDING]})
                asked = sorted(name for name, call in calls.items() if call.called)
                self.assertEqual(asked, [f"call_{named}"])
                calls[f"call_{named}"].assert_called_once_with("prompt")
                self.assertIn(f"Triaging announcements with {named}", "\n".join(logs.output))


class TestWorkflow(unittest.TestCase):
    def test_the_workflow_passes_every_setting_the_tool_reads(self):
        """A setting the tool reads and the workflow doesn't pass would be ignored on GitHub."""
        root = Path(__file__).parent.parent
        source = (root / "tools" / "propose_ontology_updates.py").read_text()
        workflow = (root / ".github" / "workflows" / "ontology-monitor.yml").read_text()
        read = set(re.findall(r'os\.(?:getenv\(|environ\[)"([A-Z_]+)"', source))
        read = {name for name in read if not name.startswith("GITHUB_")} | (
            set(SETTINGS) - {"OPENAI_BASE_URL"}
        )
        self.assertLessEqual(set(PROVIDER_KEYS.values()), read)
        for name in sorted(read):
            store = "secrets" if name in PROVIDER_KEYS.values() else "vars"
            with self.subTest(name=name):
                self.assertIn(f"          {name}: ${{{{ {store}.{name} }}}}\n", workflow)


class TestAnswerShape(unittest.TestCase):
    def test_a_full_answer_is_returned_unchanged(self):
        for answer in ({"findings": []}, {"findings": [FINDING, dict(FINDING, is_new=False)]}):
            self.assertIs(check_findings(answer), answer)

    def test_an_answer_of_another_shape_is_refused(self):
        without_arn = {k: v for k, v in FINDING.items() if k != "example_arn_format"}
        for answer, message in (
            ([FINDING], "no list of findings"),
            ({"results": [FINDING]}, "no list of findings"),
            ({"findings": FINDING}, "no list of findings"),
            ({"findings": [without_arn]}, "lacks example_arn_format"),
            ({"findings": [FINDING, "text"]}, "lacks service_name"),
        ):
            with self.subTest(answer=answer), self.assertRaisesRegex(RuntimeError, message):
                check_findings(answer)

    def test_the_check_covers_every_key_the_proposal_is_written_from(self):
        required = FINDINGS_SCHEMA["properties"]["findings"]["items"]["required"]
        self.assertEqual(sorted(required), sorted(FINDING))
        for key in required:
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError, f"lacks {key}"):
                check_findings({"findings": [{k: v for k, v in FINDING.items() if k != key}]})


HAS_SDK = importlib.util.find_spec("openai") is not None

# Request fields Meta's Chat Completions endpoint takes; it answers HTTP 400 to others that OpenAI
# takes, such as stop, text and max_output_tokens.
META_ACCEPTS = {
    "model",
    "messages",
    "temperature",
    "top_p",
    "max_completion_tokens",
    "stream",
    "reasoning_effort",
    "seed",
    "n",
    "prompt_cache_retention",
    "safety_identifier",
    "prompt_cache_key",
    "user",
    "logprobs",
    "top_logprobs",
    "tools",
    "tool_choice",
    "response_format",
}
META_MODELS = {"muse-spark-1.3", "muse-spark-1.2", "muse-spark-1.1"}


class StandInServers:
    """Answers the SDK's requests as Meta's and OpenAI's servers would; records each request."""

    def __init__(self, content=None, finish_reason="stop", refusal=None):
        self.content = json.dumps({"findings": [FINDING]}) if content is None else content
        self.finish_reason = finish_reason
        self.refusal = refusal
        self.requests = []

    def __call__(self, request):
        import httpx2

        body = json.loads(request.content)
        self.requests.append(mock.Mock(url=str(request.url), headers=request.headers, body=body))
        key = request.headers.get("authorization")
        if str(request.url) == "https://api.meta.ai/v1/chat/completions":
            status, reply = self.meta(key, body)
            return httpx2.Response(status, json=reply)
        if str(request.url) == "https://api.openai.com/v1/responses":
            status, reply = self.openai(key, body)
            return httpx2.Response(status, json=reply)
        return httpx2.Response(404, json={"error": {"message": f"No route for {request.url}"}})

    @staticmethod
    def error(status, kind, code, message):
        return status, {"error": {"message": message, "type": kind, "code": code}}

    def meta(self, key, body):
        if key != "Bearer meta-key":
            return self.error(401, "authentication_error", "invalid_api_key", "Unauthorized")
        unknown = sorted(set(body) - META_ACCEPTS)
        if unknown:
            return self.error(400, "invalid_request_error", None, f"Unsupported: {unknown}")
        if body.get("model") not in META_MODELS:
            return self.error(404, "invalid_request_error", "model_not_found", "No such model")
        message = {"role": "assistant", "content": self.content}
        if self.refusal:
            message["refusal"] = self.refusal
        return 200, {
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "created": 1798761600,
            "model": body["model"],
            "choices": [{"index": 0, "message": message, "finish_reason": self.finish_reason}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
        }

    def openai(self, key, body):
        if key != "Bearer openai-key":
            return self.error(401, "invalid_request_error", "invalid_api_key", "Incorrect API key")
        part = {"type": "output_text", "text": self.content, "annotations": []}
        return 200, {
            "id": "resp_1",
            "object": "response",
            "created_at": 1798761600,
            "status": "completed",
            "model": body["model"],
            "output": [
                {
                    "id": "msg_1",
                    "type": "message",
                    "status": "completed",
                    "role": "assistant",
                    "content": [part],
                }
            ],
            "parallel_tool_calls": True,
            "tool_choice": "auto",
            "tools": [],
        }


@unittest.skipUnless(
    HAS_SDK or os.environ.get("REQUIRE_MONITOR_SDK") == "1",
    "needs the monitor dependency group: uv sync --group monitor",
)
class TestRequests(unittest.TestCase):
    """What leaves the machine: the address, the key and the request body."""

    @contextlib.contextmanager
    def servers(self, **reply):
        """Route the SDK's requests to the stand-in servers, and nothing else about it."""
        import httpx2
        import openai

        servers = StandInServers(**reply)
        real = openai.OpenAI

        def client(**kwargs):
            transport = httpx2.MockTransport(servers)
            return real(**kwargs, http_client=httpx2.Client(transport=transport))

        with mock.patch.object(openai, "OpenAI", client), self.assertLogs(level="INFO"):
            yield servers

    # Both keys set, as when a Meta key is added beside an OpenAI one, and an address set for
    # OpenAI: neither may change where the Meta request goes or which key it carries.
    BOTH = {
        "MODEL_API_KEY": "meta-key",
        "OPENAI_API_KEY": "openai-key",
        "OPENAI_BASE_URL": "https://api.openai.com/v1",
    }

    def test_meta_gets_the_meta_key_at_metas_address_and_never_the_openai_key(self):
        with settings(MONITOR_PROVIDER="meta", **self.BOTH), self.servers() as servers:
            answer = call_llm("Which of these is new?")
        self.assertEqual(answer, {"findings": [FINDING]})
        (request,) = servers.requests
        self.assertEqual(request.url, "https://api.meta.ai/v1/chat/completions")
        self.assertEqual(request.headers["authorization"], "Bearer meta-key")
        self.assertNotIn("openai-key", str(dict(request.headers)) + json.dumps(request.body))
        self.assertEqual(
            request.body,
            {
                "model": "muse-spark-1.3",
                "max_completion_tokens": 16000,
                "messages": [{"role": "user", "content": "Which of these is new?"}],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "findings", "schema": FINDINGS_SCHEMA},
                },
            },
        )

    def test_openai_still_gets_the_openai_key_at_openais_address(self):
        with settings(**self.BOTH), self.servers() as servers:
            answer = call_llm("Which of these is new?")
        self.assertEqual(answer, {"findings": [FINDING]})
        (request,) = servers.requests
        self.assertEqual(request.url, "https://api.openai.com/v1/responses")
        self.assertEqual(request.headers["authorization"], "Bearer openai-key")
        self.assertNotIn("meta-key", str(dict(request.headers)) + json.dumps(request.body))

    def test_meta_model_variable_chooses_the_model(self):
        with settings(MODEL_API_KEY="meta-key", META_MODEL="muse-spark-1.2"):
            with self.servers() as servers:
                call_llm("prompt")
        self.assertEqual(servers.requests[0].body["model"], "muse-spark-1.2")
        with settings(MODEL_API_KEY="meta-key", META_MODEL=""), self.servers() as servers:
            call_llm("prompt")
        self.assertEqual(servers.requests[0].body["model"], "muse-spark-1.3")

    def test_a_refused_key_fails_the_run(self):
        import openai

        with settings(MODEL_API_KEY="wrong-key"), self.servers() as servers:
            with self.assertRaises(openai.AuthenticationError):
                call_llm("prompt")
        self.assertEqual(len(servers.requests), 1)

    def test_an_unknown_model_fails_the_run(self):
        import openai

        with settings(MODEL_API_KEY="meta-key", META_MODEL="gpt-5.5"), self.servers():
            with self.assertRaises(openai.NotFoundError):
                call_llm("prompt")

    def test_an_answer_that_is_cut_off_refused_or_incomplete_fails_the_run(self):
        half = json.dumps({"findings": [FINDING]})[:40]
        for reply, message in (
            ({"finish_reason": "length", "content": half}, "ended with 'length'"),
            ({"finish_reason": "content_filter", "content": ""}, "ended with 'content_filter'"),
            ({"refusal": "I can't help with that.", "content": ""}, "declined the request"),
            ({"content": json.dumps({"findings": [{"service_name": "x"}]})}, "lacks is_new"),
        ):
            with (
                self.subTest(reply=reply),
                settings(MODEL_API_KEY="meta-key"),
                self.servers(**reply),
                self.assertRaisesRegex(RuntimeError, message),
            ):
                call_llm("prompt")

    def test_the_tool_writes_a_proposal_from_metas_answer(self):
        announcement = {
            "title": "AWS Example Service is now generally available",
            "description": "A new service.",
            "link": FINDING["source_link"],
        }
        with (
            tempfile.TemporaryDirectory() as tmp,
            settings(GITHUB_OUTPUT=str(Path(tmp) / "out"), **self.BOTH, MONITOR_PROVIDER="meta"),
            mock.patch.object(propose_ontology_updates, "setup_tool_logging"),
            mock.patch.object(
                monitor_aws_changes.AWSChangeMonitor,
                "monitor_whats_new",
                return_value=[announcement],
            ),
            mock.patch.object(
                monitor_aws_changes.AWSChangeMonitor,
                "monitor_cloudformation_resources",
                return_value={"new_types": [], "withdrawn_modeled_types": {}},
            ),
            mock.patch.object(sys, "argv", ["tool", "--output-dir", str(Path(tmp) / "proposals")]),
            self.servers() as servers,
        ):
            code = propose_ontology_updates.main()
            (proposal,) = (Path(tmp) / "proposals").iterdir()
            text = proposal.read_text()
            outputs = (Path(tmp) / "out").read_text()
        self.assertEqual(code, 0)
        self.assertIn("## AWS Example Service", text)
        self.assertIn("`ExampleThing`", text)
        self.assertIn("findings=true", outputs)
        (request,) = servers.requests
        self.assertEqual(request.url, "https://api.meta.ai/v1/chat/completions")
        self.assertIn(announcement["title"], request.body["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()
