"""Restricted Streamable HTTP application; backend must enforce 1C identity/visibility.

No default upstream is provided: the administrator stdio session is not a safe backend.
"""
import asyncio
import json
from contextlib import asynccontextmanager

from jsonschema import Draft202012Validator, FormatChecker
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.routing import Mount
from scripts.catalog_http_guard import CatalogHTTPGuard

PAGE = {"offset": {"type": "integer", "minimum": 0, "maximum": 100000, "default": 0},
        "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 50}}
ID = {"type": "string", "format": "uuid"}
SCHEMAS = {
    "products_list": {"type": "object", "properties": {**PAGE, "search": {"type": "string", "maxLength": 200}}, "additionalProperties": False},
    "product_prices": {"type": "object", "properties": {**PAGE, "id": ID}, "required": ["id"], "additionalProperties": False},
    "product_image": {"type": "object", "properties": {"id": ID}, "required": ["id"], "additionalProperties": False},
}


def create_app(backend, token, hosts):
    """backend.call receives only validated operations, with a 10-second deadline.

    Deployment must supply a backend bound to a verified read-only 1C session.
    """
    server = Server("unf-public-catalog")
    slots = asyncio.Semaphore(4)

    @server.list_tools()
    async def list_tools():
        return [types.Tool(name=name, description="Read public UNF catalog", inputSchema=schema,
                           annotations=types.ToolAnnotations(readOnlyHint=True, destructiveHint=False))
                for name, schema in SCHEMAS.items()]

    @server.call_tool(validate_input=False)
    async def call_tool(name, arguments):
        def error(code):
            return types.CallToolResult(isError=True, content=[types.TextContent(type="text", text=json.dumps({"error": code}))])
        if name not in SCHEMAS:
            return error("unknown_tool")
        validator = Draft202012Validator(SCHEMAS[name], format_checker=FormatChecker())
        if not validator.is_valid(arguments):
            return error("invalid_arguments")
        try:
            async with asyncio.timeout(10):
                async with slots:
                    result = await backend.call(name, arguments)
            if not isinstance(result, dict):
                return error("invalid_upstream_response")
            return types.CallToolResult(structuredContent=result,
                content=[types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False))])
        except TimeoutError:
            return error("upstream_timeout")
        except Exception:
            return error("upstream_unavailable")

    manager = StreamableHTTPSessionManager(server, stateless=True, json_response=True,
        max_request_body_size=16384,
        security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=True,
                                                   allowed_hosts=hosts, allowed_origins=[]))

    @asynccontextmanager
    async def lifespan(app):
        async with manager.run():
            yield

    async def endpoint(scope, receive, send):
        await manager.handle_request(scope, receive, send)

    # Mount at root avoids redirecting authenticated /mcp requests to /mcp/.
    async def route(scope, receive, send):
        if scope.get("path") != "/mcp":
            await send({"type": "http.response.start", "status": 404, "headers": []})
            await send({"type": "http.response.body", "body": b""})
            return
        await endpoint(scope, receive, send)

    app = Starlette(routes=[Mount("/", app=route)], lifespan=lifespan)
    return CatalogHTTPGuard(app, token, hosts)
