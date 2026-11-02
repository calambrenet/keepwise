from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_http_methods

from apps.access.policy import require, visible_projects
from apps.audit.metadata import changed_fields
from apps.audit.services import record
from apps.projects.models import Client
from apps.search.engine import (
    EngineAuthError,
    EngineConnectionError,
    EngineError,
    EngineNotConfiguredError,
    EngineTimeoutError,
    get_engine,
)
from apps.search.forms import ClientSearchSourcesForm, ProjectSearchSourcesForm


def _edit_sources(request, obj, form_class, *, action, template_name):
    try:
        collections = get_engine().list_collections()
        engine_available = True
    except EngineError:
        collections = []
        engine_available = False

    initial = {"search_collections": obj.search_collections}
    fields = ["search_collections"]
    if hasattr(obj, "ingestion_target"):
        initial["ingestion_target"] = obj.ingestion_target or None
        fields.append("ingestion_target")

    form = form_class(
        request.POST if request.method == "POST" and engine_available else None,
        collections=collections,
        current=obj.search_collections,
        disabled=not engine_available,
        initial=initial,
    )
    if request.method == "POST" and engine_available and form.is_valid():
        updates = {
            field: form.cleaned_data[field]
            for field in fields
            if form.cleaned_data[field] != getattr(obj, field)
        }
        if updates:
            with transaction.atomic():
                for field, value in updates.items():
                    setattr(obj, field, value)
                obj.save(update_fields=list(updates))
                record(action, obj=obj, metadata=changed_fields(*updates))
        messages.success(request, _("Search sources saved."))
        return redirect(request.path)

    return render(
        request,
        template_name,
        {"object": obj, "form": form, "engine_available": engine_available},
    )


@require_http_methods(["GET", "POST"])
def client_search_sources(request, slug):
    require(request.user, "clients.manage")
    client = get_object_or_404(Client, slug=slug)
    return _edit_sources(
        request,
        client,
        ClientSearchSourcesForm,
        action="client.search_sources_update",
        template_name="search/client_sources.html",
    )


@require_http_methods(["GET", "POST"])
def project_search_sources(request, client_slug, project_slug):
    project = get_object_or_404(
        visible_projects(request.user).select_related("client"),
        client__slug=client_slug,
        slug=project_slug,
    )
    require(request.user, "project.edit", project)
    return _edit_sources(
        request,
        project,
        ProjectSearchSourcesForm,
        action="project.search_sources_update",
        template_name="search/project_sources.html",
    )


@require_GET
def search_engine_status(request):
    require(request.user, "search.view_status")
    try:
        get_engine().check()
        status = "connected"
    except EngineNotConfiguredError:
        status = "not_configured"
    except EngineAuthError:
        status = "auth_failed"
    except EngineTimeoutError:
        status = "timeout"
    except EngineConnectionError:
        status = "unreachable"
    except EngineError:
        status = "error"
    return render(request, "search/_engine_status.html", {"status": status})
