"""Audit middleware: one mcp.tool_call event per tool call."""

import logging

from asgiref.sync import sync_to_async
from django.db import close_old_connections, connection
from fastmcp.exceptions import ToolError, ValidationError
from fastmcp.server.dependencies import get_http_request
from fastmcp.server.middleware import Middleware

from apps.audit.context import reset_context, set_context
from apps.audit.metadata import returned_ids
from apps.audit.models import AuditEvent
from apps.audit.services import record
from apps.mcp.auth import current_token
from apps.mcp.tools import PROJECT_NOT_FOUND

logger = logging.getLogger(__name__)

GENERIC_ERROR = "The tool call failed unexpectedly."


class AuditMiddleware(Middleware):
    async def on_call_tool(self, context, call_next):
        name = context.message.name
        try:
            request = get_http_request()
        except RuntimeError:
            request = None  # in-memory client
        try:
            pat = await sync_to_async(current_token)()
        except ToolError:
            pat = None

        holder = {"project": None, "returned_ids": []}
        context_token = set_context(
            source=AuditEvent.Source.MCP,
            actor=pat.user if pat else None,
            token=pat,
            ip=request.client.host if request and request.client else "",
            user_agent=(request.headers.get("user-agent", "")[:200] if request else ""),
            mcp_call=holder,
        )
        outcome = AuditEvent.Outcome.SUCCESS
        error = None
        try:
            result = await call_next(context)
        except ValidationError as validation_error:
            # Argument mistakes come back to the caller verbatim: agents need
            # them to self-correct, and they leak nothing.
            outcome = AuditEvent.Outcome.FAILED
            error = validation_error
        except ToolError as tool_error:
            if str(tool_error) == PROJECT_NOT_FOUND:
                outcome = AuditEvent.Outcome.DENIED
                error = tool_error
            elif tool_error.__cause__ is None:
                # A ToolError the tool raised on purpose: the agent sees it.
                outcome = AuditEvent.Outcome.FAILED
                error = tool_error
            else:
                # FastMCP wrapped an internal error and echoed its text; log
                # the real one and hand the agent a generic message instead.
                logger.exception(
                    "MCP tool %s raised an unexpected error.",
                    name,
                    exc_info=tool_error.__cause__,
                )
                outcome = AuditEvent.Outcome.FAILED
                error = ToolError(GENERIC_ERROR)
        except Exception:
            logger.exception("MCP tool %s raised an unexpected error.", name)
            outcome = AuditEvent.Outcome.FAILED
            error = ToolError(GENERIC_ERROR)

        try:
            await sync_to_async(_record_call)(name, outcome, holder)
        finally:
            reset_context(context_token)
        if error is not None:
            raise error
        return result


def _record_call(name, outcome, holder):
    close_old_connections()
    try:
        record(
            "mcp.tool_call",
            project=holder["project"],
            outcome=outcome,
            metadata={"tool": name, **returned_ids(*holder["returned_ids"])},
        )
    finally:
        # shortcut: keep no connection open on the shared worker thread.
        connection.close()
