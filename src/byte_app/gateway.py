"""Bounded standard-library Chat Completions adapter; no configuration fallback."""
from copy import deepcopy
import json
from pathlib import Path
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from byte_eval.runner import AdapterInfo, Response

PROJECT_ENV = Path(__file__).resolve().parents[2] / ".env"
REQUEST_LIMIT = 999


class GatewayError(RuntimeError):
    """Messages are fixed codes, never URLs, credentials, or HTTP bodies."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_config(path):
    try:
        values = {}
        for raw in Path(path).read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)", line)
            if not match or match[1] in values:
                raise ValueError()
            value = match[2].strip()
            if value.startswith(("'", '"')):
                if len(value) < 2 or value[-1] != value[0]: raise ValueError()
                value = value[1:-1]
            elif "'" in value or '"' in value:
                raise ValueError()
            values[match[1]] = value
        key, base = values["OPENAI_API_KEY"], values["OPENAI_BASE_URL"]
        if not key.strip() or not base.strip() or any(c in key for c in "\r\n"):
            raise ValueError()
        url = urllib.parse.urlsplit(base)
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment or any(c.isspace() for c in base):
            raise ValueError()
        return key, base.rstrip("/") + "/chat/completions"
    except Exception:
        raise GatewayError("invalid_gateway_configuration") from None


class GatewayAdapter:
    def __init__(self, *, env_file=PROJECT_ENV, model, reasoning_effort, max_completion_tokens, timeout, max_requests=REQUEST_LIMIT, opener=None):
        if (not isinstance(model, str) or not re.fullmatch(r"gpt-6(?:\.[12])?(?:-[a-z0-9]+)*", model)
                or reasoning_effort not in {"low", "medium", "high"}
                or type(max_completion_tokens) is not int or not 1 <= max_completion_tokens <= 1024
                or type(max_requests) is not int or not 1 <= max_requests <= REQUEST_LIMIT
                or isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 60):
            raise GatewayError("invalid_gateway_parameters")
        self.__key, self.__endpoint = read_config(env_file)
        self.model, self.reasoning_effort = model, reasoning_effort
        self.max_completion_tokens, self.timeout, self.max_requests = max_completion_tokens, timeout, max_requests
        self.info = AdapterInfo(model=model, adapter="configured-chat-completions", is_real=True,
                                sampling={"reasoning_effort": reasoning_effort}, output_token_budget=max_completion_tokens)
        self._opener = opener if opener is not None else urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        self._lock, self._count, self._calls = threading.Lock(), 0, []
        self._outbound_count = 0

    @property
    def outbound_count(self):
        """Transport entry attempts, not proof of provider receipt or billing."""
        return self._outbound_count

    @property
    def request_count(self):
        return self._count

    @property
    def calls(self):
        return deepcopy(self._calls)

    def _redact(self, value):
        if isinstance(value, str):
            # Inspect JSON escape layers too: the original representation must
            # not let a reader recover a credential by decoding it later.
            decoded = value
            escape = r'\\u[dD][89aAbB][0-9a-fA-F]{2}\\u[dD][c-fC-F][0-9a-fA-F]{2}|\\u[0-9a-fA-F]{4}|\\["\\/bfnrt]'
            while True:
                if self.__key in decoded:
                    return "[REDACTED]"
                expanded = re.sub(escape, lambda m: json.loads('"' + m[0] + '"'), decoded)
                if expanded == decoded:
                    break
                decoded = expanded
            # Content can itself be a serialized JSON answer or nested metadata.
            try:
                nested = json.loads(value)
            except (ValueError, RecursionError):
                return value
            if isinstance(nested, (dict, list, str)) and nested != value:
                return json.dumps(self._redact(nested), ensure_ascii=False)
            return value
        if isinstance(value, list): return [self._redact(v) for v in value]
        if isinstance(value, dict):
            return {self._redact(str(k)): "[REDACTED]" if str(k).lower() in {"authorization", "api_key", "openai_api_key", "x-api-key"} else self._redact(v) for k, v in value.items()}
        return value

    def generate(self, messages):
        payload = {"model": self.model, "reasoning_effort": self.reasoning_effort, "max_completion_tokens": self.max_completion_tokens, "messages": deepcopy(messages)}
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        with self._lock:
            if self._count >= self.max_requests:
                raise GatewayError("gateway_request_limit")
            self._count += 1  # Failed requests consume budget too.
            call = {"number": self._count, "request": self._redact(payload), "status": "attempted"}
            self._calls.append(call)
        started = time.perf_counter()
        try:
            request = urllib.request.Request(self.__endpoint, data=data, headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.__key}, method="POST")
            with self._lock:
                self._outbound_count += 1
                call["outbound_attempted"] = True
            with self._opener.open(request, timeout=self.timeout) as response:
                status = response.getcode()
                if not isinstance(status, int) or not 200 <= status < 300:
                    raise GatewayError("gateway_http_error")
                raw = response.read(8_000_001)
            if len(raw) > 8_000_000:
                raise GatewayError("gateway_response_too_large")
            try:
                body = json.loads(raw.decode("utf-8"))
                if not isinstance(body, dict):
                    raise GatewayError("gateway_invalid_response")
                # Persist only this sanitized representation, including failures.
                # Malformed raw bytes are deliberately never retained.
                safe_body = self._redact(body)
                call["response"] = safe_body
                usage = {}
                raw_usage = body.get("usage")
                invalid_usage = raw_usage is not None and not isinstance(raw_usage, dict)
                if isinstance(raw_usage, dict):
                    for raw_key, key in (("prompt_tokens", "input_tokens"), ("completion_tokens", "output_tokens")):
                        if raw_key in raw_usage:
                            amount = raw_usage[raw_key]
                            if type(amount) is int and amount >= 0:
                                usage[key] = amount
                            else:
                                invalid_usage = True
                call["usage"] = deepcopy(usage)
                if invalid_usage:
                    raise GatewayError("gateway_invalid_usage")
                choice = body["choices"][0]
                reason = choice["finish_reason"]
                content = choice["message"]["content"]
                if reason == "length": raise GatewayError("gateway_output_truncated")
                if reason != "stop" or not isinstance(content, str) or not content.strip():
                    raise GatewayError("gateway_invalid_response")
            except GatewayError:
                raise
            except Exception:
                raise GatewayError("gateway_invalid_response") from None
            call.update(status="completed", response=safe_body, usage=deepcopy(usage))
            return Response(self._redact(content), usage=usage, provider_metadata={"gateway_call": call["number"], "response": safe_body, "latency_seconds": time.perf_counter() - started})
        except GatewayError as error:
            call.update(status="failed", error=str(error))
            raise GatewayError(str(error)) from None
        except urllib.error.HTTPError as error:
            call.update(status="failed", error="gateway_http_error", http_status=error.code)
            raise GatewayError("gateway_http_error") from None
        except Exception:
            call.update(status="failed", error="gateway_transport_error")
            raise GatewayError("gateway_transport_error") from None
        finally:
            call["latency_seconds"] = time.perf_counter() - started
