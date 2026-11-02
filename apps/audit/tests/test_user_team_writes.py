import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.audit.models import AuditEvent
from apps.users.models import Team

User = get_user_model()


@pytest.fixture
def admin(db):
    return User.objects.create_user(email="admin@example.com", role=User.Role.ADMIN)


@pytest.fixture
def member(db):
    return User.objects.create_user(email="member@example.com")


@pytest.mark.django_db
def test_user_writes_are_recorded(client, admin, member):
    client.force_login(admin)

    response = client.post(
        reverse("user_create"),
        {
            "email": "new@example.com",
            "first_name": "New",
            "last_name": "Person",
            "role": "member",
        },
    )
    assert response.status_code == 302
    created = User.objects.get(email="new@example.com")
    assert AuditEvent.objects.filter(action="user.create", object_id=str(created.pk))
    assert AuditEvent.objects.filter(
        action="user.invitation_sent", object_id=str(created.pk)
    )

    response = client.post(
        reverse("user_edit", args=[member.pk]),
        {"first_name": "Updated", "last_name": "Member", "role": "member"},
    )
    assert response.status_code == 302
    assert AuditEvent.objects.filter(action="user.update", object_id=str(member.pk))

    response = client.post(reverse("user_toggle_active", args=[member.pk]))
    assert response.status_code == 200
    assert AuditEvent.objects.filter(
        action="user.deactivated", object_id=str(member.pk)
    )

    response = client.post(reverse("user_resend_invitation", args=[member.pk]))
    assert response.status_code == 200
    assert (
        AuditEvent.objects.filter(
            action="user.invitation_sent", object_id=str(member.pk)
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_team_writes_are_recorded(client, admin):
    client.force_login(admin)

    response = client.post(reverse("team_create"), {"name": "Engineering"})
    assert response.status_code == 302
    team = Team.objects.get(name="Engineering")
    assert AuditEvent.objects.filter(action="team.create", object_id=str(team.pk))

    response = client.post(reverse("team_edit", args=[team.pk]), {"name": "Platform"})
    assert response.status_code == 302
    assert AuditEvent.objects.filter(action="team.update", object_id=str(team.pk))

    response = client.post(reverse("team_delete", args=[team.pk]))
    assert response.status_code == 302
    assert not Team.objects.filter(pk=team.pk).exists()
    assert AuditEvent.objects.filter(action="team.delete", object_id=str(team.pk))
