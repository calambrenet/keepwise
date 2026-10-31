import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.users.models import Team


@pytest.fixture
def admin(db):
    return get_user_model().objects.create_user(
        email="admin@example.com",
        password="old-correct-horse-29!",
        role="admin",
    )


@pytest.fixture
def member(db):
    return get_user_model().objects.create_user(
        email="member@example.com",
        password="old-correct-horse-29!",
    )


def test_member_cannot_manage_teams(client, member):
    client.force_login(member)

    assert client.get(reverse("team_list")).status_code == 403
    assert client.get(reverse("team_create")).status_code == 403


def test_team_list_shows_member_count(client, admin, member):
    team = Team.objects.create(name="Backend")
    team.members.add(admin, member)
    client.force_login(admin)

    response = client.get(reverse("team_list"))

    assert response.status_code == 200
    assert team.name in response.content.decode()
    listed_team = response.context["teams"].get(pk=team.pk)
    assert listed_team.member_count == 2


def test_create_team_with_active_members(client, admin, member):
    inactive = get_user_model().objects.create_user(
        email="inactive@example.com",
        is_active=False,
    )
    client.force_login(admin)
    form = client.get(reverse("team_create")).context["form"]
    assert inactive not in form.fields["members"].queryset

    response = client.post(
        reverse("team_create"),
        {"name": "Backend", "members": [admin.pk, member.pk]},
    )

    assert response.status_code == 302
    team = Team.objects.get(name="Backend")
    assert set(team.members.all()) == {admin, member}


def test_edit_team_changes_name_and_members(client, admin, member):
    team = Team.objects.create(name="Backend")
    team.members.add(admin, member)
    client.force_login(admin)

    response = client.post(
        reverse("team_edit", args=[team.pk]),
        {"name": "Platform", "members": [member.pk]},
    )

    assert response.status_code == 302
    team.refresh_from_db()
    assert team.name == "Platform"
    assert list(team.members.all()) == [member]


def test_edit_team_preserves_inactive_current_members(client, admin, member):
    team = Team.objects.create(name="Backend")
    team.members.add(member)
    member.is_active = False
    member.save()
    client.force_login(admin)

    form = client.get(reverse("team_edit", args=[team.pk])).context["form"]
    assert member in form.fields["members"].queryset
    response = client.post(
        reverse("team_edit", args=[team.pk]),
        {"name": "Platform", "members": [member.pk]},
    )

    assert response.status_code == 302
    team.refresh_from_db()
    assert team.name == "Platform"
    assert list(team.members.all()) == [member]


def test_duplicate_team_name_is_rejected(client, admin):
    Team.objects.create(name="Backend")
    client.force_login(admin)

    response = client.post(reverse("team_create"), {"name": "Backend", "members": []})

    assert response.status_code == 200
    assert response.context["form"].errors["name"]
    assert Team.objects.count() == 1


def test_delete_team_keeps_users(client, admin, member):
    team = Team.objects.create(name="Backend")
    team.members.add(admin, member)
    client.force_login(admin)

    assert client.get(reverse("team_delete", args=[team.pk])).status_code == 200
    response = client.post(reverse("team_delete", args=[team.pk]))

    assert response.status_code == 302
    assert not Team.objects.filter(pk=team.pk).exists()
    assert get_user_model().objects.filter(pk__in=[admin.pk, member.pk]).count() == 2


def test_empty_team_list_shows_empty_state(client, admin):
    client.force_login(admin)

    content = client.get(
        reverse("team_list"), HTTP_ACCEPT_LANGUAGE="en"
    ).content.decode()

    assert "No teams yet." in content
    assert reverse("team_create") in content
