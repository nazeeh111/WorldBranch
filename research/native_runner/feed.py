"""Run the untouched standalone Reddit script with a private per-case database."""

from __future__ import annotations

import json
import os
import secrets
import signal
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .protocol import CAPS, ENDPOINT, LIMIT, MODEL, encode, request, sha

SCRIPT = "src/backend/scripts/run_reddit_simulation.py"
SCRIPT_HASH = "edd537c023f8169d78054ecc261d7dca28b5a83af27bdd5bf5edcf2df68d361a"
TABLE = "cache/tiktoken/fb374d419588a4632f3f557e76b4b70aebbca790"
TABLE_HASH = "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"
ROLE_TEXT = [
    ("Revision", "Estimate initial claims using the revisions. Share one count in a post."),
    ("Capacity", "Check the cross-border adjustment. Consider posted estimates before answering."),
]


def check_inputs(runtime):
    files = Path(__file__).with_name("upstream.json").read_bytes()
    if sha(files) != "4b66bb7bafcb99eddac0ffedc3541a0acd5cc012f7ef00bb5dd594b2febc4236":
        raise ValueError("Upstream file index changed")
    entries = {
        f"env/lib/python3.11/site-packages/{p}": value for p, value in json.loads(files).items()
    }
    for key, expected in {SCRIPT: SCRIPT_HASH, TABLE: TABLE_HASH, **entries}.items():
        if sha((runtime / key).read_bytes()) != expected:
            raise ValueError(f"Wrong source bytes for {key}")


def brief(case):
    tag = case["state"] + "-" + case["day"][5:].replace("-", "")
    return f"Forecast brief WB-{tag}. " + case["question"]


def stage(path, case):
    path.mkdir(exist_ok=False)
    for d in ("tmp", "home", "cache", "log"):
        (path / d).mkdir()
    agents = [
        {
            "username": name,
            "bio": "Simulated desk analyst.",
            "persona": role,
            "gender": "simulated analyst",
            "age": 35,
            "mbti": "unspecified",
            "country": "US",
        }
        for name, role in ROLE_TEXT
    ]
    config = {
        "simulation_id": case["id"],
        "time_config": {
            "total_simulation_hours": 2,
            "minutes_per_round": 60,
            "agents_per_hour_min": 1,
            "agents_per_hour_max": 1,
            "peak_hours": [],
            "off_peak_hours": [],
        },
        "agent_configs": [
            {"agent_id": i, "active_hours": [i], "activity_level": 1.0} for i in (0, 1)
        ],
        "event_config": {"initial_posts": [{"poster_agent_id": 1, "content": brief(case)}]},
    }
    (path / "simulation_config.json").write_bytes(encode(config))
    (path / "reddit_profiles.json").write_bytes(encode(agents))


class Relay(HTTPServer):
    """One activation per agent, followed by one interview. Decline any retry."""

    def __init__(self, case, budget):
        super().__init__(("127.0.0.1", 0), Forward)
        self.key = secrets.token_hex(16)
        self.budget = budget
        self.prompt = case["question"]
        self.rejected = False


class Forward(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        relay = self.server
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if (
                self.path != ENDPOINT
                or relay.rejected
                or not 1 <= n <= LIMIT
                or self.headers.get("Authorization") != "Bearer " + relay.key
                or self.headers.get_content_type() != "application/json"
            ):
                raise ValueError("Out of scope")
            data = json.loads(self.rfile.read(n))
            index = len(relay.budget.native)
            final = index == 2
            question = data["messages"][-1].get("content")
            if (
                index > 2
                or (question == relay.prompt) != final
                or (not final and not data.get("tools"))
            ):
                raise ValueError("Out of order")
            if not any(relay.prompt in (m.get("content") or "") for m in data["messages"]):
                raise ValueError("Missing public question")
            payload = request(data, CAPS[index], final)
            response = relay.budget.call("interview" if final else "action", payload)
            self.send_response(200)
        except (KeyError, IndexError, TypeError, ValueError, OSError) as exc:
            relay.rejected = True
            (relay.budget.path / "rejected.txt").write_text(type(exc).__name__)
            response = encode(
                {"error": {"message": "Declined by local study", "type": "invalid_request_error"}}
            )
            self.send_response(400)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)


def spawn(runtime, path, relay, log):
    """macOS. No inherited credentials, remote traffic or writes outside this case."""
    import pwd

    py = runtime / "env/bin/python"
    port = relay.server_port
    profile = f"""(version 1)
(allow default)
(deny network*)
(allow network-outbound (remote tcp "localhost:{port}"))
(deny file-write*)
(allow file-write* (subpath (param "CASE")) (literal "/dev/null"))
(deny file-read-data (subpath (param "OLDHOME")))
(allow file-read-data (subpath (param "CASE")) (subpath (param "VENV"))
  (subpath (param "PYTHON")) (literal (param "PYSYM"))
  (subpath (param "SOURCE")) (subpath (param "TOKENIZER")))
"""
    rules = {
        "CASE": path,
        "OLDHOME": pwd.getpwuid(os.getuid()).pw_dir,
        "SOURCE": runtime / "src",
        "VENV": runtime / "env",
        "TOKENIZER": runtime / "cache/tiktoken",
        "PYTHON": py.resolve().parents[1],
        "PYSYM": Path(os.readlink(py)).parents[1],
    }
    params = [part for key, value in rules.items() for part in ("-D", f"{key}={value}")]
    env = {
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        "HOME": str(path / "home"),
        "CFFIXED_USER_HOME": str(path / "home"),
        "TMPDIR": str(path / "tmp"),
        "XDG_CACHE_HOME": str(path / "cache"),
        "HF_HOME": str(path / "cache/hf"),
        "TORCH_HOME": str(path / "cache/torch"),
        "TIKTOKEN_CACHE_DIR": str(rules["TOKENIZER"]),
        "PYTHON_DOTENV_DISABLED": "1",
        "LANG": "en_US.UTF-8",
        "OASIS_DB_PATH": str(path / "reddit_simulation.db"),
        "LLM_API_KEY": relay.key,
        "LLM_MODEL_NAME": MODEL,
        "LLM_BASE_URL": f"http://127.0.0.1:{port}/v1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_DATASETS_OFFLINE": "1",
        "NO_PROXY": "*",
        "TOKENIZERS_PARALLELISM": "false",
        "DO_NOT_TRACK": "1",
        "ANONYMIZED_TELEMETRY": "false",
        "LANGFUSE_TRACING_ENABLED": "false",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "VECLIB_MAXIMUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
    }
    cmd = [
        "/usr/bin/sandbox-exec",
        "-p",
        profile,
        *params,
        py,
        "-I",
        "-B",
        "-u",
        runtime / SCRIPT,
        "--config",
        path / "simulation_config.json",
    ]
    return subprocess.Popen(
        cmd,
        env=env,
        cwd=path,
        stdout=log,
        stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )


def wait_json(proc, path, condition, seconds):
    stop = time.monotonic() + seconds
    while time.monotonic() < stop:
        if path.exists():
            try:
                data = json.loads(path.read_text())
                if condition(data):
                    return data
            except json.JSONDecodeError:
                pass
        if proc.poll() is not None:
            raise ValueError("Runner stopped before receipt")
        time.sleep(0.3)
    raise TimeoutError("Runner deadline exceeded")


def run(case, runtime, budget):
    """Save the process log apart from the published metadata."""
    path = budget.path / "feed"
    stage(path, case)
    with Relay(case, budget) as relay, (path / "process.log").open("xb") as log:
        proc = spawn(runtime, path, relay, log)
        thread = threading.Thread(target=relay.serve_forever, daemon=True)
        thread.start()
        try:
            wait_json(proc, path / "env_status.json", lambda r: r["status"] == "alive", 2700)
            for cmd, args in (
                ("interview", {"agent_id": 1, "prompt": case["question"]}),
                ("close_env", {}),
            ):
                msg = {"command_id": cmd, "command_type": cmd, "args": args}
                file = path / "ipc_commands" / (cmd + ".json")
                file.with_suffix(".staging").write_bytes(encode(msg))
                file.with_suffix(".staging").replace(file)
                result = wait_json(
                    proc,
                    path / "ipc_responses" / file.name,
                    lambda r, cmd=cmd: r.get("command_id") == cmd,
                    850,
                )
                if result["status"] != "completed":
                    raise ValueError("IPC semantic failure")
            if proc.wait(timeout=180) != 0 or relay.rejected:
                raise ValueError("Incomplete native run")
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=8)
            relay.shutdown()
            thread.join(timeout=5)
