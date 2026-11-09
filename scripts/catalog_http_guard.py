"""Fail-closed ASGI guard for the dedicated, loopback catalog MCP endpoint."""
import hmac
import re
import time
from pathlib import Path


def read_token(path):
    # Deployment generates 32 random bytes encoded as hex; never log this value.
    token = Path(path).read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{64}", token):
        raise ValueError("Expected a 256-bit hex token file")
    return token


class CatalogHTTPGuard:
    """Authenticate every HTTP method before dispatch, without trusting proxies.

    Global bounded rate window deliberately avoids attacker-controlled IP maps.
    Request bodies are buffered with a hard bound before any upstream execution.
    """

    def __init__(self, app, token, hosts, max_body=16384, attempts=120):
        if not re.fullmatch(r"[0-9a-f]{64}", token):
            raise ValueError("Invalid server secret configuration")
        if not hosts:
            raise ValueError("Explicit allowed Host values required")
        self.app, self.token = app, token.encode("ascii")
        self.hosts = {host.lower().encode("ascii") for host in hosts}
        self.max_body, self.attempts = max_body, attempts
        self.window, self.count = time.monotonic(), 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def reject(status):
            headers = [(b"content-type", b"application/json"), (b"cache-control", b"no-store")]
            if status == 401:
                headers.append((b"www-authenticate", b"Bearer"))
            await send({"type": "http.response.start", "status": status, "headers": headers})
            await send({"type": "http.response.body", "body": b'{"error":"request_rejected"}'})

        headers = {}
        for key, value in scope.get("headers", []):
            headers.setdefault(key.lower(), []).append(value)
        auth = headers.get(b"authorization", [])
        valid = len(auth) == 1 and hmac.compare_digest(auth[0], b"Bearer " + self.token)
        now = time.monotonic()
        if now - self.window >= 60:
            self.window, self.count = now, 0
        self.count += 1
        if not valid:
            return await reject(401)
        if self.count > self.attempts:
            return await reject(429)
        if b"origin" in headers or headers.get(b"host", []) not in [[host] for host in self.hosts]:
            return await reject(403)
        lengths = headers.get(b"content-length", [])
        if lengths and (len(lengths) != 1 or not lengths[0].isdigit()):
            return await reject(400)
        if lengths and int(lengths[0]) > self.max_body:
            return await reject(413)
        import asyncio
        body = bytearray()
        try:
            async with asyncio.timeout(5):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    body.extend(message.get("body", b""))
                    if len(body) > self.max_body:
                        return await reject(413)
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            return await reject(408)
        consumed = False

        async def replay():
            nonlocal consumed
            if not consumed:
                consumed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
