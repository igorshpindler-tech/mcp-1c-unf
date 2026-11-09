"""Find non-empty debt/contact samples through the installed read-only MCP tools."""
import asyncio
import json
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]

async def main():
    report = {}
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT/'scripts/run_proxy.py')], cwd=str(ROOT))
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            await client.list_tools()
            async def read(name, args):
                r = await client.call_tool(name, args)
                if r.isError:
                    raise RuntimeError(r.content[0].text)
                return json.loads(r.content[0].text)
            customers = await read('clients_list', {'limit': 100})
            report['buyer_count_on_page'] = len(customers['items'])
            for customer in customers['items'][:15]:
                ident = customer['Ссылка']['id']
                debt = await read('client_debt', {'id': ident, 'limit': 2})
                if debt['items']:
                    report['nonempty_debt'] = debt
                    report['debt_client'] = customer['Ссылка']
                    report['debt_client_details'] = await read('client_get', {'id': ident, 'limit': 2})
                    break
            products = await read('products_list', {'limit': 100})
            for product in products['items']:
                if product.get('ИспользоватьХарактеристики'):
                    report['characteristic_product'] = await read('product_get', {'id': product['Ссылка']['id'], 'limit': 2})
                    break
    (ROOT/'runtime/read-samples.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'buyers': report['buyer_count_on_page'], 'nonempty_debt': 'nonempty_debt' in report, 'characteristics': 'characteristic_product' in report}))

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    asyncio.run(main())
