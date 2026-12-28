"""Small deterministic fork interface. Kernels get a private state and a named shock tape."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Callable, Iterable, Mapping


def canonical(obj: Any) -> str:
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )


def digest(obj: Any) -> str:
    return sha256(canonical(obj).encode()).hexdigest()


def integer(value, name, lo=0, hi=2**63 - 1):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f"{name} must be an integer from {lo} to {hi}")
    return value


@dataclass(frozen=True)
class Checkpoint:
    """A content-addressed JSON snapshot. Each thaw is a fresh object."""

    payload: str
    id: str

    @classmethod
    def freeze(cls, state: Mapping) -> Checkpoint:
        if not isinstance(state, Mapping):
            raise TypeError("checkpoint must be a mapping")
        data = canonical(state)
        if canonical(json.loads(data)) != data:
            raise ValueError("ambiguous JSON keys")
        return cls(data, digest(state))

    def __post_init__(self):
        if sha256(self.payload.encode()).hexdigest() != self.id:
            raise ValueError("checkpoint digest mismatch")
        data = json.loads(self.payload)
        if not isinstance(data, dict) or canonical(data) != self.payload:
            raise ValueError("expected canonical JSON object")

    def thaw(self) -> dict:
        return json.loads(self.payload)


@dataclass(frozen=True)
class Tape:
    """Randomness addressed by trial and event, independent of action and call order."""

    seed: int
    trial: int = 0

    def __post_init__(self):
        integer(self.seed, "seed")
        integer(self.trial, "trial")

    def uniform(self, *address) -> float:
        if not address:
            raise ValueError("give this shock an event name")
        bits = int(digest([self.seed, self.trial, address])[:13], 16)
        return (bits + 0.5) / 2**52

    def normal(self, *address) -> float:
        radius = math.sqrt(-2 * math.log(self.uniform("radius", *address)))
        return radius * math.cos(math.tau * self.uniform("angle", *address))

    def index(self, n, *address):
        return int(self.uniform(*address) * integer(n, "population", 1, 2**31))


def fork(
    checkpoint: Checkpoint,
    actions: Mapping[str, Any],
    kernel: Callable[[dict, Any, Tape], Any],
    *,
    seed: int,
    draws: int,
    budget: int = 100_000,
) -> dict:
    """Run one kernel call per action and trial. The cap is checked before any call."""
    integer(draws, "draws", 1)
    integer(budget, "call budget", 1)
    integer(seed, "seed")
    if not actions or any(type(a) is not str or not a for a in actions):
        raise ValueError("supply named actions")
    if draws * len(actions) > budget:
        raise ValueError("kernel call budget exceeded")
    encoded = {k: canonical(v) for k, v in actions.items()}
    branches = {}
    for name, action in encoded.items():
        branches[name] = [
            kernel(checkpoint.thaw(), json.loads(action), Tape(seed, t)) for t in range(draws)
        ]
    result = {
        "checkpoint": checkpoint.id,
        "seed": seed,
        "draws": draws,
        "calls": draws * len(actions),
        "actions": json.loads(canonical(actions)),
        "branches": branches,
    }
    return {**result, "id": digest(result)}


def quantile(values: Iterable[float], p: float) -> float:
    """Inverse empirical CDF, with the minimum at zero."""
    series = sorted(values)
    if not series or not 0 <= p <= 1:
        raise ValueError("need a non-empty sample and a probability")
    return series[max(0, math.ceil(len(series) * p) - 1)]
