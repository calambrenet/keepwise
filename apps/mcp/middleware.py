"""Audit middleware: one event per MCP tool call, prompt render or resource read."""

import logging

from asgiref.sync import sync_to_async
from django.db import close_old_connections, connection
from fastmcp.exceptions import (
    NotFoundError,
    PromptError,
    ResourceError,
    ToolError,
    ValidationError,
)
from fastmcp.server.dependencies import get_http_request
from fastmcp.server.middleware import Middleware

from apps.audit.context import reset_context, set_context
from apps.audit.metadata import returned_ids
from apps.audit.models import AuditEvent
from apps.audit.services import record
from apps.mcp.auth import current_token
from apps.mcp.tools import PROJECT_NOT_FOUND

logger = logging.getLogger(__name__)

GENERIC_ERROR = "The request failed unexpectedly."


class AuditMiddleware(Middleware):
    async def on_call_tool(self, context, call_next):
        name = context.message.name
        return await self._audited(
            action="mcp.tool_call",
            label=f"tool {name}",
            metadata={"tool": name},
            error_cls=ToolError,
            include_ids=True,
            context=context,
            call_next=call_next,
        )

    async def on_get_prompt(self, context, call_next):
        name = context.message.name
        return await self._audited(
            action="mcp.prompt_get",
            label=f"prompt {name}",
            metadata={"prompt": name},
            error_cls=PromptError,
            include_ids=False,
            context=context,
            call_next=call_next,
        )

    async def on_read_resource(self, context, call_next):
        return await self._audited(
            action="mcp.resource_read",
            label="resource project_context",
            metadata={"resource": "project_context"},
            error_cls=ResourceError,
            include_ids=False,
            context=context,
            call_next=call_next,
        )

    async def _audited(
        self,
        *,
        action,
        label,
        metadata,
        error_cls,
        include_ids,
        context,
        call_next,
    ):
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
        except NotFoundError as not_found_error:
            if error_cls is ResourceError and str(context.message.uri).startswith(
                "keepwise://projects/"
            ):
                outcome = AuditEvent.Outcome.DENIED
                error = ResourceError(PROJECT_NOT_FOUND)
            else:
                outcome = AuditEvent.Outcome.FAILED
                error = not_found_error
        except (ToolError, PromptError, ResourceError) as mcp_error:
            if str(mcp_error) == PROJECT_NOT_FOUND:
                outcome = AuditEvent.Outcome.DENIED
                error = mcp_error
            elif mcp_error.__cause__ is None:
                # An error raised on purpose: the agent sees it.
                outcome = AuditEvent.Outcome.FAILED
                error = mcp_error
            else:
                # FastMCP wrapped an internal error; log the real one and
                # hand the agent a generic message instead.
                logger.exception(
                    "MCP %s raised an unexpected error.",
                    label,
                    exc_info=mcp_error.__cause__,
                )
                outcome = AuditEvent.Outcome.FAILED
                error = error_cls(GENERIC_ERROR)
        except Exception:
            logger.exception("MCP %s raised an unexpected error.", label)
            outcome = AuditEvent.Outcome.FAILED
            error = error_cls(GENERIC_ERROR)

        event_metadata = (
            {**metadata, **returned_ids(*holder["returned_ids"])}
            if include_ids
            else dict(metadata)
        )
        try:
            await sync_to_async(_record_call)(action, event_metadata, outcome, holder)
        finally:
            reset_context(context_token)
        if error is not None:
            raise error
        return result


def _record_call(action, metadata, outcome, holder):
    close_old_connections()
    try:
        record(
            action,
            project=holder["project"],
            outcome=outcome,
            metadata=metadata,
        )
    finally:
        # shortcut: keep no connection open on the shared worker thread.
        connection.close()
