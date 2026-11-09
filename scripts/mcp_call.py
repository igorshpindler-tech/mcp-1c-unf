"""Call a named tool using a UTF-8 JSON request file; save the complete result."""
import asyncio
import json
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main():
    request = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "scripts/run_proxy.py")], cwd=str(ROOT))
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()
            result = await client.call_tool(request["name"], request.get("arguments", {}))
            Path(sys.argv[2]).write_text(result.model_dump_json(indent=2), encoding="utf-8")
            if result.isError:
                raise RuntimeError("Tool returned an error; see output JSON")
            print("Tool call succeeded; result saved")


if __name__ == "__main__":
    asyncio.run(main())
