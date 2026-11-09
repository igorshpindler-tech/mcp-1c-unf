# Catalog HTTP implementation status

The ASGI application factory in `scripts/catalog_http.py` uses the installed MCP
SDK 1.30.0 StreamableHTTPSessionManager in stateless JSON-response mode at `/mcp`.
It exposes exactly products_list, product_prices and product_image, validates
arguments with JSON Schema, bounds concurrency to four and deadlines to 10 seconds.
The outer guard authenticates every HTTP request and rejects browser Origins.

This is a transport component, not a deployed endpoint. No production launcher or
administrator-session fallback is supplied. A backend with a verified read-only
1C identity and public-catalog visibility checks is still required. Backend error
classification, image validation, safe request logging and live acceptance remain
unfinished. The existing broad 1C product selection must not be used unchanged.

Validation: four local Python tests passed, including ASGI initialize, inventory,
valid dispatch and rejection of forbidden operations and malformed arguments.
These tests use a fake backend. SDK 1.32.2 from the Docker portal, real prices,
images, recovery, load and freshness have not been tested.

The portal was moved by the user to `C:/CODEX/B2B portal` (application in portal/).
No secret has been issued and no port has been assigned. Native onec tools were
absent after discovery in the current session, even following the reported restart.
Creation of the service user and verification of its effective roles are blocked
until a native 1C management route is available. No COM/browser bypass was used.

Run local tests:

```powershell
.venv/Scripts/python.exe -m unittest discover -s tests -p 'test_catalog_http*.py' -v
```
