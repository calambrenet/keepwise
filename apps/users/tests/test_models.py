import pytest
from django.contrib.auth import authenticate, get_user_model
from django.core.management import call_command
from django.db import IntegrityError, transaction

from apps.users.models import Team

User = get_user_model()


def test_authenticate_with_email(db):
    user = User.objects.create_user(email="ana@example.com", password="test-password")

    assert User.username is None
    assert authenticate(username="ana@example.com", password="test-password") == user


def test_authenticate_ignores_email_case(db):
    user = User.objects.create_user(email="ana@example.com", password="test-password")

    assert authenticate(username="ANA@example.com", password="test-password") == user


def test_email_uniqueness_ignores_case(db):
    User.objects.create_user(email="ana@example.com", password="test-password")

    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(email="Ana@Example.com", password="test-password")


def test_email_domain_is_normalized(db):
    user = User.objects.create_user(email="ana@EXAMPLE.COM", password="test-password")

    assert user.email == "ana@example.com"


def test_default_role_and_admin_check(db):
    member = User.objects.create_user(email="member@example.com")
    admin = User(role=User.Role.ADMIN)

    assert member.role == User.Role.MEMBER
    assert not member.is_admin
    assert admin.is_admin


def test_inactive_user_cannot_authenticate(db):
    user = User.objects.create_user(email="ana@example.com", password="test-password")
    user.is_active = False
    user.save(update_fields=["is_active"])

    assert authenticate(username="ana@example.com", password="test-password") is None


def test_createsuperuser_noinput_creates_admin(db, monkeypatch):
    monkeypatch.setenv("DJANGO_SUPERUSER_EMAIL", "admin@example.com")
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "test-password")

    call_command("createsuperuser", "--noinput")

    user = User.objects.get(email="admin@example.com")
    assert user.is_active
    assert user.check_password("test-password")
    assert user.role == User.Role.ADMIN


def test_user_can_belong_to_multiple_teams(db):
    user = User.objects.create_user(email="ana@example.com")
    backend = Team.objects.create(name="Backend")
    mobile = Team.objects.create(name="Mobile")

    backend.members.add(user)
    mobile.members.add(user)

    assert list(backend.members.all()) == [user]
    assert list(mobile.members.all()) == [user]
    assert set(user.teams.all()) == {backend, mobile}


def test_duplicate_team_name_is_rejected(db):
    Team.objects.create(name="Backend")

    with pytest.raises(IntegrityError), transaction.atomic():
        Team.objects.create(name="Backend")


def test_deleting_team_keeps_users(db):
    users = [
        User.objects.create_user(email="ana@example.com"),
        User.objects.create_user(email="luis@example.com"),
    ]
    team = Team.objects.create(name="Backend")
    team.members.set(users)

    team.delete()

    assert User.objects.count() == 2


def test_deleting_user_keeps_team(db):
    user = User.objects.create_user(email="ana@example.com")
    team = Team.objects.create(name="Backend")
    team.members.add(user)

    user.delete()

    assert Team.objects.filter(pk=team.pk).exists()
    assert not team.members.exists()
