from datetime import timedelta

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.audit.services import record


@pytest.mark.django_db
@override_settings(AUDIT_RETENTION_DAYS=30)
def test_purge_audit_events_deletes_only_events_older_than_retention(capsys):
    old_event = record("old.event")
    recent_event = record("recent.event")
    AuditEvent.objects.filter(pk=old_event.pk).update(
        created_at=timezone.now() - timedelta(days=31)
    )

    call_command("purge_audit_events")

    assert not AuditEvent.objects.filter(pk=old_event.pk).exists()
    assert AuditEvent.objects.filter(pk=recent_event.pk).exists()
    assert "Deleted 1 audit events." in capsys.readouterr().out
