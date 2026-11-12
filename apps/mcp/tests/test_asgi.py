import pytest
from django.contrib.auth import get_user_model


@pytest.fixture
def asgi_user(transactional_db):
    # transactional_db: the login view runs on an asgiref worker thread,
    # which only sees committed rows (the db fixture's transaction lives
    # on the main thread).
    return get_user_model().objects.create_user(
        email="asgi@example.com", password="asgi-pass-123"
    )


async def test_panel_page_renders_for_signed_in_user(asgi_http, asgi_user):
    async with asgi_http() as client:
        login_page = await client.get("/accounts/login/")
        assert login_page.status_code == 200
        await client.post(
            "/accounts/login/",
            data={
                "csrfmiddlewaretoken": login_page.cookies["csrftoken"],
                "username": "asgi@example.com",
                "password": "asgi-pass-123",
            },
            headers={"Referer": "http://testserver/accounts/login/"},
        )

        response = await client.get("/")

    assert response.status_code == 200


async def test_static_files_are_served_in_debug(asgi_http):
    async with asgi_http() as client:
        response = await client.get("/static/panel/js/htmx-2.0.10.min.js")

    assert response.status_code == 200


@pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
async def test_mcp_paths_reach_the_mcp_app_without_redirect(asgi_http, path):
    async with asgi_http() as client:
        response = await client.post(
            path,
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            headers={"Accept": "application/json, text/event-stream"},
        )

    # Auth is mandatory now: both path forms reach the MCP app (no redirect)
    # and are rejected with 401 before the transport handshake.
    assert response.status_code == 401
    assert "location" not in response.headers
