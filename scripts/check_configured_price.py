"""Verify the explicitly selected wholesale price without changing 1C settings."""
import asyncio
import json
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = '72e9e83e-fb07-11e4-8005-74d02b7dfd8c'

async def main():
    report = {'status': 'failed', 'price_type_id': EXPECTED, 'checked_products': []}
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT/'scripts/run_proxy.py')], cwd=str(ROOT))
    try:
        async with stdio_client(params) as streams:
            async with ClientSession(*streams) as client:
                await client.initialize()
                await client.list_tools()
                async def read(name, args):
                    r = await client.call_tool(name, args)
                    if r.isError:
                        raise RuntimeError(r.content[0].text)
                    return json.loads(r.content[0].text)
                types = await read('price_types_list', {'limit': 100})
                report['price_types'] = types
                assert types['configured_price_type_id'] == EXPECTED
                products = await read('products_list', {'limit': 100})
                for product in products['items'][:20]:
                    ref = product['Ссылка']
                    price = await read('product_prices', {'id': ref['id'], 'limit': 2})
                    report['checked_products'].append({'product': ref, 'status': price['status']})
                    assert price['status'] in ('ok', 'price_missing'), price
                    if price['items']:
                        report['product'] = ref
                        report['price'] = price
                        report['stock'] = await read('product_stock', {'id': ref['id'], 'limit': 100})
                        assert price['price_type']['Ссылка']['id'] == EXPECTED
                        assert all(isinstance(item['Цена'], (int, float)) for item in price['items'])
                        report['status'] = 'passed'
                        break
                if report['status'] != 'passed':
                    report['status'] = 'configured_but_sample_prices_missing'
    finally:
        (ROOT/'runtime/configured-price-result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'status': report['status'], 'checked': len(report['checked_products'])}, ensure_ascii=False))

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    asyncio.run(main())
