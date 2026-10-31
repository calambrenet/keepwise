import pytest
from django.db import IntegrityError, transaction

from apps.organization.models import Organization


def test_first_load_creates_organization(db):
    organization = Organization.load()

    assert organization.pk == 1
    assert organization.name == ""
    assert Organization.objects.count() == 1


def test_repeated_load_returns_same_organization(db):
    first = Organization.load()
    first.name = "KeepWise"
    first.save()

    second = Organization.load()

    assert second.pk == first.pk
    assert second.name == "KeepWise"
    assert Organization.objects.count() == 1


def test_second_organization_is_rejected(db):
    Organization.load()

    with pytest.raises(IntegrityError), transaction.atomic():
        Organization.objects.create(pk=2)
