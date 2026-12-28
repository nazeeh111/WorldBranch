"""Optional single-call local forecasts. Nothing here can update the original or see its outcome."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
from dataclasses import asdict, dataclass
from http.client import HTTPConnection
from pathlib import Path
from statistics import median
from typing import Protocol

from .decision import verify
from .engine import Checkpoint, canonical, digest, integer
from .world import Contract


@dataclass(frozen=True)
class Budget:
    calls: int = 1
    prompt_bytes: int = 1536
    output_tokens: int = 8
    timeout: int = 600

    def __post_init__(self):
        for key, value, ceiling in [
            ("calls", self.calls, 10000),
            ("prompt_bytes", self.prompt_bytes, 32768),
            ("output_tokens", self.output_tokens, 512),
            ("timeout", self.timeout, 3600),
        ]:
            integer(value, key, 1, ceiling)


class Provider(Protocol):
    name: str

    def estimate(self, prompt: str, budget: Budget) -> tuple[int, dict]: ...


def brief(snapshot: Checkpoint):
    data = verify(snapshot)
    support = " ".join(str(round(x["local"])) for x in data["scenarios"])
    role = "Estimate the next report's residence count for the same week."
    return (
        f"{role} State {data['state']}. Initial claims by liable state {data['advance']}. "
        f"Local scenarios {support}. Additional net modeled records {data['net']:+.2f}. "
        "Return one nonnegative integer, no explanation. /no_think"
    )


def shifted(values, count, contract):
    """Common uncertainty wrapper for point models. Retain the local spread, truncate at zero."""
    center = median(values)
    return contract.forecast([max(0, x - center + count) for x in values])


class Session:
    """A single caller's allowance. Failed or invalid calls count too. No retries."""

    def __init__(self, provider: Provider, budget=Budget()):
        self.provider = provider
        self.budget = budget
        self.used = 0

    def request(self, snapshot: Checkpoint):
        prompt = brief(snapshot)
        prompt_size = len(prompt.encode("utf8"))
        if prompt_size > self.budget.prompt_bytes:
            raise ValueError("prompt exceeds byte allowance")
        if self.used >= self.budget.calls:
            raise ValueError("provider allowance exhausted")
        self.used += 1
        start = time.monotonic()
        count, usage = self.provider.estimate(prompt, self.budget)
        elapsed = time.monotonic() - start
        if elapsed > self.budget.timeout:
            raise TimeoutError("provider exceeded time budget")
        integer(count, "estimate", 0, 10**8)
        if "output_tokens" in usage:
            integer(usage["output_tokens"], "tokens", 0, self.budget.output_tokens)
        data = snapshot.thaw()
        forecast = shifted(
            [s["local"] for s in data["scenarios"]], count, Contract(**data["terms"])
        )
        return {
            "label": "Alternative model estimate · uncalibrated",
            "original_id": snapshot.id,
            "provider": self.provider.name,
            "prompt_digest": digest(prompt),
            "bytes": prompt_size,
            "call": self.used,
            "budget": asdict(self.budget),
            "elapsed_seconds": round(elapsed, 4),
            "point": count,
            "forecast": forecast,
            "usage": usage,
        }


class Ollama:
    """Opt-in connection to an existing local generate endpoint. No fallback or model pulls."""

    def __init__(self, model, port=11434):
        if (
            not re.fullmatch(r"[a-zA-Z0-9_-]+(?:[.:/-][a-zA-Z0-9_-]+)*", model)
            or "cloud" in model.lower()
        ):
            raise ValueError("give a local model name")
        self.model = model
        self.port = integer(port, "port", 1, 65535)
        self.name = "ollama/" + model

    def estimate(self, prompt, budget):
        client = HTTPConnection("127.0.0.1", self.port, timeout=budget.timeout)
        payload = {
            "stream": False,
            "model": self.model,
            "prompt": prompt,
            "think": False,
            "options": {"temperature": 0, "seed": 43, "num_predict": budget.output_tokens},
        }
        try:
            client.request(
                "POST", "/api/generate", canonical(payload), {"Content-Type": "application/json"}
            )
            response = client.getresponse()
            if response.status != 200:
                raise ValueError(f"local model returned HTTP {response.status}")
            data = json.loads(response.read(65536))
            if not data.get("done") or not re.fullmatch(r"[0-9]{1,8}", data["response"].strip()):
                raise ValueError("expected an integer response")
            return int(data["response"]), {
                "output_tokens": data["eval_count"],
                "prompt_tokens": data.get("prompt_eval_count"),
            }
        finally:
            client.close()


class QwenGGUF:
    """Qwen3 chat format via llama.cpp CLI. The caller supplies a trusted binary and local GGUF."""

    name = "llama.cpp/qwen3"

    def __init__(self, binary, weights):
        self.binary = str(Path(binary).resolve(strict=True))
        self.weights = str(Path(weights).resolve(strict=True))
        with open(self.weights, "rb") as f:
            self.sha = hashlib.file_digest(f, "sha256").hexdigest()

    def estimate(self, prompt, budget):
        message = (
            "<|im_start|>user\n"
            + prompt
            + "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
        )
        argv = [
            self.binary,
            "-m",
            self.weights,
            "--no-conversation",
            "--no-display-prompt",
            "--no-warmup",
            "--device",
            "none",
            "--threads",
            "1",
            "--threads-batch",
            "1",
            "-ngl",
            "0",
            "-c",
            "1024",
            "--temp",
            "0",
            "--seed",
            "43",
            "-p",
            message,
            "--grammar",
            "root ::= [0-9] [0-9]? [0-9]? [0-9]? [0-9]? [0-9]?",
            "-n",
            str(budget.output_tokens),
        ]
        try:
            result = subprocess.run(
                argv,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=True,
                timeout=budget.timeout,
            )
        except subprocess.TimeoutExpired as e:
            raise TimeoutError("local model timed out") from e
        except subprocess.CalledProcessError as e:
            raise ValueError(f"local model exited {e.returncode}") from e
        match = re.fullmatch(r"\s*(\d{1,6})\s*\[end of text\]\s*", result.stdout)
        if not match:
            raise ValueError("model did not complete an integer")
        usage = {"weights_sha256": self.sha, "greedy": True}
        for name, expression in [
            ("prompt_tokens", r"prompt eval time.*?/\s*(\d+) tokens"),
            ("decode_steps", r"(?m)^.*?:\s+eval time.*?/\s*(\d+) runs"),
        ]:
            found = re.search(expression, result.stderr)
            if found:
                usage[name] = int(found[1])
        return int(match[1]), usage
