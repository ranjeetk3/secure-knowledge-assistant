"""MCP server exposing search_knowledge, get_document_section and list_sources.

The caller's team comes from the API key, never from tool arguments or the question:
  * HTTP (streamable): send `Authorization: Bearer <key>` or `X-API-Key: <key>`. A middleware
    authenticates every request and answers 401 for a missing, wrong or revoked key.
  * stdio (for Claude Desktop): set SKA_API_KEY in the server's environment.

Run:  python -m ska.mcp_server --http [--port 8001]      or      python -m ska.mcp_server --stdio
"""
from __future__ import annotations

import json
import os
import sys

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from .auth import Principal, extract_key
from .service import KnowledgeService

# Every request needs an API key, so DNS-rebinding protection (meant for unauthenticated localhost
# servers) is not needed, and it would block requests that arrive under a container hostname.
mcp = FastMCP("secure-knowledge-assistant", stateless_http=True, json_response=True,
              transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

_svc: KnowledgeService | None = None
_stdio_principal: Principal | None = None


def service() -> KnowledgeService:
    global _svc
    if _svc is None:
        _svc = KnowledgeService()
    return _svc


class Unauthorized(Exception):
    pass


def _principal(ctx: Context) -> Principal:
    req = getattr(ctx.request_context, "request", None)
    p = req.scope.get("ska_principal") if req is not None else _stdio_principal
    if p is None:
        raise Unauthorized()
    return p


@mcp.tool()
def search_knowledge(query: str, ctx: Context, top_k: int = 5) -> dict:
    """Search company documents you are allowed to read. Returns matching sections with document,
    section, version and text. If nothing relevant is found the result says so."""
    return service().search_knowledge(_principal(ctx), query, top_k)


@mcp.tool()
def get_document_section(doc_id: str, section: str, ctx: Context) -> dict:
    """Return the full text of one section of a document, by document id and section id, heading
    or number (for example "all-employee-handbook", "5.3")."""
    return service().get_document_section(_principal(ctx), doc_id, section)


@mcp.tool()
def list_sources(ctx: Context) -> dict:
    """List the documents (and their sections) you are allowed to search."""
    return service().list_sources(_principal(ctx))


class AuthMiddleware:
    """Pure ASGI middleware: authenticate each HTTP request by API key, 401 otherwise."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] == "/health":
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        svc = service()
        principal = svc.authenticate(extract_key(headers))
        if principal is None:
            body = b""
            while True:   # read the body only to log which tool was attempted
                msg = await receive()
                body += msg.get("body", b"")
                if not msg.get("more_body"):
                    break
            tool = "mcp"
            try:
                data = json.loads(body or b"{}")
                tool = (data.get("params") or {}).get("name") if data.get("method") == "tools/call" \
                    else data.get("method", "mcp")
            except Exception:
                pass
            svc.log_unauthorized(str(tool or "mcp"))
            payload = json.dumps({"error": "unauthorized", "message": "Invalid or missing API key"}).encode()
            await send({"type": "http.response.start", "status": 401, "headers": [
                (b"content-type", b"application/json"), (b"www-authenticate", b"Bearer"),
                (b"content-length", str(len(payload)).encode())]})
            await send({"type": "http.response.body", "body": payload})
            return
        scope["ska_principal"] = principal
        await self.app(scope, receive, send)


def http_app():
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    app = mcp.streamable_http_app()
    app.routes.append(Route("/health", lambda request: JSONResponse({"status": "ok"})))
    app.add_middleware(AuthMiddleware)
    return app


def main(argv: list[str]) -> None:
    global _stdio_principal
    if "--stdio" in argv:
        _stdio_principal = service().authenticate(os.environ.get("SKA_API_KEY"))
        if _stdio_principal is None:
            print("SKA_API_KEY is missing, invalid or revoked", file=sys.stderr)
            sys.exit(1)
        mcp.run(transport="stdio")
    else:
        import uvicorn

        port = int(argv[argv.index("--port") + 1]) if "--port" in argv else int(os.environ.get("SKA_MCP_PORT", "8001"))
        uvicorn.run(http_app(), host=os.environ.get("SKA_HOST", "0.0.0.0"), port=port)


if __name__ == "__main__":
    main(sys.argv[1:])
