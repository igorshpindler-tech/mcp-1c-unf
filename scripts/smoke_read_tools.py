"""Exercise installed UNF tools through the real stdio -> file -> 1C path.

Writes only local test reports. Does not create or change 1C business objects.
"""
import asyncio
import base64
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "runtime/read-tools-result.json"


async def main():
    report = {"status": "failed", "checks": [], "responses": {}}
    params = StdioServerParameters(command=sys.executable,
        args=[str(ROOT / "scripts/run_proxy.py")], cwd=str(ROOT))
    try:
        async with stdio_client(params) as streams:
            async with ClientSession(*streams) as client:
                await client.initialize()
                inventory = await client.list_tools()
                names = {t.name for t in inventory.tools}
                required = {"clients_list", "client_get", "products_list", "product_get",
                    "orders_list", "order_get", "price_types_list", "product_prices",
                    "product_stock", "client_debt", "product_image"}
                assert required <= names, f"Missing tools: {required - names}"
                report["tools"] = sorted(names)

                async def call(name, args=None, *, key=None, error=False):
                    response = await client.call_tool(name, args or {})
                    report["responses"][key or name] = response.model_dump(mode="json")
                    assert bool(response.isError) == error, (name, response)
                    report["checks"].append({"name": key or name, "passed": True})
                    print(f"PASS {key or name}", flush=True)
                    if error:
                        return None
                    return json.loads("\n".join(c.text for c in response.content if c.type == "text"))

                products = await call("products_list", {"limit": 2})
                assert products["items"], "Need a product in the test base to verify details"
                assert len(products["items"]) <= 2
                first_product = products["items"][0]["Ссылка"]["id"]
                if products["next_offset"] is not None:
                    page2 = await call("products_list", {"limit": 2, "offset": products["next_offset"]}, key="products_page_2")
                    ids1 = {x["Ссылка"]["id"] for x in products["items"]}
                    assert not ids1 & {x["Ссылка"]["id"] for x in page2["items"]}
                await call("product_get", {"id": first_product, "limit": 2})
                await call("product_stock", {"id": first_product, "limit": 2})
                await call("product_prices", {"id": first_product, "limit": 2})
                await call("price_types_list", {"limit": 100})
                image_candidates = await call("products_list", {"limit": 100}, key="image_candidates")
                pictured = [x for x in image_candidates["items"] if x.get("ФайлКартинки", {}).get("id") not in (None, "00000000-0000-0000-0000-000000000000")]
                if pictured:
                    picture = await call("product_image", {"id": pictured[0]["Ссылка"]["id"]})
                    binary = base64.b64decode("".join(picture["data_base64"].split()), validate=True)
                    report["responses"]["product_image"] = {k: v for k, v in picture.items() if k != "data_base64"}
                    report["responses"]["product_image"]["sha256"] = hashlib.sha256(binary).hexdigest()
                    assert len(binary) == picture["size"] <= 2097152
                else:
                    report["image_content_check"] = "No main picture among the first 100 products"
                clients = await call("clients_list", {"limit": 2})
                assert clients["items"], "Need a buyer in the test base to verify details"
                first_client = clients["items"][0]["Ссылка"]["id"]
                await call("client_get", {"id": first_client, "limit": 2})
                await call("client_debt", {"id": first_client, "limit": 2})
                orders = await call("orders_list", {"limit": 2})
                year = datetime.now().year
                assert orders["date_from"].startswith(f"{year}-01-01")
                assert orders["date_to"].startswith(f"{year}-12-31")
                # Demo bases may have only historic documents. Verify the explicit period.
                history = await call("orders_list", {"date_from": "2000-01-01", "date_to": f"{year}-12-31", "limit": 2}, key="orders_history")
                if history["items"]:
                    await call("order_get", {"id": history["items"][0]["Ссылка"]["id"], "limit": 2})
                else:
                    report["order_get_data_check"] = "No order in explicit test interval"

                for name, args, key in [
                    ("products_list", {"limit": 101}, "reject_limit"),
                    ("clients_list", {"offset": -1}, "reject_offset"),
                    ("product_get", {"id": "invalid"}, "reject_uuid"),
                    ("products_list", {"query": "SELECT *"}, "reject_arbitrary_query"),
                    ("clients_list", {"mode": "internal"}, "reject_caller_scope"),
                    ("orders_list", {"date_from": "2026-02-30"}, "reject_invalid_date"),
                    ("orders_list", {"date_from": "2026-11-08", "date_to": "2026-01-01"}, "reject_reversed_period"),
                    ("order_get", {"id": "11111111-1111-1111-1111-111111111111"}, "reject_missing_order"),
                    ("product_image", {"id": first_product, "file_id": "11111111-1111-1111-1111-111111111111"}, "reject_missing_image"),
                ]:
                    await call(name, args, key=key, error=True)
                literal = await call("products_list", {"search": "' OR 1=1 --", "limit": 2}, key="literal_search")
                assert literal["items"] == []
                report["status"] = "passed"
    except BaseException as exc:
        report["error"] = repr(exc)
        raise
    finally:
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"status": report["status"], "checks": len(report["checks"]), "report": str(REPORT)}, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
