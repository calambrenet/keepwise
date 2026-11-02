import pytest
from django.urls import reverse

from apps.audit.models import AuditEvent
from apps.projects.models import Membership
from apps.search.engine import (
    EngineAuthError,
    EngineConnectionError,
    EngineError,
    EngineNotConfiguredError,
    EngineTimeoutError,
)
from apps.search.fake import FakeSearchEngine


def test_admin_links_client_collection_and_audits_write(
    client, admin, project, monkeypatch
):
    engine = FakeSearchEngine()
    engine.collections = ["Client set"]
    monkeypatch.setattr("apps.search.views.get_engine", lambda: engine)
    client.force_login(admin)

    response = client.post(
        reverse("client_search_sources", args=[project.client.slug]),
        {"search_collections": ["Client set"]},
        follow=True,
        HTTP_ACCEPT_LANGUAGE="en",
    )

    assert response.status_code == 200
    assert "Search sources saved." in response.content.decode()
    project.client.refresh_from_db()
    assert project.client.search_collections == ["Client set"]
    event = AuditEvent.objects.get(action="client.search_sources_update")
    assert event.actor == admin
    assert event.metadata == {"changed_fields": ["search_collections"]}


def test_admin_links_project_collection_and_target_and_audits_write(
    client, admin, project, monkeypatch
):
    engine = FakeSearchEngine()
    engine.collections = ["Project set"]
    monkeypatch.setattr("apps.search.views.get_engine", lambda: engine)
    client.force_login(admin)

    response = client.post(
        reverse("project_search_sources", args=[project.client.slug, project.slug]),
        {"search_collections": ["Project set"], "ingestion_target": "42"},
    )

    assert response.status_code == 302
    project.refresh_from_db()
    assert project.search_collections == ["Project set"]
    assert project.ingestion_target == "42"
    event = AuditEvent.objects.get(action="project.search_sources_update")
    assert event.actor == admin
    assert event.project == project
    assert event.metadata == {
        "changed_fields": ["ingestion_target", "search_collections"]
    }


def test_unknown_collection_is_rejected_without_write(
    client, admin, project, monkeypatch
):
    engine = FakeSearchEngine()
    engine.collections = ["Known set"]
    monkeypatch.setattr("apps.search.views.get_engine", lambda: engine)
    client.force_login(admin)

    response = client.post(
        reverse("project_search_sources", args=[project.client.slug, project.slug]),
        {"search_collections": ["Unknown set"], "ingestion_target": ""},
    )

    assert response.status_code == 200
    assert response.context["form"].errors["search_collections"]
    assert "Search sources saved." not in response.content.decode()
    project.refresh_from_db()
    assert project.search_collections == []
    assert not AuditEvent.objects.filter(
        action="project.search_sources_update"
    ).exists()


def test_unavailable_engine_keeps_source_settings_read_only(
    client, admin, project, monkeypatch
):
    def unavailable():
        raise EngineError("Onyx unavailable")

    monkeypatch.setattr("apps.search.views.get_engine", unavailable)
    client.force_login(admin)
    url = reverse("project_search_sources", args=[project.client.slug, project.slug])

    response = client.post(
        url,
        {"search_collections": ["Injected set"], "ingestion_target": "99"},
    )

    assert response.status_code == 200
    assert response.context["engine_available"] is False
    assert response.context["form"].fields["search_collections"].disabled
    assert response.context["form"].fields["ingestion_target"].disabled
    project.refresh_from_db()
    assert project.search_collections == []
    assert project.ingestion_target == ""
    assert not AuditEvent.objects.filter(
        action="project.search_sources_update"
    ).exists()


def test_member_sees_effective_sources_but_cannot_edit_them(client, member, project):
    project.client.search_collections = ["Client set"]
    project.client.save(update_fields=["search_collections"])
    project.search_collections = ["Project set"]
    project.ingestion_target = "42"
    project.save(update_fields=["search_collections", "ingestion_target"])
    Membership.objects.create(user=member, project=project)
    client.force_login(member)

    detail = client.get(
        reverse("project_detail", args=[project.client.slug, project.slug]),
        HTTP_ACCEPT_LANGUAGE="en",
    )
    edit = client.get(
        reverse("project_search_sources", args=[project.client.slug, project.slug])
    )

    assert detail.status_code == 200
    content = detail.content.decode()
    assert "Client set" in content
    assert "Project set" in content
    assert "Configured" in content
    assert "Manage sources" not in content
    assert edit.status_code == 403


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (None, "connected"),
        (EngineNotConfiguredError("x"), "not_configured"),
        (EngineAuthError("x"), "auth_failed"),
        (EngineTimeoutError("x"), "timeout"),
        (EngineConnectionError("x"), "unreachable"),
        (EngineError("x"), "error"),
    ],
)
def test_engine_status_reports_each_engine_state(
    client, admin, monkeypatch, error, status
):
    if error:

        def check(self):
            raise error

        monkeypatch.setattr(FakeSearchEngine, "check", check)
    client.force_login(admin)

    response = client.get(reverse("search_engine_status"))

    assert response.status_code == 200
    assert response.context["status"] == status


def test_engine_status_is_admin_only(client, member):
    client.force_login(member)

    assert client.get(reverse("search_engine_status")).status_code == 403
    assert reverse("search_engine_status").encode() not in client.get("/").content


def test_admin_menu_loads_engine_status_on_open(client, admin):
    client.force_login(admin)

    content = client.get("/").content.decode()

    assert f'hx-get="{reverse("search_engine_status")}"' in content
