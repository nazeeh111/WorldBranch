"""Exercise real HTTP parsing, response headers and serialized bodies without binding a port."""

import json
import unittest
from http.client import HTTPResponse
from io import BytesIO

from worldbranch.server import Handler


class Wire:
    def __init__(self, request):
        self.source = BytesIO(request)
        self.output = BytesIO()

    def makefile(self, mode, *args):
        return self.source

    def sendall(self, data):
        self.output.write(data)


class App(Handler):
    def log_message(self, *args):
        pass


def roundtrip(path, body=None, kind="application/json"):
    content = b"" if body is None else json.dumps(body).encode()
    request = (
        f"{'GET' if body is None else 'POST'} {path} HTTP/1.1\r\nHost: localhost\r\n"
        f"Content-Length: {len(content)}\r\nContent-Type: {kind}\r\n\r\n"
    ).encode() + content
    wire = Wire(request)
    App(wire, ("127.0.0.1", 10000), None)
    response = HTTPResponse(Wire(wire.output.getvalue()))
    response.begin()
    data = response.read()
    return response, data


class Surface(unittest.TestCase):
    def request(self, path, body=None, code=200, kind="application/json"):
        response, data = roundtrip(path, body, kind)
        self.assertEqual(response.status, code, data[:150])
        self.assertEqual(int(response.headers["Content-Length"]), len(data))
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
        return json.loads(data) if response.headers["Content-Type"] == "application/json" else data

    def test_page(self):
        page = self.request("/")
        self.assertIn(b"WorldBranch", page)
        self.assertIn(b"function decision", self.request("/studio.js"))
        self.assertIn(b"IBM Plex", self.request("/studio.css"))
        self.assertTrue(self.request("/type/IBMPlexSans-Regular-Latin1.woff2").startswith(b"wOF2"))
        self.assertEqual(self.request("/api/catalog")["total"], 149)
        self.request("/../geo.py", code=404)
        self.request("/results/", code=404)

    def test_no_reveal(self):
        req = {"state": "WA", "date": "2026-07-02"}
        r = self.request("/api/run", req)
        self.assertNotIn("settlement", r)
        self.assertEqual(r["checkpoint"]["forecast"]["action"], "wait")
        req["id"] = r["id"]
        outcome = self.request("/api/settle", req)
        self.assertEqual(outcome["settlement"]["result"]["observed"], 5671)
        self.assertEqual(len(self.request("/api/portfolio", req)), 51)
        self.assertIn("No outcome", self.request("/api/report", req)["text"])
        self.assertIn("5,671", self.request("/api/report", dict(req, reveal=True))["text"])
        self.request("/api/settle", dict(req, id="wrong"), 400)
        self.request("/api/run", dict(req, world={"strength": 4}), 400)
        self.request("/api/run", dict(req, world={"bad": 1}), 400)
        self.request("/api/run", req, 415, "text/plain")
        self.request("/api/run", dict(req, pad="a" * 32768), 413)

    def test_science(self):
        self.assertEqual(self.request("/api/bell", {"shots": 12})["trace"]["calls"], 24)
        x = self.request("/api/circuit", {"qubits": 1, "gates": [["x", 0]]})
        self.assertEqual(x["probabilities"], [0.0, 1.0])
        self.request("/api/circuit", {"qubits": 1024, "gates": []}, 400)
