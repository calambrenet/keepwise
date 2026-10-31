import re
from urllib.parse import urlsplit

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, override_settings
from django.urls import reverse

PASSWORD = "old-correct-horse-29!"
NEW_PASSWORD = "new-correct-horse-42!"


@pytest.fixture
def user(db):
    return get_user_model().objects.create_user(
        email="person@example.com",
        password=PASSWORD,
        first_name="Pat",
        last_name="Example",
    )


def test_anonymous_home_redirects_to_login(client):
    response = client.get("/")

    assert response.status_code == 302
    assert response.url == f"{reverse('login')}?next=/"


def test_login_page_is_public(client):
    assert client.get(reverse("login")).status_code == 200


@pytest.mark.parametrize(
    ("role", "is_admin"),
    [("member", False), ("admin", True)],
)
def test_navigation_depends_on_role(client, user, role, is_admin):
    user.role = role
    user.save()
    client.force_login(user)

    content = client.get("/").content.decode()

    assert (('href="/users/"') in content) is is_admin
    assert (('href="/teams/"') in content) is is_admin


def test_assets_are_local(client, user):
    client.force_login(user)

    content = client.get("/").content.decode()
    urls = re.findall(r'<(?:script|link)\b[^>]*(?:src|href)="([^"]+)"', content)

    assert urls
    assert all(url.startswith("/static/") for url in urls)


def test_language_switch_on_login_page(client):
    response = client.post(
        reverse("set_language"),
        {"language": "en", "next": reverse("login")},
    )

    assert response.status_code == 302
    content = client.get(reverse("login")).content.decode()
    assert "Sign in" in content


def test_login_with_email_and_password(client, user):
    response = client.post(
        reverse("login"),
        {"username": user.email.upper(), "password": PASSWORD},
    )

    assert response.status_code == 302
    assert response.url == "/"
    assert "_auth_user_id" in client.session


@override_settings(ALLOWED_HOSTS=["keepwise.local"])
def test_login_post_accepts_https_proxy_origin(user):
    client = Client(enforce_csrf_checks=True)
    response = client.get(
        reverse("login"),
        HTTP_HOST="keepwise.local",
        HTTP_X_FORWARDED_PROTO="https",
    )
    csrf_token = response.cookies["csrftoken"].value

    response = client.post(
        reverse("login"),
        {
            "username": user.email,
            "password": PASSWORD,
            "csrfmiddlewaretoken": csrf_token,
        },
        HTTP_HOST="keepwise.local",
        HTTP_ORIGIN="https://keepwise.local",
        HTTP_X_FORWARDED_PROTO="https",
    )

    assert response.status_code == 302
    assert response.url == "/"


def test_login_with_wrong_password_shows_generic_error(client, user):
    response = client.post(
        reverse("login"),
        {"username": user.email, "password": "wrong-password"},
        HTTP_ACCEPT_LANGUAGE="en",
    )

    assert response.status_code == 200
    assert (
        "Please enter a correct email address and password" in response.content.decode()
    )
    assert "_auth_user_id" not in client.session


def test_inactive_user_cannot_log_in(client, user):
    user.is_active = False
    user.save()

    response = client.post(
        reverse("login"),
        {"username": user.email, "password": PASSWORD},
    )

    assert response.status_code == 200
    assert "_auth_user_id" not in client.session


def test_logout_requires_post_and_ends_session(client, user):
    client.force_login(user)

    assert client.get(reverse("logout")).status_code == 405
    response = client.post(reverse("logout"))

    assert response.status_code == 302
    assert response.url == reverse("login")
    assert "_auth_user_id" not in client.session
    assert client.get(reverse("login")).status_code == 200


def test_password_change_keeps_session(client, user):
    client.force_login(user)

    response = client.post(
        reverse("password_change"),
        {
            "old_password": PASSWORD,
            "new_password1": NEW_PASSWORD,
            "new_password2": NEW_PASSWORD,
        },
    )

    assert response.status_code == 302
    assert response.url == reverse("password_change_done")
    assert client.get("/").status_code == 200
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)


def test_password_reset_has_same_response_for_unknown_email(client, user):
    existing = client.post(reverse("password_reset"), {"email": user.email})
    unknown = client.post(reverse("password_reset"), {"email": "unknown@example.com"})

    assert existing.status_code == unknown.status_code == 302
    assert existing.url == unknown.url == reverse("password_reset_done")
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [user.email]


def test_password_reset_sends_to_invited_user_without_usable_password(client, user):
    user.set_unusable_password()
    user.save()

    response = client.post(reverse("password_reset"), {"email": user.email})

    assert response.status_code == 302
    assert response.url == reverse("password_reset_done")
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [user.email]


def test_password_reset_link_sets_new_password(client, user):
    client.post(reverse("password_reset"), {"email": user.email})
    match = re.search(r"https?://\S+", mail.outbox[0].body)
    reset_path = urlsplit(match.group()).path

    response = client.get(reset_path)
    assert response.status_code == 302
    response = client.post(
        response.url,
        {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD},
    )

    assert response.status_code == 302
    assert response.url == reverse("password_reset_complete")
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)
    response = client.post(
        reverse("login"),
        {"username": user.email, "password": NEW_PASSWORD},
    )
    assert response.url == "/"


@pytest.mark.parametrize("url_name", ["login", "password_reset"])
def test_auth_pages_include_theme_script_and_selector(client, url_name):
    content = client.get(reverse(url_name)).content.decode()

    assert 'localStorage.getItem("kw-theme")' in content
    for option in ["system", "light", "dark"]:
        assert f'data-theme-option="{option}"' in content


def test_panel_pages_include_theme_selector(client, user):
    client.force_login(user)

    content = client.get("/").content.decode()

    assert 'localStorage.getItem("kw-theme")' in content
    assert 'data-theme-option="dark"' in content


def test_fonts_are_served_locally(client, user):
    client.force_login(user)

    content = client.get("/").content.decode()

    assert "/static/panel/fonts/" in content
    assert "fonts.googleapis" not in content


@pytest.mark.parametrize(
    ("url_name", "label"),
    [("user_list", "Users"), ("user_create", "Users"), ("team_list", "Teams")],
)
def test_active_navigation_item(client, user, url_name, label):
    user.role = "admin"
    user.save()
    client.force_login(user)

    content = client.get(reverse(url_name), HTTP_ACCEPT_LANGUAGE="en").content.decode()

    current = re.findall(
        r'<a class="nav-link"[^>]*aria-current="page"[^>]*>.*?</a>', content, re.S
    )
    assert current
    assert all(label in link for link in current)


def test_required_field_error_is_translated_and_invalid(client, user):
    user.role = "admin"
    user.save()
    client.force_login(user)

    response = client.post(
        reverse("team_create"), {"name": ""}, HTTP_ACCEPT_LANGUAGE="es"
    )
    content = response.content.decode()

    assert "Este campo es obligatorio." in content
    assert 'aria-invalid="true"' in content


def test_admin_dashboard_shows_counts(client, user):
    from apps.projects.models import Client as ClientRecord
    from apps.projects.models import Project
    from apps.users.models import Team

    user.role = "admin"
    user.save()
    active = ClientRecord.objects.create(name="Active", slug="active")
    inactive = ClientRecord.objects.create(name="Old", slug="old", is_active=False)
    Project.objects.create(client=active, name="Web", slug="web")
    Project.objects.create(client=inactive, name="Legacy", slug="legacy")
    Team.objects.create(name="Backend")
    client.force_login(user)

    response = client.get("/")

    values = {stat["url"]: stat["value"] for stat in response.context["stats"]}
    assert values[reverse("project_list")] == 1
    assert values[reverse("client_list")] == 1
    assert values[reverse("user_list")] == 1
    assert values[reverse("team_list")] == 1


def test_member_dashboard_lists_only_own_projects(client, user):
    from apps.projects.models import Client as ClientRecord
    from apps.projects.models import Membership, Project

    record = ClientRecord.objects.create(name="Cliente X", slug="cliente-x")
    mine = Project.objects.create(client=record, name="Mine", slug="mine")
    Project.objects.create(client=record, name="Other", slug="other")
    Membership.objects.create(user=user, project=mine)
    client.force_login(user)

    response = client.get("/")
    content = response.content.decode()

    assert "stats" not in response.context
    assert list(response.context["projects"]) == [mine]
    assert "Other" not in content
