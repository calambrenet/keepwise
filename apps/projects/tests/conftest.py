import pytest
from django.contrib.auth import get_user_model

from apps.projects.models import Client, Project

User = get_user_model()


@pytest.fixture
def admin(db):
    return User.objects.create_user(email="admin@example.com", role=User.Role.ADMIN)


@pytest.fixture
def member(db):
    return User.objects.create_user(email="member@example.com")


@pytest.fixture
def client_record(db):
    return Client.objects.create(name="Cliente X", slug="cliente-x")


@pytest.fixture
def project(db, client_record):
    return Project.objects.create(
        client=client_record,
        name="App gestión",
        slug="app-gestion",
    )
