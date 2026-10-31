import pytest
from django.db import IntegrityError, transaction

from apps.projects.models import (
    Client,
    Membership,
    Project,
    Repository,
    normalize_remote,
)


def test_full_slug_and_lookup(project):
    assert project.full_slug == "cliente-x/app-gestion"
    assert Project.objects.get_by_full_slug(project.full_slug) == project


def test_same_project_slug_in_different_clients(project):
    other_client = Client.objects.create(name="Cliente Y", slug="cliente-y")

    other_project = Project.objects.create(
        client=other_client,
        name="Otra app",
        slug=project.slug,
    )

    assert other_project.full_slug == "cliente-y/app-gestion"
    assert Project.objects.filter(slug=project.slug).count() == 2


def test_duplicate_project_slug_within_client_is_rejected(project):
    with pytest.raises(IntegrityError), transaction.atomic():
        Project.objects.create(
            client=project.client, name="Duplicada", slug=project.slug
        )


def test_active_excludes_projects_with_inactive_client(project):
    project.client.is_active = False
    project.client.save()

    assert project not in Project.objects.active()


def test_visible_to_for_admin_and_member(admin, member, project, client_record):
    other_project = Project.objects.create(
        client=client_record,
        name="Otro proyecto",
        slug="otro-proyecto",
    )
    Membership.objects.create(user=member, project=project)

    assert set(Project.objects.visible_to(admin)) == {project, other_project}
    assert list(Project.objects.visible_to(member)) == [project]


def test_duplicate_membership_is_rejected(member, project):
    Membership.objects.create(user=member, project=project)

    with pytest.raises(IntegrityError), transaction.atomic():
        Membership.objects.create(user=member, project=project)


def test_memberships_follow_user_deactivation_and_deletion(member, project):
    membership = Membership.objects.create(user=member, project=project)

    member.is_active = False
    member.save()
    assert Membership.objects.filter(pk=membership.pk).exists()

    member.delete()
    assert not Membership.objects.filter(pk=membership.pk).exists()


def test_deleting_project_deletes_memberships(member, project):
    membership = Membership.objects.create(user=member, project=project)

    project.delete()

    assert not Membership.objects.filter(pk=membership.pk).exists()


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("git@github.com:HappyAndroids/App.git", "github.com/happyandroids/app"),
        ("https://github.com/HappyAndroids/App.git/", "github.com/happyandroids/app"),
        ("ssh://git@github.com/HappyAndroids/App", "github.com/happyandroids/app"),
        (
            "ssh://git@github.com:2222/HappyAndroids/App.git",
            "github.com/happyandroids/app",
        ),
        (
            "https://github.com:8443/HappyAndroids/App/",
            "github.com/happyandroids/app",
        ),
        ("git@gitlab.com:Group/SubGroup/App.git", "gitlab.com/group/subgroup/app"),
    ],
)
def test_normalize_remote(url, expected):
    assert normalize_remote(url) == expected


def test_duplicate_remote_across_projects_is_rejected(project, client_record):
    other_project = Project.objects.create(
        client=client_record,
        name="Otro proyecto",
        slug="otro-proyecto",
    )
    Repository.objects.create(
        project=project,
        url="git@github.com:HappyAndroids/app.git",
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        Repository.objects.create(
            project=other_project,
            url="https://github.com/happyandroids/app",
        )


def test_find_project_by_remote(project):
    Repository.objects.create(
        project=project,
        url="git@github.com:happyandroids/app.git",
    )

    assert (
        Repository.objects.find_project("https://github.com/HappyAndroids/app.git")
        == project
    )
    assert Repository.objects.find_project("git@github.com:unknown/app.git") is None
