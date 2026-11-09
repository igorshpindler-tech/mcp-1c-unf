"""Verify registered MCP through Codex app-server, without running an AI turn."""
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def main():
    read_tools = "--read-tools" in sys.argv
    codex = shutil.which("codex.cmd") or shutil.which("codex")
    if not codex:
        raise RuntimeError("Codex CLI not found")
    # Only the target server is needed in this temporary verification process.
    config_path = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))) / "config.toml"
    config = tomllib.loads(config_path.read_text(encoding="utf-8"))
    overrides = []
    for name in config.get("mcp_servers", {}):
        if name != "unf_test":
            if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
                raise ValueError("Unsupported MCP name in verification override")
            overrides += ["-c", f"mcp_servers.{name}.enabled=false"]
    command = [codex, "app-server", *overrides]
    result = {"status": "failed", "server": "unf_test"}
    log_path = ROOT / "runtime" / "logs" / "codex-mcp-check.log"
    with log_path.open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=stderr, text=True, encoding="utf-8", cwd=ROOT)
        messages = queue.Queue()

        def receive():
            for line in process.stdout:
                try:
                    messages.put(json.loads(line))
                except json.JSONDecodeError:
                    continue
            messages.put({"transport_closed": True})

        threading.Thread(target=receive, daemon=True).start()
        request_id = 0

        def send(method, params=None, notification=False):
            nonlocal request_id
            request_id += 1
            payload = {"method": method, "params": params or {}}
            if not notification:
                payload["id"] = request_id
            process.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            process.stdin.flush()
            if notification:
                return
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                message = messages.get(timeout=max(0.1, deadline - time.monotonic()))
                if message.get("transport_closed"):
                    raise RuntimeError("Codex app-server closed unexpectedly")
                if message.get("id") == request_id:
                    if "error" in message:
                        raise RuntimeError(message["error"])
                    return message["result"]
            raise TimeoutError(method)

        try:
            send("initialize", {"clientInfo": {"name": "unf_mcp_verification", "version": "1.0"},
                                "capabilities": {"experimentalApi": True}})
            send("initialized", notification=True)
            # Ephemeral protocol context only: no persisted chat and no model turn.
            context = send("thread/start", {"cwd": str(ROOT), "ephemeral": True})
            thread_id = context["thread"]["id"]
            inventory = send("mcpServerStatus/list", {"threadId": thread_id, "serverName": "unf_test"})
            result["inventory"] = inventory
            checks = [
                ("list_metadata_objects", {"metaType": "Catalogs", "nameMask": "Номенклатура", "maxItems": 3}, "catalogs"),
                ("get_metadata_structure", {"metaType": "Documents", "name": "ЗаказПокупателя", "sections": ["fields"]}, "order_structure"),
            ]
            if read_tools:
                checks += [(name, {"limit": 2}, name) for name in ("clients_list", "products_list", "orders_list", "price_types_list")]
            for tool, arguments, key in checks:
                response = send("mcpServer/tool/call", {"threadId": thread_id, "server": "unf_test", "tool": tool, "arguments": arguments})
                if response.get("isError"):
                    raise RuntimeError(response)
                result[key] = response
                if read_tools and key.endswith("_list"):
                    payload = json.loads("\n".join(item["text"] for item in response["content"] if item["type"] == "text"))
                    if not isinstance(payload.get("items"), list):
                        raise RuntimeError(f"Invalid page from {tool}")
            catalog_text = json.dumps(result["catalogs"], ensure_ascii=False)
            order_text = json.dumps(result["order_structure"], ensure_ascii=False)
            if "Справочник.Номенклатура" not in catalog_text or "Контрагент" not in order_text:
                raise RuntimeError("Expected metadata missing in Codex responses")
            result["status"] = "passed"
        except BaseException as exc:
            result["error"] = repr(exc)
            raise
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=5)
            output = ROOT / "runtime" / ("codex-read-result.json" if read_tools else "codex-mcp-result.json")
            output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({"status": result["status"], "report": str(output), "error": result.get("error")}, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
