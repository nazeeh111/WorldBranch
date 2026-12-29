"""Meter new requests before dispatch, preserving private raw bytes for verification."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from pathlib import Path

from research.native_cases import CASES, PROFILES

MODEL = "qwen3:0.6b"
MODEL_DIGEST = "6f76d4346c34ba89df6e137fb661b4bb4daf322c1151b6ef0dfda981070a851f"
CASES_DIGEST = "0c73ac3f33aa8763bfb98ae632f29ac87f244bedb9b01cc93b2a3aacbf586f7a"
CAPS = (128, 128, 16)
LIMIT = 32768
MAX_REQUESTS = 168
ENDPOINT = "/v1/chat/completions"
FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "filings",
        "strict": True,
        "schema": {"type": "integer", "minimum": 0, "maximum": 99999999},
    },
}


def encode(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def cases():
    data = CASES.read_bytes()
    if sha(data) != CASES_DIGEST:
        raise ValueError("The public case set changed")
    return [json.loads(line) for line in data.splitlines()]


def append(path, record):
    with path.open("ab") as f:
        f.write(encode(record) + b"\n")
        f.flush()
        os.fsync(f.fileno())


def lines(path):
    return [json.loads(t) for t in path.read_bytes().splitlines()] if path.exists() else []


def local(path, body=None):
    """One fixed host. No redirects or inherited proxy configuration."""
    with closing(HTTPConnection("127.0.0.1", 11434, timeout=550)) as client:
        client.request(
            "GET" if body is None else "POST", path, body, {"Content-Type": "application/json"}
        )
        response = client.getresponse()
        raw = response.read(131073)
        if len(raw) > 131072:
            raise ValueError("Unexpected model reply length")
        return response.status, raw


def check_host():
    status, raw = local("/api/tags")
    exact = [m["digest"] for m in json.loads(raw)["models"] if m["name"] == MODEL]
    if status != 200 or exact != [MODEL_DIGEST]:
        raise ValueError("Install the specified local model first")
    status, raw = local("/api/version")
    if status != 200 or json.loads(raw)["version"] != "0.40.22":
        raise ValueError("Expected Ollama 0.40.22")


def request(payload, cap, numeric):
    if payload.get("model") != MODEL or payload.get("stream") or payload.get("n", 1) != 1:
        raise ValueError("Expected one local completion")
    messages = payload["messages"]
    if not isinstance(messages, list) or not 1 <= len(messages) <= 28:
        raise ValueError("Unexpected message count")
    for message in messages:
        if message["role"] not in ("user", "assistant", "system", "tool") or not isinstance(
            message.get("content") or "", str
        ):
            raise ValueError("Invalid message")
    data = {k: v for k, v in payload.items() if v is not None and k != "max_completion_tokens"}
    data.update(max_tokens=cap, seed=43, temperature=0, stream=False, reasoning_effort="none")
    if numeric:
        if data.get("tools"):
            raise ValueError("A forecast must not invoke tools")
        data["response_format"] = FORMAT
    return data


def direct(question, stage):
    return request(
        {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": PROFILES[stage]},
                {"role": "user", "content": question},
            ],
        },
        CAPS[stage],
        True,
    )


def classify(raw):
    """Reject free text, partial integers and missing or contradictory responses."""
    result = json.loads(raw)
    if len(result["choices"]) != 1 or result["object"] != "chat.completion":
        raise ValueError("Expected a single assistant response")
    choice = result["choices"][0]
    text = choice["message"].get("content") or ""
    reason = choice["finish_reason"]
    answer = None
    if (
        reason == "stop"
        and not choice["message"].get("tool_calls")
        and re.fullmatch(r"[0-9]{1,8}", text.strip())
    ):
        answer = int(text.strip())
    usage = result.get("usage") or {}
    return (
        answer,
        reason if reason in {"stop", "length", "tool_calls", "content_filter"} else "other",
        usage,
    )


class Budget:
    """Only this class calls the model. A request is durably charged before forwarding."""

    def __init__(self, root: Path, case_id):
        self.ledger = root / "charges.jsonl"
        self.path = root / case_id
        self.path.mkdir(exist_ok=False)
        self.direct = []
        self.native = []
        self.control = []

    def call(self, phase, request):
        calls = (
            self.direct
            if phase == "direct"
            else self.control
            if phase == "control"
            else self.native
        )
        slot = len(calls)
        cap = 16 if phase == "control" else CAPS[min(slot, 2)]
        total = len(lines(self.ledger))
        body = encode(request)
        if (
            slot >= (1 if phase == "control" else 3)
            or total >= MAX_REQUESTS
            or len(body) > LIMIT
            or request["max_tokens"] != cap
            or request.get("model") != MODEL
        ):
            raise ValueError("Exceeded study allowance")
        name = f"{phase}-{slot + 1}"
        record = {
            "phase": phase,
            "answer": None,
            "input_tokens": None,
            "output_tokens": None,
            "max_tokens": cap,
            "body_bytes": len(body),
            "request_sha256": sha(body),
            "messages_sha256": sha(encode(request["messages"])),
            "response_sha256": None,
            "reason": "failed",
            "seconds": None,
        }
        (self.path / (name + ".request")).write_bytes(body)
        append(
            self.ledger,
            {
                "case": self.path.name,
                "slot": name,
                "request": record["request_sha256"],
                "number": total + 1,
            },
        )
        calls.append(record)
        start = time.monotonic()
        try:
            status, raw = local(ENDPOINT, body)
            record["response_sha256"] = sha(raw)
            (self.path / (name + ".response")).write_bytes(raw)
            if status != 200:
                record["reason"] = "http_error"
                raise ValueError("Local inference failed")
            answer, reason, usage = classify(raw)
            record["reason"] = reason
            for key, name in (
                ("input_tokens", "prompt_tokens"),
                ("output_tokens", "completion_tokens"),
            ):
                n = usage.get(name)
                if type(n) is int and n >= 0:
                    record[key] = n
            if record["output_tokens"] is None or record["output_tokens"] > cap:
                record["reason"] = "usage_error"
                raise ValueError("Cannot verify generation cap")
            if phase != "action":
                record["answer"] = answer
            return raw
        except (OSError, HTTPException) as exc:
            record["reason"] = "transport_error"
            raise ValueError("Model endpoint unavailable") from exc
        finally:
            record["seconds"] = round(time.monotonic() - start, 4)
            append(self.path / "meter.jsonl", record)
