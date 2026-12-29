from datetime import date

import pytest
from django.urls import reverse

from apps.audit.models import AuditEvent
from apps.context.context import render_agent_instructions
from apps.context.models import Decision, Rule
from apps.context.services import create_decision, create_rule
from apps.projects.forms import ProjectForm
from apps.projects.models import Client, Membership, Project


@pytest.mark.django_db
def test_rule_list_and_global_rule_creation_are_admin_only(client, admin, member):
    client.force_login(admin)
    response = client.get(reverse("rule_list"))
    assert response.status_code == 200
    assert b"Reglas de empresa" in response.content

    client.force_login(member)
    assert client.get(reverse("rule_list")).status_code == 403
    assert client.get(reverse("rule_create")).status_code == 403


@pytest.mark.django_db
def test_member_proposes_rule_and_cannot_approve(client, member, lead, project):
    Membership.objects.create(user=member, project=project)
    client.force_login(member)
    response = client.post(
        reverse(
            "project_rule_create",
            kwargs={"client_slug": "client", "project_slug": "project"},
        ),
        {"title": "Proposal", "content": "Guidance", "order": 0},
    )
    rule = Rule.objects.get(title="Proposal")
    assert response.status_code == 302
    assert rule.status == Rule.Status.PROPOSED
    assert client.post(reverse("rule_approve", args=[rule.pk])).status_code == 403

    Membership.objects.create(user=lead, project=project, role=Membership.Role.LEAD)
    client.force_login(lead)
    response = client.post(
        reverse(
            "project_rule_create",
            kwargs={"client_slug": "client", "project_slug": "project"},
        ),
        {"title": "Lead rule", "content": "Guidance", "order": 0},
    )
    assert response.status_code == 302
    assert Rule.objects.get(title="Lead rule").status == Rule.Status.ACTIVE


@pytest.mark.django_db
def test_project_rule_access_hides_project_from_outsider(client, member, project):
    client.force_login(member)
    response = client.get(
        reverse(
            "project_rule_create",
            kwargs={"client_slug": "client", "project_slug": "project"},
        )
    )
    assert response.status_code == 404


@pytest.mark.django_db
def test_rule_edit_shows_revision_and_archive_removes_rule_from_context(
    client, lead, project
):
    Membership.objects.create(user=lead, project=project, role=Membership.Role.LEAD)
    rule = create_rule(user=lead, project=project, title="Before", content="Old")
    client.force_login(lead)
    response = client.post(
        reverse("rule_edit", args=[rule.pk]),
        {"title": "After", "content": "New", "order": 0},
    )
    assert response.status_code == 302
    response = client.get(reverse("rule_detail", args=[rule.pk]))
    assert response.status_code == 200
    assert b"Old" in response.content

    response = client.post(reverse("rule_archive", args=[rule.pk]))
    assert response.status_code == 302
    response = client.get(
        reverse(
            "project_context_preview",
            kwargs={"client_slug": "client", "project_slug": "project"},
        )
    )
    assert b"After" not in response.content


@pytest.mark.django_db
def test_decision_history_approval_rejection_and_supersession(
    client, member, lead, project
):
    Membership.objects.create(user=member, project=project)
    Membership.objects.create(user=lead, project=project, role=Membership.Role.LEAD)
    client.force_login(member)
    decision_url = reverse(
        "decision_create",
        kwargs={"client_slug": "client", "project_slug": "project"},
    )
    response = client.post(
        decision_url,
        {
            "text": "Proposal",
            "reason": "Reason",
            "origin": Decision.Origin.MANUAL,
            "decided_on": date.today().isoformat(),
            "supersedes": "",
        },
    )
    proposal = Decision.objects.get(text="Proposal")
    assert response.status_code == 302
    assert proposal.status == Decision.Status.PROPOSED
    assert (
        client.post(reverse("decision_approve", args=[proposal.pk])).status_code == 403
    )

    client.force_login(lead)
    assert (
        client.post(reverse("decision_reject", args=[proposal.pk])).status_code == 302
    )
    proposal.refresh_from_db()
    assert proposal.status == Decision.Status.REJECTED

    old = create_decision(user=lead, project=project, text="In force")
    new = create_decision(
        user=member,
        project=project,
        text="Replacement",
        supersedes=old,
    )
    assert client.post(reverse("decision_approve", args=[new.pk])).status_code == 302
    old.refresh_from_db()
    new.refresh_from_db()
    assert old.status == Decision.Status.SUPERSEDED
    assert new.status == Decision.Status.APPROVED
    response = client.get(reverse("decision_detail", args=[old.pk]))
    assert b"Replacement" in response.content


@pytest.mark.django_db
def test_decision_form_excludes_other_project_supersession(client, lead, project):
    other_client = Client.objects.create(name="Other", slug="other")
    other_project = Project.objects.create(
        client=other_client, name="Other project", slug="other-project"
    )
    Membership.objects.create(user=lead, project=project, role=Membership.Role.LEAD)
    Membership.objects.create(
        user=lead, project=other_project, role=Membership.Role.LEAD
    )
    other_decision = create_decision(user=lead, project=other_project, text="Other")
    client.force_login(lead)
    create_url = reverse(
        "decision_create",
        kwargs={"client_slug": "client", "project_slug": "project"},
    )
    response = client.get(create_url)
    assert not list(response.context["form"].fields["supersedes"].queryset)
    response = client.post(
        create_url,
        {
            "text": "Invalid replacement",
            "reason": "",
            "origin": Decision.Origin.MANUAL,
            "decided_on": date.today().isoformat(),
            "supersedes": other_decision.pk,
        },
    )
    assert response.status_code == 200
    assert not Decision.objects.filter(text="Invalid replacement").exists()


@pytest.mark.django_db
def test_project_context_preview_visibility_and_filtered_content(
    client, member, project
):
    Membership.objects.create(user=member, project=project)
    Rule.objects.create(
        project=project, title="Active guidance", content="", status=Rule.Status.ACTIVE
    )
    Rule.objects.create(
        project=project,
        title="Proposed guidance",
        content="",
        status=Rule.Status.PROPOSED,
    )
    Decision.objects.create(
        project=project, text="Approved decision", status=Decision.Status.APPROVED
    )
    Decision.objects.create(
        project=project, text="Pending decision", status=Decision.Status.PROPOSED
    )
    url = reverse(
        "project_context_preview",
        kwargs={"client_slug": "client", "project_slug": "project"},
    )
    client.force_login(member)
    response = client.get(url)
    assert response.status_code == 200
    assert b"Active guidance" in response.content
    assert b"Approved decision" in response.content
    assert b"Proposed guidance" not in response.content
    assert b"Pending decision" not in response.content

    outsider = type(member).objects.create_user(email="outsider@example.com")
    client.force_login(outsider)
    assert client.get(url).status_code == 404


@pytest.mark.django_db
def test_project_form_locks_client_on_edit(project):
    other_client = Client.objects.create(name="Other", slug="other")
    form = ProjectForm(
        {
            "client": other_client.pk,
            "name": project.name,
            "slug": project.slug,
            "description": project.description,
            "stack": project.stack,
            "is_active": project.is_active,
        },
        instance=project,
    )
    assert form.fields["client"].disabled
    assert form.is_valid()
    assert form.cleaned_data["client"] == project.client
    assert form.save().client == project.client


@pytest.mark.django_db
def test_repeated_status_actions_show_error_instead_of_500(client, lead, project):
    Membership.objects.create(user=lead, project=project, role=Membership.Role.LEAD)
    rule = create_rule(user=lead, project=project, title="Rule", content="Body")
    decision = create_decision(user=lead, project=project, text="Decision")
    client.force_login(lead)

    rule_response = client.post(reverse("rule_approve", args=[rule.pk]))
    decision_response = client.post(reverse("decision_reject", args=[decision.pk]))

    assert rule_response.status_code == 302
    assert decision_response.status_code == 302
    rule.refresh_from_db()
    decision.refresh_from_db()
    assert rule.status == Rule.Status.ACTIVE
    assert decision.status == Decision.Status.APPROVED


@pytest.mark.django_db
def test_decision_edit_records_changed_fields(client, member, project):
    Membership.objects.create(user=member, project=project)
    decision = create_decision(user=member, project=project, text="Original")
    client.force_login(member)

    response = client.post(
        reverse("decision_edit", args=[decision.pk]),
        {
            "text": "Edited",
            "reason": decision.reason,
            "origin": decision.origin,
            "decided_on": decision.decided_on.isoformat(),
        },
    )

    assert response.status_code == 302
    event = AuditEvent.objects.get(action="decision.update")
    assert event.metadata == {"changed_fields": ["text"]}


@pytest.mark.django_db
def test_agent_instructions_card_and_download(client, member, project):
    Membership.objects.create(user=member, project=project)
    preview_url = reverse(
        "project_context_preview",
        kwargs={"client_slug": "client", "project_slug": "project"},
    )
    download_url = reverse(
        "project_agents_md",
        kwargs={"client_slug": "client", "project_slug": "project"},
    )

    anon = client.get(download_url)
    assert anon.status_code == 302
    assert reverse("login") in anon["Location"]

    client.force_login(member)
    preview = client.get(preview_url)
    assert preview.status_code == 200
    html = preview.content.decode()
    expected_block = render_agent_instructions(project)
    assert "<!-- keepwise:start -->" in html
    assert 'id="copy-agent-instructions"' in html
    assert f'href="{download_url}"' in html
    assert "@AGENTS.md" in html
    assert "CLAUDE.md" in html

    download = client.get(download_url)
    assert download.status_code == 200
    assert download["Content-Type"] == "text/markdown; charset=utf-8"
    assert download["Content-Disposition"] == 'attachment; filename="AGENTS.md"'
    assert download.content.decode() == expected_block

    outsider = type(member).objects.create_user(email="outsider-agents@example.com")
    client.force_login(outsider)
    assert client.get(download_url).status_code == 404
