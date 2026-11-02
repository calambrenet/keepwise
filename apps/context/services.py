from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.access.policy import can, require
from apps.context.models import Decision, Rule, RuleRevision


def create_rule(*, user, title, content, order=0, client=None, project=None):
    if client and project:
        raise ValidationError("A rule cannot belong to both a client and a project.")
    if project is None:
        require(user, "rules.manage_shared")
    else:
        require(user, "project.propose", project)
    status = (
        Rule.Status.ACTIVE
        if project is None or can(user, "project.approve", project)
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
    require(user, "rule.edit", rule)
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
    require(user, "rule.change_status", rule)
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
    require(user, "project.propose", project)
    if supersedes and (
        supersedes.project_id != project.pk
        or supersedes.status != Decision.Status.APPROVED
    ):
        raise ValidationError(
            "Only an approved decision of this project can be superseded."
        )
    status = (
        Decision.Status.APPROVED
        if can(user, "project.approve", project)
        else Decision.Status.PROPOSED
    )
    with transaction.atomic():
        decision = Decision.objects.create(
            project=project,
            text=text,
            reason=reason,
            origin=origin,
            author=user,
            status=status,
            decided_on=decided_on or timezone.localdate(),
            supersedes=supersedes,
        )
        if status == Decision.Status.APPROVED:
            _retire_superseded(decision)
    return decision


def update_decision(
    decision, *, user, text, reason, origin, decided_on, supersedes=None
):
    require(user, "decision.edit", decision)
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


def _retire_superseded(decision):
    """Mark the decision this one replaces as superseded; call inside a transaction."""
    if not decision.supersedes_id:
        return
    old_decision = Decision.objects.select_for_update().get(pk=decision.supersedes_id)
    if (
        old_decision.project_id != decision.project_id
        or old_decision.status != Decision.Status.APPROVED
    ):
        raise ValidationError(
            "Only an approved decision of this project can be superseded."
        )
    old_decision.status = Decision.Status.SUPERSEDED
    old_decision.save(update_fields=["status", "updated_at"])


@transaction.atomic
def approve_decision(decision, *, user):
    require(user, "decision.change_status", decision)
    decision = Decision.objects.select_for_update().get(pk=decision.pk)
    if decision.status != Decision.Status.PROPOSED:
        raise ValidationError("Only proposed decisions can be approved.")
    _retire_superseded(decision)
    decision.status = Decision.Status.APPROVED
    decision.save(update_fields=["status", "updated_at"])
    return decision


@transaction.atomic
def reject_decision(decision, *, user):
    require(user, "decision.change_status", decision)
    decision = Decision.objects.select_for_update().get(pk=decision.pk)
    if decision.status != Decision.Status.PROPOSED:
        raise ValidationError("Only proposed decisions can be rejected.")
    decision.status = Decision.Status.REJECTED
    decision.save(update_fields=["status", "updated_at"])
    return decision
