"""Read-only independent probes: collect runtime errors before a rebuild."""
import asyncio
import json
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]

async def main():
    results = {}
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / 'scripts/run_proxy.py')], cwd=str(ROOT))
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            await client.list_tools()
            for name in ('clients_list', 'orders_list', 'price_types_list'):
                response = await client.call_tool(name, {'limit': 100})
                results[name] = response.model_dump(mode='json')
                print(name, 'ERROR' if response.isError else 'OK', flush=True)
                if name == 'clients_list' and not response.isError:
                    data = json.loads(response.content[0].text)
                    if data['items']:
                        for child in ('client_get', 'client_debt'):
                            response = await client.call_tool(child, {'id': data['items'][0]['Ссылка']['id'], 'limit': 2})
                            results[child] = response.model_dump(mode='json')
                            print(child, 'ERROR' if response.isError else 'OK', flush=True)
    (ROOT/'runtime/read-probes.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    asyncio.run(main())
