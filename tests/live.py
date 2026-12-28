"""Check the installed HTTP surface over loopback. Stop after checks or a bounded preview."""

from __future__ import annotations

import argparse
import json
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

from worldbranch.server import Handler


def check(server):
    def request(path, body=None, expected=200, mime="application/json"):
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=60)
        try:
            connection.request(
                "GET" if body is None else "POST",
                path,
                None if body is None else json.dumps(body),
                {"Content-Type": mime},
            )
            response = connection.getresponse()
            payload = response.read()
            if response.status != expected:
                raise ValueError((response.status, path, payload[:200]))
            if response.headers["Content-Type"] == "application/json":
                return json.loads(payload)
            return payload
        finally:
            connection.close()

    page = request("/")
    assert b"WorldBranch" in page
    assert b"function decision" in request("/studio.js")
    assert b"IBM Plex" in request("/studio.css")
    assert request("/type/IBMPlexSans-Regular-Latin1.woff2")[:4] == b"wOF2"
    assert request("/api/catalog")["total"] >= 149
    request("/../geo.py", expected=404)
    req = {"state": "WA", "date": "2026-07-02"}
    result = request("/api/run", req)
    assert "settlement" not in result
    req["id"] = result["id"]
    assert request("/api/settle", req)["settlement"]["result"]["observed"] == 5671
    assert len(request("/api/portfolio", req)) == 51
    assert "No outcome" in request("/api/report", req)["text"]
    assert "5,671" in request("/api/report", dict(req, reveal=True))["text"]
    request("/api/settle", dict(req, id="wrong"), 400)
    request("/api/run", dict(req, world={"strength": 4}), 400)
    request("/api/run", dict(req, world={"bad": 1}), 400)
    request("/api/run", req, 415, "text/plain")
    assert request("/api/bell", {"shots": 12})["trace"]["calls"] == 24
    assert request("/api/circuit", {"qubits": 1, "gates": [["x", 0]]})["probabilities"] == [0, 1]
    print("Loopback checks passed", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--preview",
        type=int,
        default=0,
        help="keep this private test process alive for up to 3600 seconds",
    )
    args = ap.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        test = threading.Thread(target=server.serve_forever, daemon=True)
        test.start()
        try:
            check(server)
            if 0 < args.preview <= 3600:
                print(f"http://127.0.0.1:{server.server_port}/", flush=True)
                threading.Event().wait(args.preview)
        finally:
            server.shutdown()
            test.join()
