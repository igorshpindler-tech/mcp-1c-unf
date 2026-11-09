import unittest
import httpx
from scripts.catalog_http import create_app


class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_initialize_inventory_and_closed_dispatch(self):
        class Backend:
            calls = []
            async def call(self, name, arguments):
                self.calls.append(name)
                return {"items": [], "next_offset": None}
        backend = Backend()
        guarded = create_app(backend, "a" * 64, ["localhost"])
        async with guarded.app.router.lifespan_context(guarded.app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=guarded), base_url="http://localhost") as client:
                headers = {"Authorization": "Bearer " + "a" * 64,
                           "Accept": "application/json, text/event-stream"}
                async def rpc(method, params):
                    response = await client.post("/mcp", headers=headers,
                        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
                    self.assertEqual(response.status_code, 200)
                    return response.json()
                init = await rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                               "clientInfo": {"name": "test", "version": "1"}})
                self.assertIn("result", init)
                inventory = await rpc("tools/list", {})
                self.assertEqual({t["name"] for t in inventory["result"]["tools"]},
                                 {"products_list", "product_prices", "product_image"})
                for name, args in [("execute_query", {}), ("products_list", {"limit": True}),
                                   ("product_prices", {"id": "bad"}), ("products_list", {"user_id": "admin"})]:
                    result = await rpc("tools/call", {"name": name, "arguments": args})
                    self.assertTrue(result["result"]["isError"])
                self.assertEqual(backend.calls, [])
                result = await rpc("tools/call", {"name": "products_list", "arguments": {"limit": 1}})
                self.assertFalse(result["result"].get("isError", False))
                self.assertEqual(backend.calls, ["products_list"])
