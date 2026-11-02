import re
from urllib.parse import urlsplit

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse

from apps.audit.models import AuditEvent

PASSWORD = "old-correct-horse-29!"
NEW_PASSWORD = "new-correct-horse-42!"
User = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(email="person@example.com", password=PASSWORD)


def test_login_failure_success_and_logout_are_audited(client, user):
    response = client.post(
        reverse("login"),
        {"username": user.email, "password": "wrong-password"},
    )
    assert response.status_code == 200
    failed = AuditEvent.objects.get(action="auth.login_failed")
    assert failed.outcome == AuditEvent.Outcome.FAILED
    assert failed.metadata == {"email": user.email}
    assert "wrong-password" not in str(failed)

    response = client.post(
        reverse("login"), {"username": user.email, "password": PASSWORD}
    )
    assert response.status_code == 302
    login = AuditEvent.objects.get(action="auth.login")
    assert login.actor == user

    response = client.post(reverse("logout"))
    assert response.status_code == 302
    logout = AuditEvent.objects.get(action="auth.logout")
    assert logout.actor == user


def test_password_change_is_audited(client, user):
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
    event = AuditEvent.objects.get(action="auth.password_changed")
    assert event.actor == user
    assert NEW_PASSWORD not in str(event)


def test_password_reset_request_and_completion_are_audited(client, user):
    response = client.post(reverse("password_reset"), {"email": user.email})

    assert response.status_code == 302
    requested = AuditEvent.objects.get(action="auth.password_reset_requested")
    assert requested.metadata == {}
    reset_link = re.search(r"https?://\S+", mail.outbox[0].body).group()
    response = client.get(urlsplit(reset_link).path)
    assert response.status_code == 302
    response = client.post(
        response.url,
        {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD},
    )

    assert response.status_code == 302
    completed = AuditEvent.objects.get(action="auth.password_reset_completed")
    assert completed.actor == user
    assert NEW_PASSWORD not in str(completed)
    assert urlsplit(reset_link).path not in str(completed)
