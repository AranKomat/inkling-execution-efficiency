"""Single-purpose OpenRouter gateway. Bootstrap secrets arrive only on stdin.

Budget is reserved BEFORE requests. Unknown charges keep their full reservation.
Buffered SSE is intentionally not suitable for provider time-to-first-token metrics.
"""

from __future__ import annotations
from decimal import Decimal
import hmac
import json
import math
from pathlib import Path
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.error
import urllib.request

MODEL = "openai/gpt-6.1-sol"
ROUTE = {"only": ["openai/flex"], "allow_fallbacks": False}
FLEX_FIRST_ROUTE = {
    "order": ["openai/flex", "openai"],
    "only": ["openai/flex", "openai", "azure", "azure/eu", "azure/us",
             "amazon-bedrock/global", "amazon-bedrock/us-east-1"],
    "allow_fallbacks": True,
}
# Use the MORE EXPENSIVE long-context cache-write/input and output rates even
# for short prompts. This deliberately over-reserves the published route prices.
INPUT_RATE = 0.0000025
OUTPUT_RATE = 0.0000075
MAX_BYTES = 1500000
MAX_OUTPUT = 4096
REASONING_EFFORTS = ("low", "medium", "high", "xhigh")


class Budget:
    def __init__(self, cap, prior=0, prior_held=0, *, stop_on_uncertain=False, request_limit=512,
                 authorized_cap=10, trial_caps=None):
        if (
            not 0 < cap <= authorized_cap <= 100
            or not 0 <= prior <= cap
            or not 0 <= prior_held <= cap - prior
        ):
            raise ValueError("Invalid authorized pilot budget")
        self.cap, self.charged, self.held = (
            Decimal(str(cap)),
            Decimal(str(prior)),
            Decimal(str(prior_held)),
        )
        self.carried_unknown = Decimal(str(prior_held))
        self.lock = threading.Condition()
        self.requests = 0
        self.records = []
        self.rejections = []
        self.pending = {}
        self.halted = False
        self.halted_trials = set()
        self.stop_on_uncertain = stop_on_uncertain
        self.request_limit = request_limit
        self.per_trial_limit = None
        self.trial_limits = {}
        self.trial_counts = {}
        self.trial_caps = {trial: Decimal(str(limit)) for trial, limit in (trial_caps or {}).items()}
        if (any(not limit.is_finite() or limit <= 0 for limit in self.trial_caps.values())
                or sum(self.trial_caps.values()) > self.cap - self.charged - self.held):
            raise ValueError("Invalid independent trial budgets")
        self.trial_commitments = dict.fromkeys(self.trial_caps, Decimal(0))

    def reserve(self, amount, *, trial=None, wait_seconds=0):
        amount = Decimal(str(amount))
        if not amount.is_finite() or amount <= 0:
            raise ValueError('Reservation must be a finite positive amount')
        with self.lock:
            deadline = time.monotonic() + wait_seconds
            while True:
                if self.halted or trial in self.halted_trials or self.requests >= self.request_limit:
                    raise ValueError("Pilot budget/request ceiling reached")
                trial_limit = self.trial_limits.get(trial, self.per_trial_limit)
                if trial_limit is not None and self.trial_counts.get(trial, 0) >= trial_limit:
                    raise ValueError('Per-trial request ceiling reached')
                total = self.charged + self.held + amount
                trial_cap = self.trial_caps.get(trial)
                trial_total = self.trial_commitments.get(trial, Decimal(0)) + amount
                within_trial = trial_cap is None or trial_total <= trial_cap
                if total <= self.cap and within_trial:
                    break
                # Concurrent reservations can temporarily fill the cap. Only wait
                # if settling in-flight requests could free enough room.
                remaining = deadline - time.monotonic()
                if total - sum(x[0] for x in self.pending.values()) > self.cap:
                    raise ValueError('Insufficient budget for the next request reservation')
                if not within_trial:
                    pending = sum(held for held, owner in self.pending.values() if owner == trial)
                    if trial_total - pending > trial_cap:
                        raise ValueError('Insufficient trial budget for the next request reservation')
                if remaining <= 0:
                    raise ValueError('Timed out waiting for concurrent request reservations to settle')
                self.lock.wait(remaining)
            self.held += amount
            if trial in self.trial_commitments:
                self.trial_commitments[trial] += amount
            self.requests += 1
            self.trial_counts[trial] = self.trial_counts.get(trial, 0) + 1
            self.pending[self.requests] = (amount, trial)
            return self.requests

    def settle(self, number, reserved, usage, meta):
        with self.lock:
            amount, trial = self.pending.pop(number)
            cost = usage.get("cost") if isinstance(usage, dict) else None
            known = type(cost) in (int, float) and math.isfinite(cost) and cost >= 0
            if known:
                self.held = max(Decimal(0), self.held - Decimal(str(reserved)))
                self.charged += Decimal(str(cost))
                if trial in self.trial_commitments:
                    self.trial_commitments[trial] += Decimal(str(cost)) - amount
                if cost > reserved:
                    self.halted = True
            elif self.stop_on_uncertain:
                if trial is None:
                    self.halted = True
                else:
                    self.halted_trials.add(trial)
            self.records.append(
                {
                    "request": number,
                    "reservation_usd": reserved,
                    "charged_usd": cost if known else None,
                    "unknown_charge_reservation_retained": not known,
                    "usage": usage,
                    **({"trial": trial} if trial is not None else {}),
                    **meta,
                }
            )
            self.lock.notify_all()

    def reject(self, trial, reason, amount):
        with self.lock:
            self.rejections.append({"trial": trial, "reason": reason, "reservation_usd": amount})

    def snapshot(self):
        with self.lock:
            return {
                "cap_usd": float(self.cap),
                "charged_usd": float(self.charged),
                "held_usd": float(self.held),
                "carried_unknown_usd": float(self.carried_unknown),
                "remaining_usd": float(
                    max(Decimal(0), self.cap - self.charged - self.held)
                ),
                "halted": self.halted,
                "requests": self.requests,
                "records": list(self.records),
                "rejections": list(self.rejections),
                "pending": [{"request": number, "trial": trial, "reservation_usd": float(amount)}
                            for number, (amount, trial) in self.pending.items()],
                "halted_trials": sorted(self.halted_trials),
                "trial_remaining_usd": {trial: float(max(Decimal(0), limit - self.trial_commitments[trial]))
                                        for trial, limit in self.trial_caps.items()},
            }


def routing_policy(name):
    if name == 'flex-only':
        return ROUTE, INPUT_RATE, OUTPUT_RATE
    if name == 'flex-first':
        # Bounds include the regular/regional endpoints' long-context cache-write
        # and output prices. Premium fast/ultrafast endpoints are excluded.
        return FLEX_FIRST_ROUTE, 0.000006, 0.000020
    raise ValueError('Unknown host routing policy')


def _request_completion(out, key, record_wire=None):
    outgoing = json.dumps(out).encode()
    if record_wire:
        record_wire("request", outgoing)
    request = urllib.request.Request(
        'https://openrouter.ai/api/v1/chat/completions',
        data=outgoing,
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json',
                 'HTTP-Referer': 'https://github.com/AranKomat/product-surface',
                 'X-Title': 'Product Surface bounded evaluation'},
    )
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=240) as response:
            headers_elapsed = time.monotonic() - started
            data = response.read(8 * 1024 * 1024 + 1)
            status = response.status
    except urllib.error.HTTPError as exc:
        headers_elapsed = time.monotonic() - started
        data = exc.read(8 * 1024 * 1024 + 1)
        if record_wire:
            record_wire("response", data, status=exc.code, headers_elapsed_seconds=headers_elapsed,
                        http_elapsed_seconds=time.monotonic() - started,
                        capped=len(data) > 8 * 1024 * 1024)
        raise
    if record_wire:
        record_wire("response", data, status=status, headers_elapsed_seconds=headers_elapsed,
                    http_elapsed_seconds=time.monotonic() - started,
                    capped=len(data) > 8 * 1024 * 1024)
    if len(data) > 8 * 1024 * 1024:
        raise ValueError('Oversized provider response')
    result = json.loads(data)
    if 'error' in result:
        raise ValueError('Provider returned an error')
    return result


def normalize(body, *, routing='flex-only', reasoning_effort='medium',
              max_messages=250, input_token_ceiling=None, trial_route=None):
    if reasoning_effort not in REASONING_EFFORTS:
        raise ValueError('Unknown reasoning effort')
    route, input_rate, output_rate = trial_route["rates"] if trial_route else routing_policy(routing)
    if (
        not isinstance(body, dict)
        or not isinstance(body.get("messages"), list)
        or not body["messages"]
    ):
        raise ValueError("Expected chat messages")
    if len(body["messages"]) > max_messages:
        raise ValueError("Too many messages")
    out = {
        k: body[k]
        for k in ("messages", "tools", "tool_choice", "parallel_tool_calls")
        if k in body
    }
    for message in out["messages"]:
        if not isinstance(message, dict) or message.get("role") not in (
            "system",
            "developer",
            "user",
            "assistant",
            "tool",
        ):
            raise ValueError("Invalid message")
        content = message.get("content")
        if isinstance(content, list):
            for item in content:
                if item.get("type") == "image_url":
                    # No arbitrary remote fetches. Byte-sized reservation plus a large
                    # image token allowance below covers our small rendered previews.
                    url = item.get("image_url", {}).get("url", "")
                    if not url.startswith(
                        ("data:image/png;base64,", "data:image/jpeg;base64,")
                    ):
                        raise ValueError("Only inline PNG/JPEG images supported")
                elif item.get("type") != "text":
                    raise ValueError("Unsupported paid content type")
        elif content is not None and not isinstance(content, str):
            raise ValueError("Invalid content")
    for tool in out.get("tools", []):
        if tool.get("type") != "function":
            raise ValueError("Only local function tools supported")
    out.update(
        model=trial_route["model"] if trial_route else MODEL,
        provider=route,
        reasoning={"effort": reasoning_effort},
        max_tokens=MAX_OUTPUT,
        stream=False,
        usage={"include": True},
    )
    encoded = json.dumps(out, ensure_ascii=False).encode()
    if len(encoded) > MAX_BYTES:
        raise ValueError("Request too large for the bounded pilot")
    images = sum(
        i.get("type") == "image_url"
        for m in out["messages"]
        if isinstance(m.get("content"), list)
        for i in m["content"]
    )
    # UTF-8 byte bound deliberately exceeds text token count; account for chat
    # framing/function schemas and image processing separately.
    upper_tokens = len(encoded) + 4096 + 64 * len(out["messages"]) + 65536 * images
    if input_token_ceiling is not None:
        # A request accepted by the model cannot exceed its input context.
        # This remains an upper bound, not a heuristic tokenizer estimate.
        if not isinstance(input_token_ceiling, int) or input_token_ceiling <= 0:
            raise ValueError('Invalid model input token ceiling')
        upper_tokens = min(upper_tokens, input_token_ceiling)
    return out, upper_tokens * input_rate + MAX_OUTPUT * output_rate


def sse(completion):
    choice = completion["choices"][0]
    message = choice["message"]
    delta = {"role": "assistant"}
    for key in ("content", "reasoning", "reasoning_details", "tool_calls"):
        if message.get(key) is not None:
            delta[key] = message[key]
    if "tool_calls" in delta:
        delta["tool_calls"] = [
            {"index": i, **t} for i, t in enumerate(delta["tool_calls"])
        ]
    base = {
        "id": completion.get("id", "broker"),
        "object": "chat.completion.chunk",
        "created": completion.get("created", int(time.time())),
        "model": completion.get("model") or MODEL,
    }
    chunks = [
        {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
        {
            **base,
            "choices": [
                {
                    "index": 0,
                    "delta": {},
                    "finish_reason": choice.get("finish_reason", "stop"),
                }
            ],
            "usage": completion.get("usage", {}),
        },
    ]
    return (
        "".join("data: " + json.dumps(c) + "\n\n" for c in chunks).encode()
        + b"data: [DONE]\n\n"
    )


def serve(config, *, address=("0.0.0.0", 8080), shared_budget=None):
    trials = {f"Bearer {secret}": name for name, secret in config.get("trial_tokens", {}).items()}
    trial_efforts = config.get("trial_reasoning_efforts", {})
    trial_caps = config.get("trial_caps", {})
    if trial_caps and set(trial_caps) != set(trials.values()):
        raise ValueError("Independent budgets must cover all authorized trials")
    if set(trial_efforts) - set(trials.values()) or any(
            effort not in REASONING_EFFORTS for effort in trial_efforts.values()):
        raise ValueError("Invalid trial reasoning configuration")
    # Each batch shares one dollar cap. Scale the request safety ceiling with
    # declared trials so a larger cohort does not inherit a pilot-sized limit.
    request_limit = max(1024, 64 * len(trials)) if trials else 512
    budget = shared_budget or Budget(config["cap"], config.get("prior", 0), config.get("prior_held", 0),
                    stop_on_uncertain=config.get("stop_on_uncertain", False),
                    request_limit=config.get('request_limit', request_limit),
                    authorized_cap=config.get('authorized_cap', 10), trial_caps=trial_caps)
    if float(budget.cap) != float(config['cap']):
        raise ValueError('Shared budget cap must match the gateway configuration')
    budget.per_trial_limit = config.get('per_trial_limit')
    budget.trial_limits = config.get('trial_request_limits', {})
    token = config["token"]
    key = config.get("key")
    mock = config.get("mock", False)
    mock_image = config.get("mock_image", False)
    log = Path(config.get("ledger", "/logs/ledger.json"))
    log.parent.mkdir(parents=True, exist_ok=True)
    persist_lock = threading.Lock()

    def persist():
        with persist_lock:
            temp = log.with_suffix(".tmp")
            temp.write_text(json.dumps(budget.snapshot(), indent=2) + "\n")
            temp.replace(log)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, data, kind="application/json"):
            if not isinstance(data, bytes):
                data = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_GET(self):
            if self.path == "/health":
                self.reply(200, {"ready": True, "mock": mock, "trial_reasoning": True})
            else:
                self.reply(404, {})

        def do_POST(self):
            if self.path not in ("/v1/chat/completions", "/chat/completions"):
                self.reply(404, {})
                return
            authorization = self.headers.get("Authorization", "")
            trial = trials.get(authorization)
            if (trials and trial is None) or (not trials and not hmac.compare_digest(authorization, "Bearer " + token)):
                self.reply(401, {"error": {"message": "Unauthorized gateway"}})
                return
            reserved = None
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= MAX_BYTES:
                    raise ValueError("Invalid body length")
                body = json.loads(self.rfile.read(length))
                if prepare := config.get("prepare_request"):
                    body = prepare(body, trial)
                effort = trial_efforts.get(trial, 'medium')
                out, reserved = normalize(body, routing=config.get('routing', 'flex-only'),
                                          reasoning_effort=effort,
                                          max_messages=config.get('max_messages', 250),
                                          input_token_ceiling=config.get('input_token_ceiling'),
                                          trial_route=config.get('trial_routes', {}).get(trial))
                number = budget.reserve(reserved, trial=trial,
                                        wait_seconds=config.get('reservation_wait_seconds', 600) if trials else 0)
            except (ValueError, TypeError, KeyError) as exc:
                budget.reject(trial, str(exc), reserved)
                persist()
                self.reply(400, {"error": {"message": str(exc)}})
                return
            persist()  # Durable reservation exists before external request.
            if observe := config.get("observe_request"):
                observe(trial, number, body)
            started = time.monotonic()
            usage = {}
            meta = {}
            try:
                if mock:
                    called = any(m.get("role") == "tool" for m in out["messages"])
                    images = sum(
                        i.get("type") == "image_url"
                        for m in out["messages"]
                        if isinstance(m.get("content"), list)
                        for i in m["content"]
                    )
                    if not out.get("tools"):
                        message = {"role": "assistant", "content": "Mock title"}
                    elif called:
                        message = {
                            "role": "assistant",
                            "content": (
                                (
                                    "Mock image transport verified."
                                    if images
                                    else "Mock image missing."
                                )
                                if mock_image
                                else "Mock transport verified."
                            ),
                        }
                    else:
                        name = "read" if mock_image else "bash"
                        arguments = (
                            {"filePath": "/app/logo.png"}
                            if mock_image
                            else {
                                "command": "printf mock-ok",
                                "description": "Check mock transport",
                            }
                        )
                        if any(tool["function"]["name"] == "search_tools" for tool in out["tools"]):
                            name = "search_tools"
                            arguments = {"query": "find Gmail message", "top_k": 2}
                        message = {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "mock_tool",
                                    "type": "function",
                                    "function": {
                                        "name": name,
                                        "arguments": json.dumps(arguments),
                                    },
                                }
                            ],
                        }
                    result = {
                        "id": "mock-" + str(number),
                        "created": int(time.time()),
                        "object": "chat.completion",
                        "model": MODEL,
                        "choices": [
                            {
                                "index": 0,
                                "message": message,
                                "finish_reason": "stop" if called else "tool_calls",
                            }
                        ],
                        "usage": {
                            "prompt_tokens": 100,
                            "completion_tokens": 20,
                            "total_tokens": 120,
                            "cost": 0,
                        },
                    }
                else:
                    for attempt in range(2):
                        archive = config.get("archive")
                        def record_wire(kind, data, **metrics):
                            if archive:
                                archive.body(trial, number, attempt, kind, data, **metrics)
                        result = _request_completion(out, key, record_wire if archive else None)
                        failed = any(choice.get('error') or choice.get('finish_reason') == 'error'
                                     for choice in result.get('choices', []))
                        if not failed:
                            break
                        budget.settle(number, reserved, result.get('usage', {}), {
                            'status': 'provider-error', 'generation_id': result.get('id'),
                            'provider': result.get('provider'), 'response_model': result.get('model'),
                            'provider_route': dict(out['provider']),
                            'reasoning_effort': effort, 'elapsed_seconds': time.monotonic() - started,
                        })
                        number = None
                        persist()
                        cost = (result.get('usage') or {}).get('cost')
                        known_charge = type(cost) in (int, float) and math.isfinite(cost) and cost >= 0
                        if attempt or not known_charge or config.get('routing') != 'flex-first':
                            self.reply(502, {'error': {'message': 'Provider completion failed'}})
                            return
                        # A partial completion has never reached the agent. A known
                        # charge can be settled before one separately reserved retry.
                        # Unknown charges keep their reservation and stop this trial.
                        out['provider'] = {**out['provider'],
                                           'order': ['openai'],
                                           'only': [p for p in out['provider']['only'] if p != 'openai/flex']}
                        number = budget.reserve(reserved, trial=trial,
                                                wait_seconds=config.get('reservation_wait_seconds', 600) if trials else 0)
                        persist()
                        started = time.monotonic()
                usage = result.get("usage", {})
                meta = {
                    "generation_id": result.get("id"),
                    "provider": result.get("provider"),
                    "response_model": result.get("model"),
                    "provider_route": dict(out['provider']),
                    "reasoning_effort": effort,
                    "status": "completed",
                    "finish_reason": result["choices"][0].get("finish_reason"),
                    "native_finish_reason": result["choices"][0].get("native_finish_reason"),
                    "inline_images": sum(
                        i.get("type") == "image_url"
                        for m in out["messages"]
                        if isinstance(m.get("content"), list)
                        for i in m["content"]
                    ),
                }
                payload = sse(result) if body.get("stream") else json.dumps(result).encode()
            except Exception as exc:
                if number is None:
                    self.reply(400, {'error': {'message': 'Fallback request was not admitted. ' + str(exc)}})
                    return
                budget.settle(
                    number,
                    reserved,
                    {},
                    {
                        "status": "uncertain",
                        "reasoning_effort": effort,
                        "error_type": type(exc).__name__,
                        "upstream_http_status": exc.code if isinstance(exc, urllib.error.HTTPError) else None,
                        "elapsed_seconds": time.monotonic() - started,
                    },
                )
                persist()
                stopped = budget.halted or trial in budget.halted_trials
                self.reply(
                    400 if stopped else 502,
                    {
                        "error": {
                            "message": ("Gateway request failed; pilot halted; reservation retained"
                                        if stopped else
                                        "Gateway request failed; reservation retained; no gateway retry")
                        }
                    },
                )
            else:
                budget.settle(number, reserved, usage, {**meta, "elapsed_seconds": time.monotonic() - started})
                persist()
                self.reply(200, payload, "text/event-stream" if body.get("stream") else "application/json")

    persist()
    ThreadingHTTPServer(address, Handler).serve_forever()


if __name__ == "__main__":
    config = json.loads(sys.stdin.readline())
    serve(config)
