import pytest
from django.contrib.auth import get_user_model

from apps.projects.models import Client, Project


@pytest.fixture
def admin(db):
    user_model = get_user_model()
    return user_model.objects.create_user(
        email="search-admin@example.com", role=user_model.Role.ADMIN
    )


@pytest.fixture
def member(db):
    user_model = get_user_model()
    return user_model.objects.create_user(email="search-member@example.com")


@pytest.fixture
def project(db):
    client = Client.objects.create(name="Search client", slug="search-client")
    return Project.objects.create(
        client=client,
        name="Search project",
        slug="search-project",
    )
