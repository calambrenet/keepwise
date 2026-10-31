from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Prefetch
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from apps.context.context import render_context_markdown
from apps.context.forms import DecisionForm, RuleForm
from apps.context.models import Decision, Rule
from apps.context.permissions import can_manage, can_manage_rule, can_propose
from apps.context.services import (
    approve_decision,
    create_decision,
    create_rule,
    reject_decision,
    set_rule_status,
    update_decision,
    update_rule,
)
from apps.projects.models import Client
from apps.projects.views import visible_projects


def project_for_user(request, client_slug, project_slug):
    return get_object_or_404(
        visible_projects(request.user),
        client__slug=client_slug,
        slug=project_slug,
    )


def rule_for_user(request, pk):
    rule = get_object_or_404(
        Rule.objects.select_related("client", "project__client", "author"), pk=pk
    )
    if rule.project_id:
        if not visible_projects(request.user).filter(pk=rule.project_id).exists():
            raise Http404
    elif not request.user.is_admin:
        raise PermissionDenied
    return rule


def rule_list(request):
    if not request.user.is_admin:
        raise PermissionDenied
    clients = Client.objects.order_by("name").prefetch_related(
        Prefetch("rules", queryset=Rule.objects.filter(project__isnull=True))
    )
    return render(
        request,
        "context/rule_list.html",
        {
            "company_rules": Rule.objects.filter(
                client__isnull=True, project__isnull=True
            ),
            "clients": clients,
        },
    )


def rule_create(request):
    if not request.user.is_admin:
        raise PermissionDenied
    client = (
        get_object_or_404(Client, slug=request.GET["client"])
        if "client" in request.GET
        else None
    )
    form = RuleForm(request.POST or None)
    if form.is_valid():
        rule = create_rule(
            user=request.user,
            client=client,
            title=form.cleaned_data["title"],
            content=form.cleaned_data["content"],
            order=form.cleaned_data["order"],
        )
        messages.success(request, _("Rule created."))
        return redirect("rule_detail", pk=rule.pk)
    return render(
        request,
        "context/rule_form.html",
        {"form": form, "client": client},
    )


def project_rule_create(request, client_slug, project_slug):
    project = project_for_user(request, client_slug, project_slug)
    if not can_propose(request.user, project):
        raise PermissionDenied
    form = RuleForm(request.POST or None)
    if form.is_valid():
        rule = create_rule(
            user=request.user,
            project=project,
            title=form.cleaned_data["title"],
            content=form.cleaned_data["content"],
            order=form.cleaned_data["order"],
        )
        messages.success(request, _("Rule created."))
        return redirect("rule_detail", pk=rule.pk)
    return render(
        request,
        "context/rule_form.html",
        {"form": form, "project": project},
    )


def rule_detail(request, pk):
    rule = rule_for_user(request, pk)
    if (
        rule.project_id
        and not visible_projects(request.user).filter(pk=rule.project_id).exists()
    ):
        raise Http404
    return render(
        request,
        "context/rule_detail.html",
        {
            "rule": rule,
            "can_manage_rule": can_manage_rule(request.user, rule),
            "can_approve": not rule.project or can_manage(request.user, rule.project),
        },
    )


def rule_edit(request, pk):
    rule = rule_for_user(request, pk)
    if not can_manage_rule(request.user, rule):
        raise PermissionDenied
    form = RuleForm(request.POST or None, instance=rule)
    if form.is_valid():
        rule.refresh_from_db()
        update_rule(rule, user=request.user, **form.cleaned_data)
        messages.success(request, _("Rule updated."))
        return redirect("rule_detail", pk=rule.pk)
    return render(request, "context/rule_form.html", {"form": form, "rule": rule})


def rule_status(request, pk, action):
    if request.method != "POST":
        raise Http404
    rule = rule_for_user(request, pk)
    status = Rule.Status.ACTIVE if action == "approve" else Rule.Status.ARCHIVED
    set_rule_status(rule, status, user=request.user)
    message = _("Rule approved.") if action == "approve" else _("Rule archived.")
    messages.success(request, message)
    return redirect("rule_detail", pk=rule.pk)


def decision_list(request, client_slug, project_slug):
    project = project_for_user(request, client_slug, project_slug)
    decisions = list(
        project.decisions.select_related("author", "supersedes").prefetch_related(
            Prefetch(
                "superseded_by",
                queryset=Decision.objects.filter(status=Decision.Status.APPROVED),
                to_attr="replacements",
            )
        )
    )
    return render(
        request,
        "context/decision_list.html",
        {
            "project": project,
            "approved": [d for d in decisions if d.status == Decision.Status.APPROVED],
            "proposed": [d for d in decisions if d.status == Decision.Status.PROPOSED],
            "rejected": [d for d in decisions if d.status == Decision.Status.REJECTED],
            "superseded": [
                d for d in decisions if d.status == Decision.Status.SUPERSEDED
            ],
            "can_propose": can_propose(request.user, project),
        },
    )


def decision_for_user(request, pk):
    decision = get_object_or_404(
        Decision.objects.select_related("project__client", "author", "supersedes"),
        pk=pk,
    )
    if not visible_projects(request.user).filter(pk=decision.project_id).exists():
        raise Http404
    return decision


def decision_create(request, client_slug, project_slug):
    project = project_for_user(request, client_slug, project_slug)
    if not can_propose(request.user, project):
        raise PermissionDenied
    form = DecisionForm(request.POST or None, project=project)
    if form.is_valid():
        decision = create_decision(
            user=request.user,
            project=project,
            text=form.cleaned_data["text"],
            reason=form.cleaned_data["reason"],
            origin=form.cleaned_data["origin"],
            decided_on=form.cleaned_data["decided_on"],
            supersedes=form.cleaned_data["supersedes"],
        )
        messages.success(request, _("Decision recorded."))
        return redirect("decision_detail", pk=decision.pk)
    return render(
        request,
        "context/decision_form.html",
        {"form": form, "project": project},
    )


def decision_detail(request, pk):
    decision = decision_for_user(request, pk)
    decision.replacements = decision.superseded_by.filter(
        status=Decision.Status.APPROVED
    ).select_related("project")
    return render(
        request,
        "context/decision_detail.html",
        {
            "decision": decision,
            "can_edit": decision.status == Decision.Status.PROPOSED
            and (
                can_manage(request.user, decision.project)
                or decision.author_id == request.user.pk
            ),
            "can_manage": can_manage(request.user, decision.project),
        },
    )


def decision_edit(request, pk):
    decision = decision_for_user(request, pk)
    if decision.status != Decision.Status.PROPOSED or not (
        can_manage(request.user, decision.project)
        or decision.author_id == request.user.pk
    ):
        raise PermissionDenied
    form = DecisionForm(
        request.POST or None, instance=decision, project=decision.project
    )
    if form.is_valid():
        update_decision(decision, user=request.user, **form.cleaned_data)
        messages.success(request, _("Decision updated."))
        return redirect("decision_detail", pk=decision.pk)
    return render(
        request,
        "context/decision_form.html",
        {"form": form, "project": decision.project, "decision": decision},
    )


def decision_action(request, pk, action):
    if request.method != "POST":
        raise Http404
    decision = decision_for_user(request, pk)
    if action == "approve":
        approve_decision(decision, user=request.user)
        messages.success(request, _("Decision approved."))
    else:
        reject_decision(decision, user=request.user)
        messages.success(request, _("Decision rejected."))
    return redirect("decision_detail", pk=decision.pk)


def project_context_preview(request, client_slug, project_slug):
    project = project_for_user(request, client_slug, project_slug)
    markdown = render_context_markdown(project)
    return render(
        request,
        "context/project_context_preview.html",
        {"project": project, "markdown": markdown},
    )
