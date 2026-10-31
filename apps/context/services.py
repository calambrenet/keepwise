from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.context.models import Decision, Rule, RuleRevision
from apps.context.permissions import (
    can_manage,
    can_manage_rule,
    can_propose,
    project_role,
)


def create_rule(*, user, title, content, order=0, client=None, project=None):
    if client and project:
        raise ValidationError("A rule cannot belong to both a client and a project.")
    if project is None and not user.is_admin:
        raise PermissionDenied
    if project is not None and not can_propose(user, project):
        raise PermissionDenied
    status = (
        Rule.Status.ACTIVE
        if project is None or project_role(user, project) in {"admin", "lead"}
        else Rule.Status.PROPOSED
    )
    return Rule.objects.create(
        author=user,
        title=title,
        content=content,
        order=order,
        client=client,
        project=project,
        status=status,
    )


def update_rule(rule, *, user, title, content, order=None):
    if not can_manage_rule(user, rule):
        raise PermissionDenied
    changed = rule.title != title or rule.content != content
    if rule.status == Rule.Status.ACTIVE and changed:
        RuleRevision.objects.create(
            rule=rule,
            version=rule.version,
            title=rule.title,
            content=rule.content,
            author=user,
        )
        rule.version += 1
    rule.title = title
    rule.content = content
    if order is not None:
        rule.order = order
    rule.save(update_fields=["title", "content", "order", "version", "updated_at"])
    return rule


def set_rule_status(rule, status, *, user):
    if not can_manage_rule(user, rule) or (
        rule.project_id and not can_manage(user, rule.project)
    ):
        raise PermissionDenied
    transitions = {
        Rule.Status.PROPOSED: {Rule.Status.ACTIVE, Rule.Status.ARCHIVED},
        Rule.Status.ACTIVE: {Rule.Status.ARCHIVED},
        Rule.Status.ARCHIVED: set(),
    }
    if status not in transitions[rule.status]:
        raise ValidationError("Invalid rule status transition.")
    rule.status = status
    rule.save(update_fields=["status", "updated_at"])
    return rule


def create_decision(
    *,
    user,
    project,
    text,
    reason="",
    origin=Decision.Origin.MANUAL,
    decided_on=None,
    supersedes=None,
):
    if not can_propose(user, project):
        raise PermissionDenied
    if supersedes and (
        supersedes.project_id != project.pk
        or supersedes.status != Decision.Status.APPROVED
    ):
        raise ValidationError(
            "Only an approved decision of this project can be superseded."
        )
    status = (
        Decision.Status.APPROVED
        if project_role(user, project) in {"admin", "lead"}
        else Decision.Status.PROPOSED
    )
    return Decision.objects.create(
        project=project,
        text=text,
        reason=reason,
        origin=origin,
        author=user,
        status=status,
        decided_on=decided_on or timezone.localdate(),
        supersedes=supersedes,
    )


def update_decision(
    decision, *, user, text, reason, origin, decided_on, supersedes=None
):
    if decision.status != Decision.Status.PROPOSED or not (
        can_manage(user, decision.project) or decision.author_id == user.pk
    ):
        raise PermissionDenied
    if supersedes and (
        supersedes.project_id != decision.project_id
        or supersedes.status != Decision.Status.APPROVED
    ):
        raise ValidationError(
            "Only an approved decision of this project can be superseded."
        )
    decision.text = text
    decision.reason = reason
    decision.origin = origin
    decision.decided_on = decided_on
    decision.supersedes = supersedes
    decision.save(
        update_fields=[
            "text",
            "reason",
            "origin",
            "decided_on",
            "supersedes",
            "updated_at",
        ]
    )
    return decision


@transaction.atomic
def approve_decision(decision, *, user):
    if not can_manage(user, decision.project):
        raise PermissionDenied
    decision = Decision.objects.select_for_update().get(pk=decision.pk)
    if decision.status != Decision.Status.PROPOSED:
        raise ValidationError("Only proposed decisions can be approved.")
    old_decision = None
    if decision.supersedes_id:
        old_decision = Decision.objects.select_for_update().get(
            pk=decision.supersedes_id
        )
        if (
            old_decision.project_id != decision.project_id
            or old_decision.status != Decision.Status.APPROVED
        ):
            raise ValidationError(
                "Only an approved decision of this project can be superseded."
            )
        old_decision.status = Decision.Status.SUPERSEDED
        old_decision.save(update_fields=["status", "updated_at"])
    decision.status = Decision.Status.APPROVED
    decision.decided_on = timezone.localdate()
    decision.save(update_fields=["status", "decided_on", "updated_at"])
    return decision


def reject_decision(decision, *, user):
    if not can_manage(user, decision.project):
        raise PermissionDenied
    if decision.status != Decision.Status.PROPOSED:
        raise ValidationError("Only proposed decisions can be rejected.")
    decision.status = Decision.Status.REJECTED
    decision.save(update_fields=["status", "updated_at"])
    return decision
