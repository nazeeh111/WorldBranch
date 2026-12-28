"""Codex stdio entry point for a local, uninstalled checkout."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from worldbranch.mcp import serve  # noqa: E402

if __name__ == "__main__":
    serve()
