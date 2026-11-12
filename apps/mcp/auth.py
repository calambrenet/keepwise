"""Bearer authentication for the MCP server, reusing personal access tokens."""

from asgiref.sync import sync_to_async
from django.db import close_old_connections, connection
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token, get_http_request

from apps.audit.context import reset_context, set_context
from apps.audit.models import AuditEvent
from apps.audit.services import record
from apps.tokens.authentication import authenticate_token
from apps.tokens.models import PersonalAccessToken


class KeepWiseTokenVerifier(TokenVerifier):
    """Verify KeepWise personal access tokens presented as bearer tokens."""

    async def verify_token(self, token: str) -> AccessToken | None:
        pat = await sync_to_async(_authenticate)(token)
        if pat is None:
            # record() writes to the database: keep it off the event loop thread.
            await sync_to_async(self._record_failure)()
            return None
        return AccessToken(
            token=token,
            client_id=pat.prefix,
            scopes=[pat.scope],
            claims={"token_id": pat.pk},
        )

    def _record_failure(self):
        request = None
        try:
            request = get_http_request()
        except RuntimeError:
            pass
        context = {
            "source": AuditEvent.Source.MCP,
            "ip": request.client.host if request and request.client else "",
            "user_agent": (
                request.headers.get("user-agent", "")[:200] if request else ""
            ),
        }
        token = set_context(**context)
        try:
            record(
                "auth.token_failed",
                actor=None,
                outcome=AuditEvent.Outcome.FAILED,
                metadata={"endpoint": "/mcp", "method": "POST"},
            )
        finally:
            reset_context(token)
            connection.close()


def _authenticate(raw):
    close_old_connections()
    try:
        return authenticate_token(raw)
    finally:
        # shortcut: the shared asgiref worker thread would otherwise keep this
        # connection open forever; close it so test databases can drop cleanly.
        connection.close()


def current_token() -> PersonalAccessToken:
    """Reload the personal access token of the current MCP call in this thread."""
    access = get_access_token()
    if access is None or "token_id" not in access.claims:
        raise ToolError("Not authenticated.")
    close_old_connections()
    try:
        pat = (
            PersonalAccessToken.objects.select_related("user")
            .filter(pk=access.claims["token_id"])
            .first()
        )
    finally:
        connection.close()
    if pat is None:
        raise ToolError("Not authenticated.")
    return pat
