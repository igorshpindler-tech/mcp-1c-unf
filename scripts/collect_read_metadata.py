"""Read metadata needed for the UNF read-only tools through MCP."""
import asyncio
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runtime/metadata-details"


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    params = StdioServerParameters(command=sys.executable,
                                  args=[str(ROOT / "scripts/run_proxy.py")], cwd=str(ROOT))
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()
            tools = await client.list_tools()
            if not any(tool.name == "get_metadata_structure" for tool in tools.tools):
                raise RuntimeError("1C agent unavailable or metadata tool not exposed")

            async def call(tool, arguments, filename):
                result = await client.call_tool(tool, arguments)
                text = "\n".join(item.text for item in result.content if item.type == "text")
                (OUT / (filename + ".txt")).write_text(text, encoding="utf-8")
                (OUT / (filename + ".json")).write_text(result.model_dump_json(indent=2), encoding="utf-8")
                print(f"{filename}: {'ERROR' if result.isError else 'OK'}", flush=True)
                if result.isError and ("20.0" in text or "не получен" in text):
                    raise RuntimeError(text)
                return text if not result.isError else ""

            if "--semantic" in sys.argv:
                for kind, name in (("Catalogs", "КатегорииНоменклатуры"), ("AccumulationRegisters", "ЗапасыКРасходуСоСкладов")):
                    await call("get_metadata_structure", {"metaType": kind, "name": name}, name)
                for kind, masks in (("Reports", ("Заказ", "Запас", "Оплат", "Долг")), ("CommonModules", ("Запас", "Оплат", "Заказ"))):
                    for mask in masks:
                        await call("list_metadata_objects", {"metaType": kind, "nameMask": mask, "maxItems": 100}, f"list-{kind}-{mask}")
                return

            for kind, names in {
                "Catalogs": ["Контрагенты", "КонтактныеЛица", "ДоговорыКонтрагентов", "ВидыЦен", "Номенклатура", "ХарактеристикиНоменклатуры", "НоменклатураПрисоединенныеФайлы"],
                "InformationRegisters": ["ЦеныНоменклатуры"],
                "AccumulationRegisters": ["ЗапасыНаСкладах", "РезервыТоваровОрганизаций", "РасчетыСПокупателями", "ЗаказыПокупателей", "ОплатаСчетовИЗаказов"],
            }.items():
                for name in names:
                    await call("get_metadata_structure", {"metaType": kind, "name": name}, name)
            for kind in ("Catalogs", "InformationRegisters"):
                for mask in ("Контакт", "Штрихкод"):
                    text = await call("list_metadata_objects", {"metaType": kind, "nameMask": mask, "maxItems": 100}, f"list-{kind}-{mask}")
                    for line in text.splitlines():
                        name = line.split(" (", 1)[0].split(".", 1)[-1]
                        if name and not (OUT / (name + ".txt")).exists():
                            await call("get_metadata_structure", {"metaType": kind, "name": name}, name)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
