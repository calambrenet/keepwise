import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from apps.audit.models import AuditEvent
from apps.context.models import Decision, Rule, RuleRevision
from apps.context.services import (
    approve_decision,
    create_decision,
    create_rule,
    reject_decision,
    set_rule_status,
    update_decision,
    update_rule,
)
from apps.projects.models import Client, Membership, Project


def test_rule_cannot_have_both_client_and_project(project):
    with pytest.raises(IntegrityError), transaction.atomic():
        Rule.objects.create(
            client=project.client,
            project=project,
            author=None,
            title="Invalid",
            content="Invalid scope",
        )


def test_for_project_returns_active_rules_by_level_and_order(project, admin):
    other_client = Client.objects.create(name="Other", slug="other")
    other_project = Project.objects.create(
        client=other_client, name="Other project", slug="other-project"
    )
    rules = [
        Rule.objects.create(
            author=admin, title="Company B", content="", order=20, status="active"
        ),
        Rule.objects.create(
            author=admin, title="Company A", content="", order=10, status="active"
        ),
        Rule.objects.create(
            client=project.client,
            author=admin,
            title="Client",
            content="",
            status="active",
        ),
        Rule.objects.create(
            project=project, author=admin, title="Project", content="", status="active"
        ),
        Rule.objects.create(
            client=other_client,
            author=admin,
            title="Other client",
            content="",
            status="active",
        ),
        Rule.objects.create(
            project=project,
            author=admin,
            title="Proposed",
            content="",
            status="proposed",
        ),
        Rule.objects.create(
            project=other_project,
            author=admin,
            title="Other project",
            content="",
            status="active",
        ),
    ]

    assert list(Rule.objects.for_project(project)) == [
        rules[1],
        rules[0],
        rules[2],
        rules[3],
    ]


def test_create_rule_uses_author_role(
    admin, member, lead, project, lead_membership, member_membership
):
    company = create_rule(user=admin, title="Company", content="")
    client_rule = create_rule(
        user=admin, client=project.client, title="Client", content=""
    )
    proposed = create_rule(user=member, project=project, title="Proposed", content="")
    active = create_rule(user=lead, project=project, title="Active", content="")

    assert company.status == Rule.Status.ACTIVE
    assert client_rule.status == Rule.Status.ACTIVE
    assert proposed.status == Rule.Status.PROPOSED
    assert active.status == Rule.Status.ACTIVE


def test_active_rule_edit_creates_previous_revision(
    admin, lead, project, lead_membership
):
    rule = create_rule(user=lead, project=project, title="Before", content="Old")

    update_rule(rule, user=lead, title="After", content="New")

    revision = RuleRevision.objects.get(rule=rule)
    assert (revision.version, revision.title, revision.content, revision.author) == (
        1,
        "Before",
        "Old",
        lead,
    )
    assert (rule.version, rule.title, rule.content) == (2, "After", "New")


def test_proposed_rule_edit_does_not_create_revision(
    member, project, member_membership
):
    rule = create_rule(user=member, project=project, title="Before", content="Old")

    update_rule(rule, user=member, title="After", content="New")

    assert rule.version == 1
    assert not rule.revisions.exists()


def test_rule_status_transitions(
    admin, lead, member, project, lead_membership, member_membership
):
    proposed = create_rule(user=member, project=project, title="Proposal", content="")
    active = create_rule(user=lead, project=project, title="Active", content="")

    with pytest.raises(PermissionDenied):
        set_rule_status(proposed, Rule.Status.ACTIVE, user=member)
    set_rule_status(proposed, Rule.Status.ACTIVE, user=lead)
    set_rule_status(active, Rule.Status.ARCHIVED, user=lead)

    assert proposed.status == Rule.Status.ACTIVE
    assert active.status == Rule.Status.ARCHIVED
    with pytest.raises(ValidationError):
        set_rule_status(active, Rule.Status.ACTIVE, user=lead)


def test_create_decision_uses_author_role(
    member, lead, project, lead_membership, member_membership
):
    proposal = create_decision(user=member, project=project, text="Proposal")
    approved = create_decision(user=lead, project=project, text="Decision")

    assert proposal.status == Decision.Status.PROPOSED
    assert approved.status == Decision.Status.APPROVED


def test_approve_reject_and_supersede_decisions(admin, lead, project, lead_membership):
    old = create_decision(user=lead, project=project, text="Old")
    replacement = create_decision(user=admin, project=project, text="Replacement")
    replacement.status = Decision.Status.PROPOSED
    replacement.supersedes = old
    replacement.save(update_fields=["status", "supersedes"])

    approve_decision(replacement, user=lead)

    old.refresh_from_db()
    replacement.refresh_from_db()
    assert old.status == Decision.Status.SUPERSEDED
    assert replacement.status == Decision.Status.APPROVED

    proposal = Decision.objects.create(project=project, text="No", status="proposed")
    reject_decision(proposal, user=lead)
    proposal.refresh_from_db()
    assert proposal.status == Decision.Status.REJECTED


def test_supersession_requires_approved_decision_from_same_project(
    lead, project, lead_membership
):
    other_client = Client.objects.create(name="Other", slug="other")
    other_project = Project.objects.create(
        client=other_client, name="Other project", slug="other-project"
    )
    Membership.objects.create(
        user=lead, project=other_project, role=Membership.Role.LEAD
    )
    old = create_decision(user=lead, project=other_project, text="Other")
    replacement = Decision.objects.create(
        project=project,
        text="Replacement",
        status=Decision.Status.PROPOSED,
        supersedes=old,
    )

    with pytest.raises(ValidationError):
        approve_decision(replacement, user=lead)

    old.refresh_from_db()
    replacement.refresh_from_db()
    assert old.status == Decision.Status.APPROVED
    assert replacement.status == Decision.Status.PROPOSED


def test_auto_approved_replacement_retires_superseded_decision(
    lead, project, lead_membership
):
    old = create_decision(user=lead, project=project, text="Old")

    replacement = create_decision(
        user=lead, project=project, text="Replacement", supersedes=old
    )

    old.refresh_from_db()
    assert replacement.status == Decision.Status.APPROVED
    assert old.status == Decision.Status.SUPERSEDED


def test_proposed_replacement_keeps_superseded_decision_in_force(
    lead, member, project, lead_membership
):
    Membership.objects.create(user=member, project=project)
    old = create_decision(user=lead, project=project, text="Old")

    create_decision(user=member, project=project, text="Proposal", supersedes=old)

    old.refresh_from_db()
    assert old.status == Decision.Status.APPROVED


def test_approval_keeps_decision_date(lead, member, project, lead_membership):
    from datetime import date

    Membership.objects.create(user=member, project=project)
    proposal = create_decision(
        user=member, project=project, text="Proposal", decided_on=date(2026, 9, 12)
    )

    approve_decision(proposal, user=lead)

    proposal.refresh_from_db()
    assert proposal.decided_on == date(2026, 9, 12)


def test_reject_uses_current_state_not_stale_instance(
    lead, member, project, lead_membership
):
    Membership.objects.create(user=member, project=project)
    proposal = create_decision(user=member, project=project, text="Proposal")
    stale = Decision.objects.get(pk=proposal.pk)
    approve_decision(proposal, user=lead)

    with pytest.raises(ValidationError):
        reject_decision(stale, user=lead)

    proposal.refresh_from_db()
    assert proposal.status == Decision.Status.APPROVED


def test_rule_writes_are_audited_without_content(admin, project):
    rule = create_rule(
        user=admin,
        project=project,
        title="Private rule title",
        content="Private rule content",
    )
    update_rule(
        rule,
        user=admin,
        title="Updated private title",
        content="Updated private content",
        order=2,
    )
    set_rule_status(rule, Rule.Status.ARCHIVED, user=admin)

    events = list(AuditEvent.objects.order_by("pk"))
    assert [event.action for event in events] == [
        "rule.create",
        "rule.update",
        "rule.archive",
    ]
    assert events[1].metadata == {
        "changed_fields": ["content", "order", "title"],
        "version": 2,
    }
    assert events[2].metadata == {
        "from": Rule.Status.ACTIVE,
        "to": Rule.Status.ARCHIVED,
    }
    assert all(event.actor == admin and event.project == project for event in events)
    assert all(
        "Private" not in str(event.metadata)
        and "Updated private" not in str(event.metadata)
        for event in events
    )


def test_decision_writes_and_supersession_are_audited_without_content(
    lead, member, project, lead_membership, member_membership
):
    old = create_decision(user=lead, project=project, text="Private old decision")
    replacement = create_decision(
        user=member,
        project=project,
        text="Private proposed decision",
        supersedes=old,
    )
    update_decision(
        replacement,
        user=member,
        text="Updated private decision",
        reason="Private reason",
        origin=Decision.Origin.MEETING,
        decided_on=replacement.decided_on,
        supersedes=old,
    )
    approve_decision(replacement, user=lead)
    rejected = create_decision(
        user=member, project=project, text="Another private decision"
    )
    reject_decision(rejected, user=lead)

    events = list(AuditEvent.objects.order_by("pk"))
    assert [event.action for event in events] == [
        "decision.create",
        "decision.create",
        "decision.update",
        "decision.supersede",
        "decision.approve",
        "decision.create",
        "decision.reject",
    ]
    assert events[2].metadata == {
        "changed_fields": ["origin", "reason", "text"],
    }
    assert events[3].object_id == str(old.pk)
    assert events[3].metadata == {
        "from": Decision.Status.APPROVED,
        "to": Decision.Status.SUPERSEDED,
        "superseded_by": replacement.pk,
    }
    assert events[4].object_id == str(replacement.pk)
    assert events[4].metadata == {
        "from": Decision.Status.PROPOSED,
        "to": Decision.Status.APPROVED,
    }
    assert events[6].metadata == {
        "from": Decision.Status.PROPOSED,
        "to": Decision.Status.REJECTED,
    }
    assert all(event.project == project for event in events)
    assert all(
        "Private" not in str(event.metadata)
        and "Updated private" not in str(event.metadata)
        for event in events
    )


def test_rule_status_transition_uses_current_database_status(
    lead, member, project, lead_membership, member_membership
):
    rule = create_rule(user=member, project=project, title="Rule", content="")
    stale = Rule.objects.get(pk=rule.pk)
    set_rule_status(rule, Rule.Status.ARCHIVED, user=lead)

    with pytest.raises(ValidationError):
        set_rule_status(stale, Rule.Status.ACTIVE, user=lead)
    assert Rule.objects.get(pk=rule.pk).status == Rule.Status.ARCHIVED
