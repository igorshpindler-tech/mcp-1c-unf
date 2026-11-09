"""Read configuration metadata through the running MCP server."""
import asyncio
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main():
    queries = [
        ("list_metadata_objects", {"metaType": "Catalogs", "nameMask": "Номенклатур", "maxItems": 50}),
        ("list_metadata_objects", {"metaType": "InformationRegisters", "nameMask": "Цен", "maxItems": 50}),
        ("list_metadata_objects", {"metaType": "AccumulationRegisters", "nameMask": "Запас|Резерв|Продаж|Заказ", "maxItems": 100}),
        ("get_metadata_structure", {"metaType": "Catalogs", "name": "Номенклатура"}),
        ("get_metadata_structure", {"metaType": "Documents", "name": "ЗаказПокупателя"}),
    ]
    # nameMask is substring matching in upstream, not regex.
    queries[2:3] = [("list_metadata_objects", {"metaType": "AccumulationRegisters", "nameMask": mask, "maxItems": 100}) for mask in ("Запас", "Резерв", "Продаж", "Заказ")]
    output = ROOT / "runtime" / "metadata"
    output.mkdir(parents=True, exist_ok=True)
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "scripts" / "run_proxy.py")], cwd=str(ROOT))
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()
            for index, (name, arguments) in enumerate(queries):
                result = await client.call_tool(name, arguments)
                text = "\n".join(item.text for item in result.content if item.type == "text")
                (output / f"{index:02d}.json").write_text(json.dumps({"tool": name, "arguments": arguments, "error": result.isError, "text": text}, ensure_ascii=False, indent=2), encoding="utf-8")
                if result.isError:
                    raise RuntimeError(text)
                print(f"Saved metadata {index:02d}")


if __name__ == "__main__":
    asyncio.run(main())
