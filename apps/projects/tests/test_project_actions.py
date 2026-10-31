import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.projects.models import Membership, Project, Repository

User = get_user_model()


def action_url(name, project, *args):
    return reverse(name, args=[project.client.slug, project.slug, *args])


def test_add_member_offers_only_active_nonmembers(client, admin, member, project):
    existing = User.objects.create_user(email="existing@example.com")
    User.objects.create_user(email="inactive@example.com", is_active=False)
    Membership.objects.create(user=existing, project=project)
    client.force_login(admin)
    detail_url = action_url("project_detail", project)

    form = client.get(detail_url).context["member_form"]
    assert set(form.fields["user"].queryset) == {admin, member}

    response = client.post(
        action_url("project_member_add", project),
        {"user": member.pk, "role": Membership.Role.LEAD},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert "projects/_members.html" in [
        template.name for template in response.templates
    ]
    membership = Membership.objects.get(user=member, project=project)
    assert membership.role == Membership.Role.LEAD
    assert member.email in response.content.decode()


def test_duplicate_membership_shows_error_in_partial(client, admin, member, project):
    Membership.objects.create(user=member, project=project)
    client.force_login(admin)

    response = client.post(
        action_url("project_member_add", project),
        {"user": member.pk, "role": Membership.Role.MEMBER},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert "projects/_members.html" in [
        template.name for template in response.templates
    ]
    assert response.context["member_form"].errors["user"]
    assert Membership.objects.filter(user=member, project=project).count() == 1


def test_change_member_role(client, admin, member, project):
    membership = Membership.objects.create(
        user=member,
        project=project,
        role=Membership.Role.LEAD,
    )
    client.force_login(admin)

    response = client.post(
        action_url("project_member_role", project, membership.pk),
        {"role": Membership.Role.MEMBER},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    membership.refresh_from_db()
    assert membership.role == Membership.Role.MEMBER


def test_remove_member_loses_access(client, admin, member, project):
    membership = Membership.objects.create(user=member, project=project)
    client.force_login(admin)

    response = client.post(
        action_url("project_member_remove", project, membership.pk),
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert not Membership.objects.filter(pk=membership.pk).exists()
    client.force_login(member)
    assert project.name not in client.get(reverse("project_list")).content.decode()
    assert client.get(action_url("project_detail", project)).status_code == 404


def test_add_repository(client, admin, project):
    client.force_login(admin)

    response = client.post(
        action_url("project_repository_add", project),
        {"url": "git@github.com:happyandroids/app.git", "default_branch": "main"},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert "projects/_repositories.html" in [
        template.name for template in response.templates
    ]
    repository = Repository.objects.get(project=project)
    assert repository.default_branch == "main"
    assert repository.remote_key == "github.com/happyandroids/app"
    assert repository.url in response.content.decode()


def test_taken_remote_shows_error_in_partial(client, admin, project, client_record):
    other_project = Project.objects.create(
        client=client_record,
        name="Otro proyecto",
        slug="otro-proyecto",
    )
    Repository.objects.create(
        project=project,
        url="git@github.com:HappyAndroids/app.git",
    )
    client.force_login(admin)

    response = client.post(
        action_url("project_repository_add", other_project),
        {"url": "https://github.com/happyandroids/app", "default_branch": "main"},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    assert "projects/_repositories.html" in [
        template.name for template in response.templates
    ]
    assert response.context["repository_form"].errors["url"]
    assert Repository.objects.count() == 1


def test_remove_repository_frees_remote(client, admin, project, client_record):
    other_project = Project.objects.create(
        client=client_record,
        name="Otro proyecto",
        slug="otro-proyecto",
    )
    repository = Repository.objects.create(
        project=project,
        url="git@github.com:happyandroids/app.git",
    )
    client.force_login(admin)

    response = client.post(
        action_url("project_repository_remove", project, repository.pk),
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert not Repository.objects.filter(pk=repository.pk).exists()

    response = client.post(
        action_url("project_repository_add", other_project),
        {"url": "https://github.com/happyandroids/app", "default_branch": "main"},
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert Repository.objects.get().project == other_project


def test_members_cannot_post_to_project_actions(client, member, project):
    membership = Membership.objects.create(user=member, project=project)
    repository = Repository.objects.create(
        project=project,
        url="git@github.com:happyandroids/app.git",
    )
    client.force_login(member)
    urls = [
        action_url("project_member_add", project),
        action_url("project_member_role", project, membership.pk),
        action_url("project_member_remove", project, membership.pk),
        action_url("project_repository_add", project),
        action_url("project_repository_remove", project, repository.pk),
    ]

    for url in urls:
        assert client.post(url).status_code == 403


def test_member_sees_members_and_repositories_read_only(client, member, project):
    Membership.objects.create(user=member, project=project)
    repository = Repository.objects.create(
        project=project,
        url="git@github.com:happyandroids/app.git",
    )
    client.force_login(member)

    response = client.get(action_url("project_detail", project))
    content = response.content.decode()

    assert response.status_code == 200
    assert member.email in content
    assert repository.url in content
    assert action_url("project_member_add", project) not in content
    assert action_url("project_repository_add", project) not in content


@pytest.mark.django_db
def test_project_detail_actions_follow_admin_lead_member_policy(
    client, admin, member, project
):
    lead = User.objects.create_user(email="lead@example.com")
    Membership.objects.create(user=lead, project=project, role=Membership.Role.LEAD)
    Membership.objects.create(user=member, project=project)

    admin_only_urls = (
        action_url("project_edit", project),
        action_url("project_member_add", project),
        action_url("project_repository_add", project),
    )
    shared_urls = (
        action_url("project_context_preview", project),
        action_url("project_rule_create", project),
        action_url("decision_create", project),
    )

    for user, is_admin in ((admin, True), (lead, False), (member, False)):
        client.force_login(user)
        response = client.get(action_url("project_detail", project))
        assert response.status_code == 200
        content = response.content.decode()
        for url in admin_only_urls:
            assert (url in content) is is_admin
        for url in shared_urls:
            assert url in content
