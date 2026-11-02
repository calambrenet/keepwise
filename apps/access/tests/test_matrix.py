import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.access.policy import ACTIONS, can, project_role, require, visible_projects
from apps.context.models import Decision, Rule
from apps.projects.models import Client, Membership, Project
from apps.tokens.models import PersonalAccessToken
from apps.tokens.services import create_token

User = get_user_model()


@pytest.fixture
def policy_data(db):
    actors = {
        "anonymous": AnonymousUser(),
        "inactive_admin": User.objects.create_user(
            email="inactive@example.com", role=User.Role.ADMIN, is_active=False
        ),
        "admin": User.objects.create_user(
            email="admin@example.com", role=User.Role.ADMIN
        ),
        "lead": User.objects.create_user(email="lead@example.com"),
        "member": User.objects.create_user(email="member@example.com"),
        "other_member": User.objects.create_user(email="other-member@example.com"),
        "outsider": User.objects.create_user(email="outsider@example.com"),
        "superuser_member": User.objects.create_user(
            email="superuser-member@example.com",
            is_superuser=True,
        ),
    }
    client = Client.objects.create(name="Client", slug="client")
    inactive_client = Client.objects.create(
        name="Inactive client", slug="inactive-client", is_active=False
    )
    project = Project.objects.create(client=client, name="Project", slug="project")
    inactive_project = Project.objects.create(
        client=client, name="Inactive project", slug="inactive-project", is_active=False
    )
    inactive_client_project = Project.objects.create(
        client=inactive_client, name="Inactive client project", slug="project"
    )

    for actor_name, role in (
        ("lead", Membership.Role.LEAD),
        ("member", Membership.Role.MEMBER),
        ("other_member", Membership.Role.MEMBER),
        ("superuser_member", Membership.Role.MEMBER),
    ):
        Membership.objects.create(user=actors[actor_name], project=project, role=role)
        Membership.objects.create(
            user=actors[actor_name], project=inactive_project, role=role
        )
        Membership.objects.create(
            user=actors[actor_name], project=inactive_client_project, role=role
        )

    rules = {}
    scopes = {
        "company": {},
        "client": {"client": client},
        "project": {"project": project},
        "inactive_project": {"project": inactive_project},
    }
    for scope_name, scope in scopes.items():
        for status in Rule.Status.values:
            rules[f"{scope_name}_{status}"] = Rule.objects.create(
                **scope,
                title=f"{scope_name} {status}",
                content="Rule content",
                status=status,
                author=actors["member"],
            )

    decisions = {}
    for project_name, target_project in (
        ("project", project),
        ("inactive_project", inactive_project),
        ("inactive_client_project", inactive_client_project),
    ):
        for status in Decision.Status.values:
            decisions[f"{project_name}_{status}"] = Decision.objects.create(
                project=target_project,
                text=f"{project_name} {status}",
                status=status,
                author=actors["member"],
            )

    tokens = {
        actor_name: {
            scope: create_token(
                actor,
                f"{actor_name} {scope}",
                scope,
                30,
            )[0]
            for scope in (
                PersonalAccessToken.Scope.READ,
                PersonalAccessToken.Scope.WRITE,
            )
        }
        for actor_name, actor in actors.items()
        if actor.is_authenticated
    }

    return {
        "actors": actors,
        "client": client,
        "inactive_client": inactive_client,
        "project": project,
        "inactive_project": inactive_project,
        "inactive_client_project": inactive_client_project,
        "rules": rules,
        "decisions": decisions,
        "tokens": tokens,
    }


@pytest.mark.django_db
def test_policy_matrix_covers_every_action_and_scope(policy_data):
    actors = policy_data["actors"]
    project = policy_data["project"]
    inactive_projects = (
        policy_data["inactive_project"],
        policy_data["inactive_client_project"],
    )
    rules = policy_data["rules"]
    decisions = policy_data["decisions"]
    matrix = []

    admin_only = {"admin"}
    visible_project = {
        "admin",
        "lead",
        "member",
        "other_member",
        "superuser_member",
    }
    project_approvers = {"admin", "lead"}
    for action in (
        "users.manage",
        "teams.manage",
        "clients.manage",
        "projects.create",
        "rules.manage_shared",
        "audit.view",
        "search.view_status",
    ):
        matrix.append((action, None, admin_only))

    for action in (
        "project.view",
        "project.propose",
        "project.approve",
        "project.edit",
        "project.manage_members",
        "project.manage_repositories",
    ):
        allowed = {
            "project.view": visible_project,
            "project.propose": visible_project,
            "project.approve": project_approvers,
            "project.edit": admin_only,
            "project.manage_members": admin_only,
            "project.manage_repositories": admin_only,
        }[action]
        matrix.append((action, project, allowed))
        for inactive_project in inactive_projects:
            matrix.append((action, inactive_project, admin_only))

    for action in ("rule.view", "rule.edit", "rule.change_status"):
        for rule_name, rule in rules.items():
            if rule_name.startswith(("company_", "client_")):
                allowed = admin_only
            elif rule_name.startswith("inactive_project_"):
                allowed = admin_only
            elif action == "rule.view":
                allowed = visible_project
            elif action == "rule.change_status":
                allowed = project_approvers
            elif rule.status == Rule.Status.PROPOSED:
                allowed = project_approvers | {"member"}
            else:
                allowed = project_approvers
            matrix.append((action, rule, allowed))

    for action in ("decision.view", "decision.edit", "decision.change_status"):
        for decision_name, decision in decisions.items():
            if decision_name.startswith(
                ("inactive_project_", "inactive_client_project_")
            ):
                if action in {"decision.view", "decision.change_status"}:
                    allowed = admin_only
                elif decision.status == Decision.Status.PROPOSED:
                    allowed = admin_only
                else:
                    allowed = set()
            elif action == "decision.view":
                allowed = visible_project
            elif action == "decision.change_status":
                allowed = project_approvers
            elif decision.status == Decision.Status.PROPOSED:
                allowed = project_approvers | {"member"}
            else:
                allowed = set()
            matrix.append((action, decision, allowed))

    active_actors = {
        "admin",
        "lead",
        "member",
        "other_member",
        "outsider",
        "superuser_member",
    }
    matrix.extend(
        (
            ("tokens.manage_own", None, active_actors),
            ("tokens.manage_all", None, admin_only),
        )
    )
    for owner_name, owner_tokens in policy_data["tokens"].items():
        for token in owner_tokens.values():
            owner_actions = {owner_name} if owner_name in active_actors else set()
            matrix.append(("token.revoke", token, admin_only | owner_actions))

    assert {action for action, _, _ in matrix} == set(ACTIONS)
    for action, obj, allowed_actors in matrix:
        for actor_name, user in actors.items():
            allowed = actor_name in allowed_actors
            assert can(user, action, obj) is allowed, (
                action,
                obj,
                actor_name,
            )
            actor_tokens = policy_data["tokens"].get(actor_name)
            if actor_tokens:
                assert can(user, action, obj, token=actor_tokens["write"]) is allowed
                expected_read = allowed and ACTIONS[action][0] == "read"
                assert (
                    can(user, action, obj, token=actor_tokens["read"]) is expected_read
                )

    member_token = policy_data["tokens"]["member"][PersonalAccessToken.Scope.WRITE]
    assert not can(actors["other_member"], "project.view", project, token=member_token)


@pytest.mark.django_db
def test_visible_projects_preserves_admin_and_member_visibility(policy_data):
    actors = policy_data["actors"]
    expected_all = {
        policy_data["project"],
        policy_data["inactive_project"],
        policy_data["inactive_client_project"],
    }
    assert set(visible_projects(actors["admin"])) == expected_all
    assert set(visible_projects(actors["member"])) == {policy_data["project"]}
    assert set(visible_projects(actors["other_member"])) == {policy_data["project"]}
    assert set(visible_projects(actors["superuser_member"])) == {policy_data["project"]}
    assert not visible_projects(actors["outsider"]).exists()
    assert not visible_projects(actors["inactive_admin"]).exists()
    assert not visible_projects(actors["anonymous"]).exists()


@pytest.mark.django_db
def test_permission_policy_rejects_unknown_actions_and_denials(policy_data):
    with pytest.raises(ValueError, match="Unknown permission action"):
        can(policy_data["actors"]["admin"], "project.veiw", policy_data["project"])

    with pytest.raises(PermissionDenied):
        require(policy_data["actors"]["member"], "users.manage")
    require(policy_data["actors"]["admin"], "users.manage")


@pytest.mark.django_db
def test_project_role_is_cached_per_user_and_project(policy_data):
    lead = policy_data["actors"]["lead"]
    project = policy_data["project"]

    with CaptureQueriesContext(connection) as queries:
        assert project_role(lead, project) == Membership.Role.LEAD
        assert project_role(lead, project) == Membership.Role.LEAD

    assert len(queries) == 1
    assert project_role(policy_data["actors"]["anonymous"], project) is None
    assert project_role(policy_data["actors"]["inactive_admin"], project) is None
