"""Trace one post through the two refreshes and the exact messages received by the model."""

from __future__ import annotations

import ast
import copy
import json
import sqlite3
from collections import Counter
from contextlib import closing

from .feed import brief
from .protocol import encode, sha

# Release only known enums, never tool arguments or model prose.
ACTIONS = {
    "sign_up",
    "refresh",
    "like_post",
    "dislike_post",
    "create_post",
    "create_comment",
    "like_comment",
    "dislike_comment",
    "search_posts",
    "search_user",
    "trend",
    "do_nothing",
    "follow",
    "mute",
    "interview",
}


def load_trace(path):
    with closing(
        sqlite3.connect((path / "reddit_simulation.db").as_uri() + "?mode=ro", uri=True)
    ) as db:
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise ValueError("Invalid SQLite database")
        return [
            (who, act, json.loads(info or "{}"))
            for who, act, info in db.execute("SELECT user_id,action,info FROM trace ORDER BY rowid")
        ]


def without_vote(rows, final, seed):
    """Return an exact one-byte intervention or None. Never infer an unobserved vote."""
    start = [
        data["post_id"]
        for who, act, data in rows
        if (who, act) == (1, "create_post") and data.get("content") == seed
    ]
    views = [(i, who, d["posts"]) for i, (who, act, d) in enumerate(rows) if act == "refresh"]
    if len(start) != 1 or [v[1] for v in views] != [0, 1]:
        return None
    pid = start[0]
    left, right = views

    def seed_index(items):
        found = [
            i
            for i, p in enumerate(items)
            if (p.get("post_id"), p.get("user_id"), p.get("content")) == (pid, 1, seed)
        ]
        return found[0] if len(found) == 1 else None

    i, j = seed_index(left[2]), seed_index(right[2])
    if i is None or j is None or left[2][i].get("score") != 0 or right[2][j].get("score") != 1:
        return None
    votes = [
        (who, act)
        for who, act, n in rows[left[0] + 1 : right[0]]
        if act in ("like_post", "dislike_post") and n.get("post_id") == pid
    ]
    if votes != [(0, "like_post")]:
        return None
    before = json.dumps(right[2], indent=4)
    new = copy.deepcopy(right[2])
    new[j]["score"] = 0
    after = json.dumps(new, indent=4)
    altered = copy.deepcopy(final)
    messages = altered["messages"]
    eligible = [m for m in messages[:-1] if m["role"] == "user" and before in m["content"]]
    if len(eligible) != 1 or eligible[0]["content"].count(before) != 1:
        return None
    eligible[0]["content"] = eligible[0]["content"].replace(before, after)
    old, edited = encode(final), encode(altered)
    if len(old) != len(edited) or [(a, b) for a, b in zip(old, edited) if a != b] != [(49, 48)]:
        raise ValueError("Vote control changed other data")
    return altered


def confirm(case, budget, receipt):
    folder = budget.path
    path = folder / "feed"
    checks = receipt["checks"]
    checks["stopped"] = json.loads((path / "env_status.json").read_text())["status"] == "stopped"
    rows = load_trace(path)
    receipt["actions"] = dict(Counter(a if a in ACTIONS else "other" for _, a, _ in rows))
    q = case["question"]
    ip = json.loads((path / "ipc_responses/interview.json").read_text())
    body = json.loads((folder / "interview-3.response").read_bytes())
    reply = body["choices"][0]["message"]["content"]
    interview = [r for r in rows if r[1] == "interview"]
    checks["sqlite"] = (
        ip["status"] == "completed"
        and ip["result"]["response"] == reply
        and len(interview) == 1
        and interview[0][0] == 1
        and interview[0][2]["prompt"] == q
        and interview[0][2]["response"] == reply
        and [(who, a) for who, a, _ in rows[:3]]
        == [(0, "sign_up"), (1, "sign_up"), (1, "create_post")]
        and rows[2][2]["content"] == brief(case)
    )
    text = (path / "log/social.agent.log").read_text(encoding="utf-8")
    hits = [line.split("Agent 1: ", 1)[1] for line in text.splitlines() if "Agent 1: [" in line]
    if len(hits) != 1 or len(hits[0]) > 65536:
        raise ValueError("Missing or ambiguous interview log")
    messages = ast.literal_eval(hits[0])
    final = json.loads((folder / "interview-3.request").read_bytes())
    calls = budget.native
    checks["wire"] = (
        [c["phase"] for c in calls] == ["action", "action", "interview"]
        and sha(encode(final)) == calls[-1]["request_sha256"]
        and sha(encode(messages)) == calls[-1]["messages_sha256"]
        and messages[-1] == {"role": "user", "content": q}
        and final["messages"] == messages
    )
    if not all(checks[k] for k in ("sqlite", "wire", "stopped")):
        raise ValueError("Native receipt failed verification")
    return without_vote(rows, final, brief(case))
