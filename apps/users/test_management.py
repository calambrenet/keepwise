import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, override_settings
from django.urls import reverse

PASSWORD = "old-correct-horse-29!"
NEW_PASSWORD = "new-correct-horse-42!"


@pytest.fixture
def admin(db):
    return get_user_model().objects.create_user(
        email="admin@example.com",
        password=PASSWORD,
        first_name="Ada",
        last_name="Admin",
        role="admin",
    )


@pytest.fixture
def member(db):
    return get_user_model().objects.create_user(
        email="member@example.com",
        password=PASSWORD,
        first_name="Marta",
        last_name="Member",
    )


def test_member_cannot_manage_users(client, member):
    client.force_login(member)

    assert client.get(reverse("user_list")).status_code == 403
    assert client.get(reverse("user_create")).status_code == 403
    assert (
        client.post(reverse("user_resend_invitation", args=[member.pk])).status_code
        == 403
    )


def test_user_list_shows_all_fields(client, admin, member):
    member.last_login = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)
    member.save()
    client.force_login(admin)

    response = client.get(reverse("user_list"), HTTP_ACCEPT_LANGUAGE="en")
    content = response.content.decode()

    assert response.status_code == 200
    for text in ["User", "Role", "Status", "Last login"]:
        assert text in content
    assert member.email in content
    assert member.get_full_name() in content
    assert "Member" in content
    assert "Active" in content
    assert "2026" in content


def test_create_user_sends_invitation(client, admin):
    client.force_login(admin)

    response = client.post(
        reverse("user_create"),
        {
            "email": "new@example.com",
            "first_name": "Nora",
            "last_name": "New",
            "role": "member",
        },
    )

    assert response.status_code == 302
    user = get_user_model().objects.get(email="new@example.com")
    assert not user.has_usable_password()
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [user.email]
    assert "/accounts/reset/" in mail.outbox[0].body


@override_settings(ALLOWED_HOSTS=["keepwise.local"])
def test_invitation_uses_forwarded_https_protocol(client, admin):
    client.force_login(admin)

    response = client.post(
        reverse("user_create"),
        {
            "email": "secure@example.com",
            "first_name": "Secure",
            "last_name": "User",
            "role": "member",
        },
        HTTP_HOST="keepwise.local",
        HTTP_X_FORWARDED_PROTO="https",
    )

    assert response.status_code == 302
    assert "https://keepwise.local/accounts/reset/" in mail.outbox[0].body


def test_create_user_keeps_user_when_invitation_fails(client, admin, monkeypatch):
    def fail_send_invitation(user, request):
        raise OSError("SMTP unavailable")

    monkeypatch.setattr("apps.users.views.send_invitation", fail_send_invitation)
    client.force_login(admin)

    response = client.post(
        reverse("user_create"),
        {
            "email": "new@example.com",
            "first_name": "Nora",
            "last_name": "New",
            "role": "member",
        },
        follow=True,
        HTTP_ACCEPT_LANGUAGE="en",
    )

    assert response.status_code == 200
    assert get_user_model().objects.filter(email="new@example.com").exists()
    assert (
        "User created, but the invitation could not be sent"
        in response.content.decode()
    )


def test_create_user_rejects_duplicate_email_case_insensitively(client, admin, member):
    client.force_login(admin)

    response = client.post(
        reverse("user_create"),
        {
            "email": member.email.upper(),
            "first_name": "Other",
            "last_name": "User",
            "role": "member",
        },
    )

    assert response.status_code == 200
    assert response.context["form"].errors["email"]
    assert get_user_model().objects.count() == 2
    assert not mail.outbox


def test_invitation_link_sets_password_and_allows_login(client, admin):
    client.force_login(admin)
    client.post(
        reverse("user_create"),
        {
            "email": "invited@example.com",
            "first_name": "Iris",
            "last_name": "Invited",
            "role": "member",
        },
    )
    match = re.search(r"https?://\S+", mail.outbox[0].body)
    invitation_path = urlsplit(match.group()).path
    invited_client = Client()

    response = invited_client.get(invitation_path)
    assert response.status_code == 302
    response = invited_client.post(
        response.url,
        {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD},
    )
    assert response.url == reverse("password_reset_complete")

    response = invited_client.post(
        reverse("login"),
        {"username": "invited@example.com", "password": NEW_PASSWORD},
    )
    assert response.url == "/"


def test_resend_invitation_sends_email_with_csrf(admin, member):
    client = Client(enforce_csrf_checks=True)
    client.force_login(admin)
    response = client.get(reverse("user_list"))
    csrf_token = response.cookies["csrftoken"].value

    response = client.post(
        reverse("user_resend_invitation", args=[member.pk]),
        HTTP_X_CSRFTOKEN=csrf_token,
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [member.email]
    assert "/accounts/reset/" in mail.outbox[0].body


def test_edit_user_promotes_to_admin(client, admin, member):
    client.force_login(admin)

    response = client.post(
        reverse("user_edit", args=[member.pk]),
        {"first_name": "Marta", "last_name": "Member", "role": "admin"},
    )

    assert response.status_code == 302
    member.refresh_from_db()
    assert member.is_admin
    client.force_login(member)
    content = client.get("/").content.decode()
    assert 'href="/users/"' in content
    assert 'href="/teams/"' in content


def test_deactivating_user_ends_existing_session(client, admin, member):
    member_client = Client()
    member_client.force_login(member)
    client.force_login(admin)

    response = client.post(
        reverse("user_toggle_active", args=[member.pk]),
        HTTP_ACCEPT_LANGUAGE="en",
    )

    assert response.status_code == 200
    member.refresh_from_db()
    assert not member.is_active
    response = member_client.get("/")
    assert response.status_code == 302
    assert response.url == f"{reverse('login')}?next=/"


def test_last_admin_cannot_be_demoted(client, admin):
    client.force_login(admin)

    response = client.post(
        reverse("user_edit", args=[admin.pk]),
        {"first_name": "Ada", "last_name": "Admin", "role": "member"},
        HTTP_ACCEPT_LANGUAGE="en",
    )

    assert response.status_code == 200
    admin.refresh_from_db()
    assert admin.is_admin
    assert "At least one active administrator is required." in response.content.decode()


def test_last_admin_cannot_be_deactivated(client, admin):
    client.force_login(admin)

    response = client.post(
        reverse("user_toggle_active", args=[admin.pk]),
        HTTP_ACCEPT_LANGUAGE="en",
    )

    assert response.status_code == 200
    admin.refresh_from_db()
    assert admin.is_active
    assert "At least one active administrator is required." in response.content.decode()


def test_deactivate_returns_row_with_inactive_badge(client, admin, member):
    client.force_login(admin)

    response = client.post(
        reverse("user_toggle_active", args=[member.pk]),
        HTTP_ACCEPT_LANGUAGE="en",
        HTTP_HX_REQUEST="true",
    )
    content = response.content.decode()

    assert content.lstrip().startswith(f'<tr id="user-{member.pk}">')
    assert '<span class="badge badge-neutral badge-dot">Inactive</span>' in content
    assert "<html" not in content


def test_user_create_explains_invitation(client, admin):
    client.force_login(admin)

    content = client.get(
        reverse("user_create"), HTTP_ACCEPT_LANGUAGE="en"
    ).content.decode()

    assert "The link is valid for 3 days." in content


def test_user_edit_lists_projects_and_teams(client, admin, member):
    from apps.projects.models import Client as ClientRecord
    from apps.projects.models import Membership, Project
    from apps.users.models import Team

    record = ClientRecord.objects.create(name="Cliente X", slug="cliente-x")
    project = Project.objects.create(client=record, name="App gestión", slug="app")
    Membership.objects.create(user=member, project=project, role="lead")
    Team.objects.create(name="Backend").members.add(member)
    client.force_login(admin)

    content = client.get(
        reverse("user_edit", args=[member.pk]), HTTP_ACCEPT_LANGUAGE="en"
    ).content.decode()

    assert reverse("project_detail", args=["cliente-x", "app"]) in content
    assert "Lead" in content
    assert "Backend" in content


def test_user_edit_keeps_signed_in_user_in_layout(client, admin, member):
    client.force_login(admin)

    response = client.get(reverse("user_edit", args=[member.pk]))

    assert response.context["user"] == admin
    assert reverse("client_list") in response.content.decode()
