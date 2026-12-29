import hashlib

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.tokens.models import PersonalAccessToken
from apps.tokens.services import create_token

User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(email="member@example.com")


@pytest.fixture
def admin(db):
    return User.objects.create_user(email="admin@example.com", role=User.Role.ADMIN)


@pytest.mark.django_db
def test_token_list_shows_only_prefix_and_own_tokens(client, user):
    other = User.objects.create_user(email="other@example.com")
    token, raw = create_token(user, "Mine", PersonalAccessToken.Scope.READ, 90)
    other_token, _ = create_token(other, "Theirs", PersonalAccessToken.Scope.WRITE, 90)
    client.force_login(user)

    response = client.get(reverse("token_list"))

    assert response.status_code == 200
    content = response.content.decode()
    assert token.prefix in content
    assert f'href="{reverse("mcp_connect")}"' in content
    assert raw not in content
    assert token.token_hash not in content
    assert other_token.prefix not in content


@pytest.mark.django_db
def test_token_menu_links_follow_management_policy(client, admin, user):
    client.force_login(user)
    member_home = client.get(reverse("home"))
    member_content = member_home.content.decode()
    assert f'href="{reverse("token_list")}"' in member_content
    assert f'href="{reverse("token_admin_list")}"' not in member_content

    client.force_login(admin)
    admin_home = client.get(reverse("home"))
    admin_content = admin_home.content.decode()
    assert f'href="{reverse("token_list")}"' in admin_content
    assert f'href="{reverse("token_admin_list")}"' in admin_content


@pytest.mark.django_db
def test_token_create_shows_secret_once_without_caching(client, user):
    client.force_login(user)

    response = client.post(
        reverse("token_create"),
        {"name": "Local IDE", "scope": "write", "days": "30"},
    )

    token = PersonalAccessToken.objects.get(name="Local IDE")
    raw = response.context["raw_token"]
    content = response.content.decode()
    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store"
    assert content.count(raw) == 1
    assert token.token_hash == hashlib.sha256(raw.encode()).hexdigest()
    assert "config_example" not in response.context
    assert "mcpServers" not in content
    assert f'href="{reverse("mcp_connect")}"' in content
    assert raw not in str(dict(client.session))

    list_response = client.get(reverse("token_list"))
    assert raw not in list_response.content.decode()
    assert token.prefix in list_response.content.decode()


@pytest.mark.django_db
def test_owner_can_confirm_and_revoke_token(client, user):
    token, _ = create_token(user, "CI", PersonalAccessToken.Scope.WRITE, 90)
    client.force_login(user)

    confirm = client.get(reverse("token_revoke", args=[token.pk]))
    assert confirm.status_code == 200
    assert token.name in confirm.content.decode()

    response = client.post(reverse("token_revoke", args=[token.pk]))
    token.refresh_from_db()
    assert response.status_code == 302
    assert response["Location"] == reverse("token_list")
    assert token.status == PersonalAccessToken.Status.REVOKED
    assert token.revoked_by == user


@pytest.mark.django_db
def test_member_cannot_access_another_users_token_revoke(client, user):
    other = User.objects.create_user(email="other@example.com")
    token, _ = create_token(other, "Other", PersonalAccessToken.Scope.READ, 90)
    client.force_login(user)

    assert client.get(reverse("token_revoke", args=[token.pk])).status_code == 404
    assert client.post(reverse("token_revoke", args=[token.pk])).status_code == 404


@pytest.mark.django_db
def test_admin_can_list_and_revoke_any_token(client, admin, user):
    token, _ = create_token(user, "Member token", PersonalAccessToken.Scope.READ, 90)
    client.force_login(user)
    assert client.get(reverse("token_admin_list")).status_code == 403

    client.force_login(admin)
    response = client.get(reverse("token_admin_list"))
    assert response.status_code == 200
    assert user.email in response.content.decode()

    confirm = client.get(reverse("token_admin_revoke", args=[token.pk]))
    assert confirm.status_code == 200
    assert user.email in confirm.content.decode()
    response = client.post(reverse("token_admin_revoke", args=[token.pk]))

    token.refresh_from_db()
    assert response.status_code == 302
    assert response["Location"] == reverse("token_admin_list")
    assert token.revoked_by == admin
    assert token.status == PersonalAccessToken.Status.REVOKED
