import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.audit.models import AuditEvent

User = get_user_model()


@pytest.mark.django_db
def test_audit_page_is_admin_only(client):
    member = User.objects.create_user(email="member@example.com")
    client.force_login(member)

    response = client.get(reverse("audit_list"))

    assert response.status_code == 403
    assert AuditEvent.objects.filter(action="access.denied").exists()
    assert b"Audit" not in client.get("/").content


@pytest.mark.django_db
def test_admin_can_filter_audit_events_by_source_and_actor(client):
    admin = User.objects.create_user(email="admin@example.com", role=User.Role.ADMIN)
    actor = User.objects.create_user(email="actor@example.com")
    other = User.objects.create_user(email="other@example.com")
    AuditEvent.objects.create(
        action="api.request",
        actor=actor,
        actor_email=actor.email,
        source=AuditEvent.Source.API,
    )
    AuditEvent.objects.create(
        action="panel.change",
        actor=actor,
        actor_email=actor.email,
        source=AuditEvent.Source.PANEL,
    )
    AuditEvent.objects.create(
        action="api.request",
        actor=other,
        actor_email=other.email,
        source=AuditEvent.Source.API,
    )
    client.force_login(admin)

    response = client.get(reverse("audit_list"), {"source": "api", "actor": "actor@"})

    assert response.status_code == 200
    assert [event.action for event in response.context["events"]] == ["api.request"]
    assert b"Audit" in response.content


@pytest.mark.django_db
def test_audit_page_shows_50_events_per_page(client):
    admin = User.objects.create_user(email="admin@example.com", role=User.Role.ADMIN)
    AuditEvent.objects.bulk_create(
        [AuditEvent(action=f"event.{number}") for number in range(51)]
    )
    client.force_login(admin)

    response = client.get(reverse("audit_list"))

    assert response.context["events"].count() == 50
    assert response.context["page_obj"].paginator.num_pages == 2
    assert "Página 1 de 2".encode() in response.content
