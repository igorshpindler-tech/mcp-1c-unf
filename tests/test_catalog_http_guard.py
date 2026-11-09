import unittest
from scripts.catalog_http_guard import CatalogHTTPGuard


class GuardTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, headers, body=b"{}"):
        self.called = False
        async def app(scope, receive, send):
            self.called = True
            self.assertEqual((await receive())["body"], body)
        guard = CatalogHTTPGuard(app, "a" * 64, ["localhost:8765"])
        messages = []
        async def receive():
            return {"type": "http.request", "body": body}
        async def send(message):
            messages.append(message)
        await guard({"type": "http", "headers": headers}, receive, send)
        return messages[0]["status"] if messages else 200

    async def test_denies_missing_and_wrong_token(self):
        for headers in [[], [(b"authorization", b"Bearer wrong")]]:
            self.assertEqual(await self.request(headers), 401)
            self.assertFalse(self.called)

    async def test_origin_host_and_size_checked_before_dispatch(self):
        valid = [(b"authorization", b"Bearer " + b"a" * 64), (b"host", b"localhost:8765")]
        self.assertEqual(await self.request(valid), 200)
        self.assertTrue(self.called)
        for extra, body, expected in [([(b"origin", b"null")], b"{}", 403),
                                      ([(b"host", b"evil")], b"{}", 403),
                                      ([], b"x" * 16385, 413)]:
            self.assertEqual(await self.request(valid + extra, body), expected)
            self.assertFalse(self.called)

    def test_missing_secret_fails_closed(self):
        with self.assertRaises(ValueError):
            CatalogHTTPGuard(None, "", ["localhost"])
