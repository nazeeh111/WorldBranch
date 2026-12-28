"""Feed serialized studio requests to the actual HTTP handler over memory streams."""

import json
import sys

from .test_http import roundtrip


def main():
    for line in sys.stdin:
        req = json.loads(line)
        assert req["path"].startswith("/api/")
        body = json.loads(req["body"]) if "body" in req else None
        response, data = roundtrip(req["path"], body)
        assert response.headers["Content-Type"] == "application/json"
        print(json.dumps({"status": response.status, "text": data.decode()}), flush=True)


if __name__ == "__main__":
    main()
