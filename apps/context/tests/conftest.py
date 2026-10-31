import pytest
from django.contrib.auth import get_user_model

from apps.projects.models import Client, Membership, Project

User = get_user_model()


@pytest.fixture
def admin(db):
    return User.objects.create_user(email="admin@example.com", role=User.Role.ADMIN)


@pytest.fixture
def member(db):
    return User.objects.create_user(email="member@example.com")


@pytest.fixture
def lead(db):
    return User.objects.create_user(email="lead@example.com")


@pytest.fixture
def client_record(db):
    return Client.objects.create(name="Client", slug="client")


@pytest.fixture
def project(client_record):
    return Project.objects.create(client=client_record, name="Project", slug="project")


@pytest.fixture
def lead_membership(lead, project):
    return Membership.objects.create(
        user=lead, project=project, role=Membership.Role.LEAD
    )


@pytest.fixture
def member_membership(member, project):
    return Membership.objects.create(user=member, project=project)
