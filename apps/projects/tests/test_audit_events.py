from django.urls import reverse

from apps.audit.models import AuditEvent
from apps.projects.models import Membership, Repository


def test_client_and_project_writes_are_audited(client, admin, client_record):
    client.force_login(admin)
    first_event_id = AuditEvent.objects.latest("pk").pk

    client.post(
        reverse("client_create"),
        {"name": "New client", "slug": "new-client", "is_active": "on"},
    )
    client.post(
        reverse("client_edit", args=[client_record.slug]),
        {"name": "Renamed client", "slug": client_record.slug, "is_active": "on"},
    )
    client.post(
        reverse("project_create"),
        {
            "client": client_record.pk,
            "name": "New project",
            "slug": "new-project",
        },
    )
    client.post(
        reverse("project_edit", args=[client_record.slug, "new-project"]),
        {
            "client": client_record.pk,
            "name": "Renamed project",
            "slug": "new-project",
            "is_active": "on",
        },
    )

    events = list(AuditEvent.objects.filter(pk__gt=first_event_id).order_by("pk"))
    assert [event.action for event in events] == [
        "client.create",
        "client.update",
        "project.create",
        "project.update",
    ]
    assert events[0].metadata == {"changed_fields": ["name", "slug"]}
    assert events[1].metadata == {"changed_fields": ["name"]}
    assert events[2].project_id is not None
    assert events[3].project_id == events[2].project_id
    assert all(event.actor == admin for event in events)


def test_membership_writes_are_audited(client, admin, member, project):
    client.force_login(admin)
    first_event_id = AuditEvent.objects.latest("pk").pk

    client.post(
        reverse("project_member_add", args=[project.client.slug, project.slug]),
        {"user": member.pk, "role": Membership.Role.MEMBER},
        HTTP_HX_REQUEST="true",
    )
    membership = Membership.objects.get(project=project, user=member)
    assert membership.role == Membership.Role.MEMBER
    client.post(
        reverse(
            "project_member_role",
            args=[project.client.slug, project.slug, membership.pk],
        ),
        {"role": Membership.Role.LEAD},
        HTTP_HX_REQUEST="true",
    )
    client.post(
        reverse(
            "project_member_remove",
            args=[project.client.slug, project.slug, membership.pk],
        ),
        HTTP_HX_REQUEST="true",
    )

    events = list(AuditEvent.objects.filter(pk__gt=first_event_id).order_by("pk"))
    assert [event.action for event in events] == [
        "membership.add",
        "membership.role_changed",
        "membership.remove",
    ]
    assert events[0].metadata == {"user_id": member.pk, "role": Membership.Role.MEMBER}
    assert events[1].metadata == {
        "from": Membership.Role.MEMBER,
        "to": Membership.Role.LEAD,
    }
    assert events[2].metadata == {"user_id": member.pk}
    assert all(event.project == project and event.actor == admin for event in events)


def test_repository_writes_are_audited(client, admin, project):
    client.force_login(admin)
    first_event_id = AuditEvent.objects.latest("pk").pk
    args = [project.client.slug, project.slug]

    client.post(
        reverse("project_repository_add", args=args),
        {"url": "https://github.com/org/repo", "default_branch": "develop"},
        HTTP_HX_REQUEST="true",
    )
    repository = Repository.objects.get(project=project)
    client.post(
        reverse("project_repository_remove", args=[*args, repository.pk]),
        HTTP_HX_REQUEST="true",
    )

    events = list(AuditEvent.objects.filter(pk__gt=first_event_id).order_by("pk"))
    assert [event.action for event in events] == ["repository.add", "repository.remove"]
    assert events[0].metadata == {"changed_fields": ["default_branch", "url"]}
    assert all(event.project == project and event.actor == admin for event in events)
