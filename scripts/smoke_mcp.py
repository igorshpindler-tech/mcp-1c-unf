"""Real end-to-end MCP probe. Requires the 1C file agent to be running."""
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import McpError

ROOT = Path(__file__).resolve().parents[1]


async def main() -> None:
    report = {"at": datetime.now(timezone.utc).isoformat(), "status": "failed"}
    try:
        async with asyncio.timeout(90):
            params = StdioServerParameters(
                command=sys.executable,
                args=[str(ROOT / "scripts" / "run_proxy.py")],
                cwd=str(ROOT),
            )
            async with stdio_client(params) as (reader, writer):
                async with ClientSession(reader, writer) as client:
                    initialized = await client.initialize()
                    report["server"] = initialized.serverInfo.model_dump()
                    listed = await client.list_tools()
                    report["tools"] = [tool.name for tool in listed.tools]
                    if "list_metadata_objects" not in report["tools"]:
                        raise RuntimeError("Expected metadata tool was not returned")
                    result = await client.call_tool(
                        "list_metadata_objects",
                        {"metaType": "Catalogs", "nameMask": "Номенклатура", "maxItems": 3},
                    )
                    if result.isError or not result.content:
                        raise RuntimeError("Metadata call failed or returned no content")
                    report["metadata"] = [item.model_dump() for item in result.content]
                    metadata_text = "\n".join(item.text for item in result.content if item.type == "text")
                    if "Справочник.Номенклатура" not in metadata_text:
                        raise RuntimeError("Expected Cyrillic metadata name not found")
                    structure = await client.call_tool(
                        "get_metadata_structure",
                        {"metaType": "Documents", "name": "ЗаказПокупателя", "sections": ["fields"]},
                    )
                    if structure.isError or not any(
                        "Контрагент" in item.text for item in structure.content if item.type == "text"
                    ):
                        raise RuntimeError("Order metadata structure check failed")
                    report["order_structure"] = "passed: Контрагент field found"
                    try:
                        invalid = await client.call_tool("test_nonexistent_tool_20261108", {})
                    except McpError:
                        report["unknown_tool_rejected"] = True
                    else:
                        report["unknown_tool_rejected"] = invalid.isError
                    if not report["unknown_tool_rejected"]:
                        raise RuntimeError("Unknown tool was not rejected")
                    repeated = await client.list_tools()
                    if {tool.name for tool in repeated.tools} != set(report["tools"]):
                        raise RuntimeError("Tools changed after error")
                    report["recovery_after_error"] = "passed"
                    report["status"] = "passed"
    except BaseException as exc:
        report["error"] = repr(exc)
        raise
    finally:
        destination = ROOT / "runtime" / "smoke-result.json"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
