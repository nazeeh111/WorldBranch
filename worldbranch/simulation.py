"""Run a trusted, deterministic Python step function on branching timelines.

A step mutates its private JSON state and returns a small observation dictionary.
Keep all memory between ticks in state. Use Tick for randomness and change the
model name when the step semantics change. No source code is read from a snapshot.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from time import perf_counter_ns
from typing import Any

from .engine import Checkpoint, Tape, canonical, digest, integer

_SCHEMA = "worldbranch.simulation/1"


def _encode(value):
    """Serialize once for replay and the same content ID as engine.digest."""
    payload = canonical(value)
    return payload, sha256(payload.encode()).hexdigest()


def _label(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"give {name} a nonempty name")
    return value


@dataclass(frozen=True)
class Tick:
    """One-based time. A draw is shared by all policies using the same address."""

    tick: int
    tape: Tape

    def __post_init__(self):
        integer(self.tick, "tick", 1)

    def _address(self, actor, event):
        return self.tick, _label(actor, "actor"), _label(event, "event")

    def uniform(self, actor: str, event: str) -> float:
        return self.tape.uniform(*self._address(actor, event))

    def normal(self, actor: str, event: str) -> float:
        return self.tape.normal(*self._address(actor, event))

    def index(self, n: int, actor: str, event: str) -> int:
        return self.tape.index(n, *self._address(actor, event))


@dataclass(frozen=True)
class Run:
    """A resumable checkpoint and the events since the last checkpoint."""

    checkpoint: Checkpoint
    _events: tuple[str, ...] = field(repr=False)
    elapsed_ns: int = field(compare=False, repr=False)

    @property
    def id(self) -> str:
        """Includes the entire path, independent of how the run was segmented."""
        return self.checkpoint.id

    @property
    def state(self) -> dict:
        return self.checkpoint.thaw()["state"]

    @property
    def events(self) -> tuple[dict, ...]:
        return tuple(map(json.loads, self._events))

    @property
    def calls(self) -> int:
        return len(self._events)


@dataclass(frozen=True)
class Split:
    """Paired runs of one trial. Only suffix calls are charged to this split."""

    checkpoint: Checkpoint
    baseline: str
    _runs: tuple[tuple[str, Run], ...] = field(repr=False)
    elapsed_ns: int = field(compare=False, repr=False)

    @property
    def branches(self) -> dict[str, Run]:
        return dict(self._runs)

    @property
    def id(self) -> str:
        """Identify the paired comparison, excluding elapsed times."""
        return digest(
            {
                "checkpoint": self.checkpoint.id,
                "baseline": self.baseline,
                "branches": {name: run.id for name, run in self._runs},
            }
        )

    @property
    def calls(self) -> int:
        return sum(run.calls for _, run in self._runs)

    @property
    def saved_calls(self) -> int:
        """Step calls avoided compared with replaying the prefix for every action."""
        return self.checkpoint.thaw()["tick"] * (len(self._runs) - 1)

    @property
    def first_divergence(self) -> dict[str, int | None]:
        """First tick whose state or observation differs from the baseline."""
        reference = self.branches[self.baseline]._events
        first = self.checkpoint.thaw()["tick"] + 1

        def divergence(run):
            pairs = zip(reference, run._events, strict=True)
            return next((tick for tick, (a, b) in enumerate(pairs, first) if a != b), None)

        return {name: divergence(run) for name, run in self._runs}


@dataclass(frozen=True)
class Simulation:
    """Run a step(state, action, clock) callback on private copies of JSON inputs.

    Each tick receives a fresh action. The call budget covers all branches and
    is checked before the first step. The history limit covers the total encoded
    events per invocation and is checked as observations arrive. Neither limit
    constrains the work inside a trusted callback.
    """

    step: Callable[[dict, Any, Tick], dict]
    model: str
    history_bytes: int = 16 * 1024 * 1024

    def __post_init__(self):
        if not callable(self.step):
            raise TypeError("step must be callable")
        _label(self.model, "model")
        integer(self.history_bytes, "history byte budget", 1)

    def start(self, state: dict, *, seed: int, trial: int = 0) -> Checkpoint:
        """Freeze the initial world and its random stream at tick zero."""
        if not isinstance(state, dict):
            raise TypeError("state must be a dictionary")
        tape = Tape(seed, trial)
        return Checkpoint.freeze(
            {
                "schema": _SCHEMA,
                "model": self.model,
                "seed": tape.seed,
                "trial": tape.trial,
                "tick": 0,
                "state": state,
                "history": None,
            }
        )

    def _resume(self, checkpoint):
        if not isinstance(checkpoint, Checkpoint):
            raise TypeError("start a simulation to obtain a checkpoint")
        data = checkpoint.thaw()
        if (
            set(data) != {"schema", "model", "seed", "trial", "tick", "state", "history"}
            or data["schema"] != _SCHEMA
            or data["model"] != self.model
            or not isinstance(data["state"], dict)
        ):
            raise ValueError("expected a checkpoint from the same simulation model")
        tape = Tape(data["seed"], data["trial"])
        start = integer(data["tick"], "tick")
        history = data["history"]
        if start == 0:
            valid = history is None
        else:
            valid = (
                isinstance(history, str)
                and len(history) == 64
                and all(c in "0123456789abcdef" for c in history)
            )
        if not valid:
            raise ValueError("invalid checkpoint history")
        return start, tape

    def run(self, checkpoint: Checkpoint, action=None, *, steps: int, budget=100_000) -> Run:
        """Advance a new or resumed timeline by exactly steps ticks."""
        return self.fork(checkpoint, {"run": action}, steps=steps, budget=budget).branches["run"]

    def fork(
        self,
        checkpoint: Checkpoint,
        actions: Mapping[str, Any],
        *,
        steps: int,
        baseline: str | None = None,
        budget=100_000,
    ) -> Split:
        """Advance each action from the same checkpoint. Default baseline sorts first."""
        started = perf_counter_ns()
        integer(steps, "steps", 1)
        integer(budget, "step budget", 1)
        if not isinstance(actions, Mapping) or not actions:
            raise ValueError("supply named actions")
        if steps * len(actions) > budget:
            raise ValueError("step budget exceeded")
        encoded = {_label(k, "action"): _encode(v) for k, v in actions.items()}
        if baseline is None:
            baseline = min(encoded)
        if baseline not in encoded:
            raise ValueError("choose a baseline from the named actions")
        start, tape = self._resume(checkpoint)
        stop = integer(start + steps, "last tick")
        remaining = self.history_bytes
        runs = []
        for name in sorted(encoded):
            begin = perf_counter_ns()
            current = checkpoint
            events = []
            policy, action_id = encoded[name]
            for tick in range(start + 1, stop + 1):
                # Freeze and thaw at every boundary, including in an uninterrupted
                # run. This preserves JSON semantics and isolates retained references.
                frame = current.thaw()
                state = frame["state"]
                observation = self.step(state, json.loads(policy), Tick(tick, tape))
                if not isinstance(observation, dict):
                    raise TypeError("step must return an observation dictionary")
                event = canonical(
                    {"tick": tick, "observation": observation, "state_id": digest(state)}
                )
                remaining -= len(event.encode())
                if remaining < 0:
                    raise ValueError("event history byte budget exceeded")
                events.append(event)
                frame.update(tick=tick, history=digest([current.id, action_id, event]))
                current = Checkpoint(*_encode(frame))
            runs.append((name, Run(current, tuple(events), perf_counter_ns() - begin)))
        return Split(checkpoint, baseline, tuple(runs), perf_counter_ns() - started)
