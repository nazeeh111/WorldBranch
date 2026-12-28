"""Run a pinned, restricted MiroFish + OASIS interview experiment locally.

This adapter loads named definitions from externally supplied pristine sources only.
OASIS interprets two interviews, an intervening post and a search on its own tables.
We provide the two profiles, fixed topology, model I/O, selection schedule and memory.
No graph extraction service, feed ranking or MiroFish report generator participates.
"""

from __future__ import annotations

import ast
import asyncio
import contextlib
import io
import json
import logging
import os
import random
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace as Box

MIRO = "7657031ac01184afe2cb220f5ee3545573b5e843"
OASIS = "e97a1d83761605a24a7dc91fa4d4e9defffa7e23"
PINS = {
    "miro/backend/scripts/run_twitter_simulation.py": "cd766f1a55b5cec48a776ce5bb7b072dcfe7a07bd8b0f63f7c1b2b5464b772bf",
    "oasis/oasis/environment/env.py": "5c5a8202f0d5a7b357f37fa4a6876ae7eb145183308eb45f460d6ec60d3190a6",
    "oasis/oasis/environment/env_action.py": "ed9e1ec5f67223f3766e915b00c091311d4a0408c9aa4314fe3bdb5accab6d2c",
    "oasis/oasis/social_agent/agent.py": "1294936b222aca0f74d377fbaca49018e0e6534ea24c2355e8b667b077c0d217",
    "oasis/oasis/social_agent/agent_graph.py": "127864d04e5b4d4d328c065ca399763c61dcdca75b82611591563bc324d62bce",
    "oasis/oasis/social_platform/typing.py": "8ed42049d822e678b43924cc3e8bbccff3d40563583d06a19e72890444e0cc47",
    "oasis/oasis/social_platform/platform.py": "fc8dcb86d6547e03ab7330b28b0815ef7a2688ff23b7b0aaf1aa4441e5ed0541",
    "oasis/oasis/social_platform/platform_utils.py": "3cd0a8d1ff957ead80e8678eafa96255cba09a7be6d249b42b098c866600ee7c",
    "oasis/oasis/clock/clock.py": "cbf5c58ace59707a69f6998090e54512900ad8dc6c05970986b24833acd9e5e5",
    "oasis/oasis/social_platform/schema/post.sql": "c66bc3ad9743f0d1e1b57496284e5f8cd6d6e6ea1846163b721e09ea407ac830",
    "oasis/oasis/social_platform/schema/trace.sql": "8289e97ce9130818a09534f648095fb63e741d36d8aaa45c46baa3f4b9bfa965",
    "oasis/oasis/social_platform/schema/comment.sql": "e1a86726d8cda5031a19ebdd652ce1398dc794d092ab103e30eef61a807e44cf",
}


class Runtime:
    """Supply the narrow dependencies of the original interview path.

    Definitions are never fetched automatically. Never execute text from a world,
    model response or unverified checkout.
    """

    def __init__(self, root):
        sources = {}
        for name, expected in PINS.items():
            data = (Path(root) / name).read_bytes()
            if sha256(data).hexdigest() != expected:
                raise ValueError(f"not the pinned source: {name}")
            sources[Path(name).name] = data.decode()
        self.schema = [sources[k + ".sql"] for k in ("post", "comment", "trace")]
        logger = logging.getLogger("worldbranch.interviews")
        scope = dict(
            __name__=__name__,
            asyncio=asyncio,
            datetime=datetime,
            dataclass=dataclass,
            Enum=Enum,
            os=os,
            json=json,
            sqlite3=sqlite3,
            random=random.Random(1701),
            agent_log=logger,
            env_log=logger,
            BaseMessage=Box(make_user_message=Box),
            IPC_COMMANDS_DIR="ipc_commands",
            IPC_RESPONSES_DIR="ipc_responses",
            ENV_STATUS_FILE="env_status.json",
        )
        classes = {
            "typing.py": {"ActionType": None, "DefaultPlatformType": None, "RecsysType": None},
            "clock.py": {"Clock": None},
            "env_action.py": {"LLMAction": None, "ManualAction": None},
            "platform_utils.py": {"PlatformUtils": None},
            "agent_graph.py": {"AgentGraph": ["get_agent"]},
            "env.py": {"OasisEnv": ["_perform_interview_action", "step"]},
            "agent.py": {"SocialAgent": ["perform_interview"]},
            "platform.py": {"Platform": ["interview", "search_posts", "create_post"]},
            "run_twitter_simulation.py": {
                "CommandType": None,
                "IPCHandler": None,
                "TwitterSimulationRunner": ["_get_active_agents_for_round"],
            },
        }
        for path, needed in classes.items():
            tree = ast.parse(sources[path], filename=path)
            tree.body = [
                node for node in tree.body if isinstance(node, ast.ClassDef) and node.name in needed
            ]
            if len(tree.body) != len(needed):
                raise ValueError(f"incomplete source {path}")
            for node in tree.body:
                methods = needed[node.name]
                if methods is not None:
                    # Constructors for remote models and graph services are out of scope.
                    # Bind the original methods unchanged to local containers.
                    node.bases = []
                    node.body = [m for m in node.body if getattr(m, "name", None) in methods]
                    if len(node.body) != len(methods):
                        raise ValueError(f"missing methods {path}")
            exec(compile(tree, path, "exec"), scope)
        self.api = Box(**scope)

    async def simulate(self, directory, question, profiles, model):
        """Two scheduled reviewers. The second sees the first forecast via a searched post."""
        api = self.api
        graph = api.AgentGraph()
        graph.agent_mappings = {}
        env = api.OasisEnv()
        env.llm_semaphore = asyncio.Semaphore(1)
        env.platform_type = api.DefaultPlatformType.TWITTER
        env.agent_graph = graph
        platform = env.platform = api.Platform()
        platform.recsys_type = api.RecsysType.TWITTER
        platform.sandbox_clock = api.Clock()

        async def no_ranking():
            # Only explicit post search is permitted in this design.
            return None

        platform.update_rec_table = no_ranking

        def make_agent(i, profile):
            actor = api.SocialAgent()
            actor.social_agent_id = i
            actor.system_message = Box(role_name="system", content=profile)
            actor.interview_record = False
            actor.memory = Box(get_context=lambda: ([], 0))

            async def generate(*, openai_messages, num_tokens):
                return Box(output_messages=[Box(content=model(openai_messages))])

            async def send(data, action):
                if action != "interview":
                    raise ValueError(action)
                return await platform.interview(i, data)

            actor._aget_model_response = generate
            actor.env = Box(action=Box(perform_action=send))
            graph.agent_mappings[i] = actor

        for i, profile in enumerate(profiles):
            make_agent(i, profile)
        runner = api.TwitterSimulationRunner()
        runner.config = {
            "time_config": {
                "agents_per_hour_min": 1,
                "agents_per_hour_max": 1,
                "peak_hours": [],
                "off_peak_hours": [],
            },
            "agent_configs": [
                {"agent_id": i, "active_hours": [8 + i], "activity_level": 1.0} for i in range(2)
            ],
        }
        handler = api.IPCHandler(str(directory), env, graph)
        with contextlib.closing(sqlite3.connect(directory / "twitter_simulation.db")) as db:
            for sql in self.schema:
                db.executescript(sql)
            platform.db_cursor = db.cursor()
            platform.pl_utils = api.PlatformUtils(
                db,
                platform.db_cursor,
                datetime.now(),
                platform.sandbox_clock,
                False,
                platform.recsys_type,
            )
            values = []
            for step in range(2):
                [(i, agent)] = runner._get_active_agents_for_round(env, 8 + step, step)
                if i != step:
                    raise ValueError("activation schedule mismatch")
                if step:
                    posts = await platform.search_posts(i, "Peer forecast")
                    if not posts["success"] or len(posts["posts"]) != 1:
                        raise RuntimeError(posts)
                    post = posts["posts"][0]["content"]
                else:
                    post = "Peer forecast unavailable."
                cid = str(step)
                command = {
                    "command_type": "interview",
                    "command_id": cid,
                    "args": {"agent_id": i, "prompt": question + "\n" + post},
                }
                (Path(handler.commands_dir) / (cid + ".json")).write_text(json.dumps(command))
                with contextlib.redirect_stdout(io.StringIO()):
                    await handler.process_commands()
                result = json.loads((Path(handler.responses_dir) / (cid + ".json")).read_text())
                if result["status"] != "completed":
                    raise RuntimeError(result["error"])
                answer = result["result"]["response"]
                if not isinstance(answer, str) or not answer.isdigit():
                    raise ValueError("missing numeric interview")
                values.append(int(answer))
                if step == 0:
                    r = await platform.create_post(i, f"Peer forecast {answer}.")
                    if not r["success"]:
                        raise RuntimeError(r)
            trace = [list(r) for r in db.execute("SELECT user_id,action FROM trace ORDER BY rowid")]
            if trace != [
                [0, "interview"],
                [0, "create_post"],
                [1, "search_posts"],
                [1, "interview"],
            ]:
                raise ValueError(trace)
            return values, trace

    def run(self, question, profiles, model, *, temp=None):
        with tempfile.TemporaryDirectory(dir=temp, ignore_cleanup_errors=True) as directory:
            return asyncio.run(self.simulate(Path(directory), question, profiles, model))
