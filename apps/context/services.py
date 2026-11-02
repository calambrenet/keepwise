from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.access.policy import can, require
from apps.audit.metadata import changed_fields, status_transition
from apps.audit.services import record
from apps.context.models import Decision, Rule, RuleRevision


@transaction.atomic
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
    rule = Rule.objects.create(
        author=user,
        title=title,
        content=content,
        order=order,
        client=client,
        project=project,
        status=status,
    )
    record(
        "rule.create",
        actor=user,
        obj=rule,
        project=project,
        metadata={"status": status},
    )
    return rule


@transaction.atomic
def update_rule(rule, *, user, title, content, order=None):
    require(user, "rule.edit", rule)
    fields = []
    if rule.title != title:
        fields.append("title")
    if rule.content != content:
        fields.append("content")
    if order is not None and rule.order != order:
        fields.append("order")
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
    record(
        "rule.update",
        actor=user,
        obj=rule,
        metadata={**changed_fields(*fields), "version": rule.version},
    )
    return rule


@transaction.atomic
def set_rule_status(rule, status, *, user):
    require(user, "rule.change_status", rule)
    rule.refresh_from_db(
        fields=["status"], from_queryset=Rule.objects.select_for_update()
    )
    transitions = {
        Rule.Status.PROPOSED: {Rule.Status.ACTIVE, Rule.Status.ARCHIVED},
        Rule.Status.ACTIVE: {Rule.Status.ARCHIVED},
        Rule.Status.ARCHIVED: set(),
    }
    if status not in transitions[rule.status]:
        raise ValidationError("Invalid rule status transition.")
    previous_status = rule.status
    rule.status = status
    rule.save(update_fields=["status", "updated_at"])
    record(
        "rule.approve" if status == Rule.Status.ACTIVE else "rule.archive",
        actor=user,
        obj=rule,
        metadata=status_transition(previous_status, status),
    )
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
            _retire_superseded(decision, user=user)
        record(
            "decision.create",
            actor=user,
            obj=decision,
            metadata={"status": status},
        )
    return decision


@transaction.atomic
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
    fields = [
        field
        for field, current, new in (
            ("text", decision.text, text),
            ("reason", decision.reason, reason),
            ("origin", decision.origin, origin),
            ("decided_on", decision.decided_on, decided_on),
            (
                "supersedes",
                decision.supersedes_id,
                supersedes.pk if supersedes else None,
            ),
        )
        if current != new
    ]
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
    record(
        "decision.update",
        actor=user,
        obj=decision,
        metadata=changed_fields(*fields),
    )
    return decision


def _retire_superseded(decision, *, user):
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
    record(
        "decision.supersede",
        actor=user,
        obj=old_decision,
        metadata={
            **status_transition(Decision.Status.APPROVED, Decision.Status.SUPERSEDED),
            "superseded_by": decision.pk,
        },
    )


@transaction.atomic
def approve_decision(decision, *, user):
    require(user, "decision.change_status", decision)
    decision = Decision.objects.select_for_update().get(pk=decision.pk)
    if decision.status != Decision.Status.PROPOSED:
        raise ValidationError("Only proposed decisions can be approved.")
    _retire_superseded(decision, user=user)
    previous_status = decision.status
    decision.status = Decision.Status.APPROVED
    decision.save(update_fields=["status", "updated_at"])
    record(
        "decision.approve",
        actor=user,
        obj=decision,
        metadata=status_transition(previous_status, decision.status),
    )
    return decision


@transaction.atomic
def reject_decision(decision, *, user):
    require(user, "decision.change_status", decision)
    decision = Decision.objects.select_for_update().get(pk=decision.pk)
    if decision.status != Decision.Status.PROPOSED:
        raise ValidationError("Only proposed decisions can be rejected.")
    previous_status = decision.status
    decision.status = Decision.Status.REJECTED
    decision.save(update_fields=["status", "updated_at"])
    record(
        "decision.reject",
        actor=user,
        obj=decision,
        metadata=status_transition(previous_status, decision.status),
    )
    return decision
