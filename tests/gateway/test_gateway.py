from contextlib import redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import ssl
import sys
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_app.gateway import GatewayAdapter, GatewayError, NoRedirect
from byte_app import cli

KEY = "fake-test-key-DO-NOT-USE"


class Reply:
    def __init__(self, body, status=200):
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.status = status
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def getcode(self): return self.status
    def read(self, limit): return self.body[:limit]


class FakeOpener:
    def __init__(self, behavior=None): self.requests, self.behavior = [], behavior
    def open(self, request, timeout):
        self.requests.append((request, timeout))
        if isinstance(self.behavior, Exception): raise self.behavior
        if self.behavior is not None: return self.behavior
        return Reply({"choices": [{"message": {"content": "test output"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 12, "completion_tokens": 5}})


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = Path(self.temp.name) / "test.env"
        self.env.write_text('OPENAI_API_KEY="'+KEY+'"\nOPENAI_BASE_URL=\'https://gateway.invalid/custom/v1/\'\n', encoding="utf8")
    def tearDown(self): self.temp.cleanup()
    def adapter(self, opener=None, **kwargs):
        return GatewayAdapter(env_file=self.env, model="gpt-6.1-sol", reasoning_effort="low", max_completion_tokens=1024, timeout=10, opener=opener or FakeOpener(), **kwargs)

    def test_configured_url_path_credentials_and_explicit_parameters(self):
        opener = FakeOpener()
        adapter = self.adapter(opener)
        result = adapter.generate([{"role": "user", "content": "synthetic"}])
        request, timeout = opener.requests[0]
        self.assertEqual(request.full_url, "https://gateway.invalid/custom/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer " + KEY)
        body = json.loads(request.data)
        self.assertEqual((body["model"], body["reasoning_effort"], body["max_completion_tokens"]), ("gpt-6.1-sol", "low", 1024))
        self.assertEqual(timeout, 10)
        self.assertTrue(adapter.info.is_real)
        self.assertEqual(result.usage, {"input_tokens": 12, "output_tokens": 5})
        self.assertNotIn(KEY, json.dumps([result.content, result.provider_metadata, adapter.calls]))

    def test_no_env_variable_or_default_url_key_fallback(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": KEY, "OPENAI_BASE_URL": "https://wrong.invalid"}):
            self.env.write_text("OPENAI_API_KEY=x\n", encoding="utf8")
            with self.assertRaisesRegex(GatewayError, "invalid_gateway_configuration"): self.adapter()
            self.env.unlink()
            with self.assertRaises(GatewayError): self.adapter()

    def test_invalid_env_shapes_do_not_expose_config_values(self):
        for text in ('OPENAI_API_KEY="'+KEY+'\nOPENAI_BASE_URL=https://gateway.invalid',
                     'OPENAI_API_KEY=\nOPENAI_BASE_URL=https://gateway.invalid',
                     'OPENAI_API_KEY='+KEY+'\nOPENAI_API_KEY=second\nOPENAI_BASE_URL=https://gateway.invalid',
                     'OPENAI_API_KEY='+KEY+'\nOPENAI_BASE_URL=https://user:password@gateway.invalid',
                     'OPENAI_API_KEY='+KEY+'\nOPENAI_BASE_URL=https://gateway.invalid/v1?key=secret'):
            self.env.write_text(text, encoding="utf8")
            with self.assertRaises(GatewayError) as caught: self.adapter()
            self.assertNotIn(KEY, str(caught.exception))

    def test_request_limit_counts_failures_without_retry(self):
        opener = FakeOpener(TimeoutError(KEY))
        adapter = self.adapter(opener, max_requests=2)
        for _ in range(2):
            with self.assertRaisesRegex(GatewayError, "gateway_transport_error"): adapter.generate([])
        with self.assertRaisesRegex(GatewayError, "gateway_request_limit"): adapter.generate([])
        self.assertEqual(adapter.request_count, 2)
        self.assertEqual(len(opener.requests), 2)
        self.assertNotIn(KEY, json.dumps(adapter.calls))

    def test_http_errors_redirects_timeout_do_not_log_raw_body_or_url(self):
        for code in (302, 401, 429, 500):
            body = io.BytesIO((KEY + " RAW-ERROR-BODY").encode())
            error = urllib.error.HTTPError("https://gateway.invalid/" + KEY, code, KEY, {}, body)
            opener = FakeOpener(error)
            adapter = self.adapter(opener)
            with self.assertRaises(GatewayError) as caught: adapter.generate([])
            self.assertNotIn(KEY, str(caught.exception))
            self.assertEqual(len(opener.requests), 1)
            self.assertEqual(body.tell(), 0)
            self.assertNotIn("RAW-ERROR-BODY", json.dumps(adapter.calls))
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, "https://other.invalid"))

    def test_production_opener_disables_redirect_proxy_and_uses_tls_validation(self):
        adapter = self.adapter()  # fake, then inspect construction separately
        with patch("byte_app.gateway.urllib.request.build_opener") as build:
            GatewayAdapter(env_file=self.env, model="gpt-6.1-sol", reasoning_effort="low", max_completion_tokens=1024, timeout=10)
        handlers = build.call_args.args
        self.assertTrue(any(isinstance(h, NoRedirect) for h in handlers))
        tls = next(h for h in handlers if hasattr(h, "_context"))
        self.assertEqual(tls._context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(tls._context.check_hostname)
        self.assertEqual(next(h for h in handlers if hasattr(h, "proxies")).proxies, {})

    def test_response_length_empty_malformed_and_usage_rejected(self):
        bodies = [b"not JSON", {"choices": []}, {"choices": [{"finish_reason": "length", "message": {"content": "partial"}}]},
                  {"choices": [{"finish_reason": "stop", "message": {"content": ""}}]},
                  {"choices": [{"finish_reason": "stop", "message": {"content": "ok"}}], "usage": {"prompt_tokens": -1}}]
        for body in bodies:
            adapter = self.adapter(FakeOpener(Reply(body)))
            with self.assertRaises(GatewayError): adapter.generate([])
            self.assertEqual(adapter.request_count, 1)

    def test_missing_usage_unknown_and_success_key_echo_redacted(self):
        adapter = self.adapter(FakeOpener(Reply({"choices": [{"finish_reason": "stop", "message": {"content": KEY}}], "api_key": KEY})))
        response = adapter.generate([])
        self.assertEqual(response.usage, {})
        self.assertNotIn(KEY, json.dumps([response.content, response.provider_metadata, adapter.calls]))
        self.assertEqual(response.content, "[REDACTED]")

    def test_invalid_model_budgets_and_timeouts(self):
        for field, value in (("model", "gpt-5"), ("model", "gpt-6.3-sol"), ("timeout", 61), ("max_completion_tokens", 1025), ("max_requests", 1000)):
            kwargs = dict(env_file=self.env, model="gpt-6.1-sol", reasoning_effort="low", max_completion_tokens=1024, timeout=10, max_requests=6, opener=FakeOpener())
            kwargs[field] = value
            with self.assertRaises(GatewayError): GatewayAdapter(**kwargs)

    def assert_no_recoverable_key(self, value):
        if isinstance(value, dict):
            for key, item in value.items():
                self.assert_no_recoverable_key(key)
                self.assert_no_recoverable_key(item)
        elif isinstance(value, list):
            for item in value: self.assert_no_recoverable_key(item)
        elif isinstance(value, str):
            self.assertNotIn(KEY, value)
            try: decoded = json.loads(value)
            except (ValueError, RecursionError): return
            if decoded != value: self.assert_no_recoverable_key(decoded)

    def test_escaped_credentials_cannot_be_recovered_from_persisted_responses(self):
        for reason, choices in (("stop", None), ("length", None), ("stop", [])):
            with self.subTest(reason=reason, choices=choices):
                # The wire does not contain the plaintext key; JSON decoding does.
                nested = json.dumps({"authorization": "OTHER-SECRET", "value": KEY})
                body = {"choices": choices if choices is not None else [{"finish_reason": reason, "message": {"content": nested}}],
                        "api_key": KEY, "metadata": {"nested": json.dumps({"api_key": "OTHER-SECRET"})},
                        "usage": {"prompt_tokens": 12, "completion_tokens": 1024}}
                raw = json.dumps(body).replace("fake", r"f\u0061ke").encode()
                self.assertNotIn(KEY.encode(), raw)
                adapter = self.adapter(FakeOpener(Reply(raw)))
                artifacts = {}
                if reason == "stop" and choices is None:
                    response = adapter.generate([])
                    artifacts.update(content=response.content, metadata=response.provider_metadata)
                else:
                    with self.assertRaises(GatewayError): adapter.generate([])
                artifacts["calls"] = adapter.calls
                path = Path(self.temp.name) / "persisted.json"
                path.write_text(json.dumps(artifacts), encoding="utf8")
                persisted = json.loads(path.read_text(encoding="utf8"))
                self.assert_no_recoverable_key(persisted)
                self.assertNotIn("OTHER-SECRET", json.dumps(persisted))
                self.assertNotIn("response_text", persisted["calls"][0])
                self.assertEqual(adapter.request_count, 1)

    def test_nested_escape_echo_and_malformed_bytes_are_not_persisted(self):
        # Repeated JSON string escaping also cannot survive content/request traces.
        encoded = KEY.replace("a", r"\u0061")
        for _ in range(3): encoded = json.dumps(encoded)
        body = {"choices": [{"finish_reason": "stop", "message": {"content": encoded}}]}
        adapter = self.adapter(FakeOpener(Reply(body)))
        response = adapter.generate([{"role": "user", "content": encoded}])
        self.assert_no_recoverable_key(json.loads(json.dumps([adapter.calls, response.content, response.provider_metadata])))
        self.assertEqual(response.content, "[REDACTED]")
        malformed = b'{"api_key":"' + KEY.replace("a", r"\u0061").encode() + b'", BROKEN'
        adapter = self.adapter(FakeOpener(Reply(malformed)))
        with self.assertRaisesRegex(GatewayError, "gateway_invalid_response"): adapter.generate([])
        self.assertNotIn("response", adapter.calls[0])
        self.assertNotIn("response_text", adapter.calls[0])
        self.assert_no_recoverable_key(adapter.calls)
        self.assertEqual(adapter.calls[0]["status"], "failed")

    def test_failed_responses_keep_each_valid_usage_field(self):
        for choices, usage, expected in (
            ([{"finish_reason": "length", "message": {"content": "partial"}}], {"prompt_tokens": 12, "completion_tokens": 1024}, {"input_tokens": 12, "output_tokens": 1024}),
            ([], {"prompt_tokens": 12, "completion_tokens": 1024}, {"input_tokens": 12, "output_tokens": 1024}),
            ([], {"prompt_tokens": 12}, {"input_tokens": 12}),
            ([], {"prompt_tokens": 12, "completion_tokens": -1}, {"input_tokens": 12}),
            ([], {"prompt_tokens": True, "completion_tokens": 0}, {"output_tokens": 0}),
            ([], None, {})):
            opener = FakeOpener(Reply({"choices": choices, "usage": usage}))
            adapter = self.adapter(opener, max_requests=1)
            with self.assertRaises(GatewayError): adapter.generate([])
            self.assertEqual(adapter.calls[0]["usage"], expected)
            self.assertEqual(adapter.calls[0]["status"], "failed")
            with self.assertRaisesRegex(GatewayError, "gateway_request_limit"): adapter.generate([])
            self.assertEqual((adapter.request_count, len(opener.requests)), (1, 1))

    def test_smoke_failed_usage_summary_preserves_known_and_unknown_slots(self):
        spec = importlib.util.spec_from_file_location("gateway_failed_smoke_test", ROOT / "evaluation/app/real_smoke.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        class Opener:
            def __init__(self): self.count = 0
            def open(self, request, timeout):
                self.count += 1
                usage = {"prompt_tokens": 12, "completion_tokens": 1024} if self.count % 2 else {"prompt_tokens": 7, "completion_tokens": -1}
                body = {"choices": [{"finish_reason": "length", "message": {"content": "partial"}}], "usage": usage, "api_key": KEY}
                return Reply(json.dumps(body).replace("fake", r"f\u0061ke").encode())
        adapter = self.adapter(Opener())
        root = ROOT / ".coordination/runtime"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as parent:
            output = Path(parent) / "failed-smoke"
            report = module.execute_smoke(output, adapter)
            self.assertEqual(report, json.loads((output / "summary.json").read_text(encoding="utf8")))
            self.assertEqual(report["request_count"], 4)
            self.assertEqual(report["app_saved"], 0)
            self.assertFalse(report["path_checks_passed"])
            self.assertTrue(all(c["status"] == "failed" for c in report["calls"]))
            self.assertEqual([c["usage"] for c in report["calls"]], [
                {"input_tokens": 12, "output_tokens": 1024}, {"input_tokens": 7, "output_tokens": "unknown"}] * 2)
            for artifact in output.rglob("*.json"):
                self.assert_no_recoverable_key(json.loads(artifact.read_text(encoding="utf8")))

    def test_cli_opt_in_and_history_do_not_construct_gateway_without_allow(self):
        runtime_root = ROOT / ".coordination/runtime"
        runtime_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=runtime_root) as parent:
            runtime = Path(parent) / "run"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(["init", "--runtime", str(runtime), "--now", "2026-11-30T12:00:00+08:00", "--sources", "A-INTRO"]), 0)
            args = ["--runtime", str(runtime), "--now", "2026-11-30T12:00:00+08:00", "--principal", "u", "--read-scopes", "A"]
            with patch("byte_app.gateway.GatewayAdapter") as gateway, redirect_stdout(io.StringIO()):
                code = cli.main(["ask", *args, "--question", "synthetic", "--project", "A", "--session", "s", "--adapter", "gateway", "--env-file", str(self.env)])
                self.assertEqual(code, 2)
                self.assertFalse(gateway.called)
                cli.main(["history", *args, "--record-id", "missing"])
                cli.main(["open-citation", *args, "--record-id", "missing"])
                self.assertFalse(gateway.called)

    def test_cli_gateway_allowed_reuses_qa_with_mock_network(self):
        root = ROOT / ".coordination/runtime"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as parent:
            runtime = Path(parent) / "run"
            with redirect_stdout(io.StringIO()): cli.main(["init", "--runtime", str(runtime), "--now", "2026-11-30T12:00:00+08:00", "--sources", "A-INTRO"])
            class Opener:
                def open(self, request, timeout):
                    body = json.loads(request.data)
                    context = json.loads(body["messages"][1]["content"])
                    doc = context["documents"][0]
                    answer = {"answer": "synthetic mock answer", "citations": [{"source_key": doc["source_key"], "version_id": doc["version_id"], "paragraph_id": doc["document"]["paragraphs"][0]["id"]}]}
                    return Reply({"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answer)}}]})
            adapter = self.adapter(Opener())
            stream = io.StringIO()
            with patch("byte_app.gateway.GatewayAdapter", return_value=adapter), redirect_stdout(stream):
                code = cli.main(["ask", "--runtime", str(runtime), "--now", "2026-11-30T12:00:00+08:00", "--principal", "u", "--read-scopes", "A", "--project", "A", "--session", "s", "--question", "synthetic", "--adapter", "gateway", "--allow-real", "--env-file", str(self.env)])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(stream.getvalue())["status"], "saved")
            self.assertEqual(adapter.request_count, 1)

    def test_smoke_mock_four_shared_calls_and_post_revoke_zero_network(self):
        spec = importlib.util.spec_from_file_location("gateway_smoke_test", ROOT / "evaluation/app/real_smoke.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        class Opener:
            def open(self, request, timeout):
                messages = json.loads(request.data)["messages"]
                if messages[0]["content"].startswith("你帮助业务人员"):
                    doc = json.loads(messages[1]["content"])["documents"][0]
                    content = json.dumps({"answer": "synthetic mock only", "citations": [{"source_key": doc["source_key"], "version_id": doc["version_id"], "paragraph_id": doc["document"]["paragraphs"][0]["id"]}]})
                else: content = "synthetic baseline mock only"
                body = {"choices": [{"finish_reason": "stop", "message": {"content": content}}], "usage": {"prompt_tokens": 10, "completion_tokens": 20},
                        "api_key": KEY, "metadata": json.dumps({"authorization": "OTHER-SECRET"})}
                return Reply(json.dumps(body).replace("fake", r"f\u0061ke").encode())
        adapter = self.adapter(Opener())
        root = ROOT / ".coordination/runtime"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as parent:
            report = module.execute_smoke(Path(parent) / "new-smoke", adapter)
            self.assertEqual(report["request_count"], 4)
            self.assertEqual(report["app_saved"], 2)
            self.assertTrue(report["path_checks_passed"])
            self.assertTrue(all(v["new_network_calls"] == 0 for v in report["revocation_checks"]))
            self.assertNotIn(KEY, "".join(p.read_text(encoding="utf8") for p in (Path(parent)/"new-smoke").rglob("*.json")))
            for artifact in (Path(parent) / "new-smoke").rglob("*.json"):
                value = json.loads(artifact.read_text(encoding="utf8"))
                self.assert_no_recoverable_key(value)
                self.assertNotIn("OTHER-SECRET", json.dumps(value))


if __name__ == "__main__": unittest.main()
