"""Launch the pinned upstream proxy using the local training file transport."""
import os
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    upstream = ROOT / "upstream-1c_mcp"
    exchange = ROOT / "runtime" / "exchange"
    exchange.mkdir(parents=True, exist_ok=True)
    # Do not inherit credentials or a different MCP transport from the caller.
    for key in list(os.environ):
        if key.startswith("MCP_"):
            del os.environ[key]
    os.environ.update(
        MCP_TRANSPORT="file",
        MCP_FILE_EXCHANGE_DIR=str(exchange),
        MCP_FILE_TIMEOUT="20",
        MCP_AUTH_MODE="none",
        MCP_LOG_LEVEL="WARNING",
        PYTHONIOENCODING="utf-8",
    )
    os.chdir(ROOT)
    sys.path.insert(0, str(upstream))
    sys.argv = ["src.py_server", "stdio"]
    runpy.run_module("src.py_server", run_name="__main__")


if __name__ == "__main__":
    main()
