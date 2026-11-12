"""Shared fixtures that run the MCP app's lifespan around the ASGI app.

httpx's ASGITransport never sends lifespan events, and the Streamable HTTP
session manager only works while the MCP app's lifespan is running, so every
test that talks to /mcp over ASGI must enter one of these factories. They are
factories (not async fixtures) so the lifespan is entered and exited inside
the test's own task, which anyio cancel scopes require.
"""

from contextlib import asynccontextmanager

import httpx2
import pytest


def _load_asgi():
    """Import keepwise.asgi with DEBUG on so the dispatcher really wraps
    Django in ASGIStaticFilesHandler (pytest-django forces DEBUG=False)."""
    from django.conf import settings

    saved = settings.DEBUG
    settings.DEBUG = True
    try:
        from keepwise import asgi
    finally:
        settings.DEBUG = saved
    return asgi


@pytest.fixture
def asgi_http():
    """`async with asgi_http() as client:` - raw HTTP over keepwise ASGI."""
    asgi = _load_asgi()

    @asynccontextmanager
    async def _open():
        async with asgi.mcp_application.router.lifespan_context(asgi.mcp_application):
            transport = httpx2.ASGITransport(app=asgi.application)
            async with httpx2.AsyncClient(
                transport=transport, base_url="http://testserver"
            ) as client:
                yield client

    return _open


@pytest.fixture
def mcp_client():
    """`async with mcp_client(token=raw) as client:` - FastMCP client over ASGI.

    With token=None no Authorization header is sent. The FastMCP client needs
    the plain MCP app, so this factory bypasses the project dispatcher.
    """
    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport

    asgi = _load_asgi()

    def httpx_factory(
        headers=None, timeout=None, auth=None, follow_redirects=None, **kwargs
    ):
        return httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=asgi.mcp_application),
            base_url="http://testserver",
            headers=headers,
            timeout=timeout,
            auth=auth,
            follow_redirects=follow_redirects,
            **kwargs,
        )

    @asynccontextmanager
    async def _open(token=None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        transport = StreamableHttpTransport(
            "http://testserver/mcp",
            httpx_client_factory=httpx_factory,
            headers=headers,
        )
        async with asgi.mcp_application.router.lifespan_context(asgi.mcp_application):
            async with Client(transport) as client:
                yield client

    return _open
