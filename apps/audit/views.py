from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils.dateparse import parse_date

from apps.access.policy import require
from apps.audit.models import AuditEvent
from apps.projects.models import Project


def audit_list(request):
    require(request.user, "audit.view")
    events = AuditEvent.objects.select_related("actor", "token", "project")
    filters = request.GET

    actor = filters.get("actor", "").strip()
    action = filters.get("action", "").strip()
    source = filters.get("source", "")
    outcome = filters.get("outcome", "")
    project_id = filters.get("project", "")
    date_from = _parse_date(filters.get("date_from", ""))
    date_to = _parse_date(filters.get("date_to", ""))

    if actor:
        events = events.filter(actor_email__icontains=actor)
    if action:
        events = events.filter(action__icontains=action)
    if source in AuditEvent.Source.values:
        events = events.filter(source=source)
    if outcome in AuditEvent.Outcome.values:
        events = events.filter(outcome=outcome)
    if project_id.isdecimal():
        events = events.filter(project_id=int(project_id))
    if date_from:
        events = events.filter(created_at__date__gte=date_from)
    if date_to:
        events = events.filter(created_at__date__lte=date_to)

    page_obj = Paginator(events.order_by("-created_at"), 50).get_page(
        filters.get("page")
    )
    query = filters.copy()
    query.pop("page", None)
    return render(
        request,
        "audit/audit_list.html",
        {
            "events": page_obj.object_list,
            "page_obj": page_obj,
            "querystring": query.urlencode(),
            "filters": filters,
            "projects": Project.objects.order_by("name"),
            "sources": AuditEvent.Source.choices,
            "outcomes": AuditEvent.Outcome.choices,
        },
    )


def _parse_date(value):
    try:
        return parse_date(value)
    except ValueError:
        return None
