"""
ASGI config for keepwise project.

Serves Django and the KeepWise MCP server as a single ASGI app (D-52):
lifespan and `/mcp` requests go to the FastMCP app, everything else to
Django. The MCP session manager only works while its lifespan runs, so
uvicorn must start this module, not `keepwise.wsgi`.
"""

import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "keepwise.settings.production")

from django.conf import settings  # noqa: E402
from django.core.asgi import get_asgi_application  # noqa: E402

# Build Django first so the app registry is loaded before apps.mcp imports models.
_django_application = get_asgi_application()

from apps.mcp.server import mcp  # noqa: E402

# host_origin_protection is off by default in FastMCP and guards against DNS
# rebinding: only the Host names in ALLOWED_HOSTS are accepted (ports ignored).
mcp_application = mcp.http_app(
    path="/mcp",
    stateless_http=True,
    host_origin_protection=True,
    allowed_hosts=list(settings.ALLOWED_HOSTS),
)

if settings.DEBUG:
    from django.contrib.staticfiles.handlers import (  # noqa: E402
        ASGIStaticFilesHandler,
    )

    _django_application = ASGIStaticFilesHandler(_django_application)


async def application(scope, receive, send):
    if scope["type"] == "lifespan":
        await mcp_application(scope, receive, send)
        return

    if scope["type"] == "http" and _is_mcp_path(scope):
        await mcp_application(scope, receive, send)
        return

    await _django_application(scope, receive, send)


def _is_mcp_path(scope):
    # The MCP app answers "/mcp/" with a 307; clients use both forms, so
    # normalize the path before handing it over.
    if scope["path"].rstrip("/") == "/mcp":
        scope["path"] = "/mcp"
        scope["raw_path"] = b"/mcp"
        return True
    return scope["path"].startswith("/mcp/")
