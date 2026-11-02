from django.core.exceptions import PermissionDenied

from apps.context.models import Decision, Rule
from apps.projects.models import Membership, Project
from apps.tokens.models import PersonalAccessToken


def _active(user):
    return user.is_authenticated and user.is_active


def project_role(user, project):
    if not _active(user) or project.pk is None:
        return None

    cache = getattr(user, "_access_project_roles", None)
    if cache is None:
        cache = user._access_project_roles = {}
    if project.pk not in cache:
        cache[project.pk] = (
            "admin"
            if user.is_admin
            else Membership.objects.filter(user_id=user.pk, project_id=project.pk)
            .values_list("role", flat=True)
            .first()
        )
    return cache[project.pk]


def visible_projects(user):
    if not _active(user):
        return Project.objects.none()
    if user.is_admin:
        return Project.objects.all()
    return Project.objects.active().filter(memberships__user_id=user.pk)


def _can_view_project(user, project):
    if not isinstance(project, Project):
        return False
    role = project_role(user, project)
    if role == "admin":
        return True
    return (
        role in {Membership.Role.LEAD, Membership.Role.MEMBER}
        and project.is_active
        and project.client.is_active
    )


def _is_admin(user, _obj):
    return user.is_admin


def _can_project_view(user, project):
    return _can_view_project(user, project)


def _can_project_admin(user, project):
    return _can_view_project(user, project) and project_role(user, project) == "admin"


def _can_project_propose(user, project):
    return _can_view_project(user, project) and project_role(user, project) in {
        "admin",
        Membership.Role.LEAD,
        Membership.Role.MEMBER,
    }


def _can_project_approve(user, project):
    return _can_view_project(user, project) and project_role(user, project) in {
        "admin",
        Membership.Role.LEAD,
    }


def _can_view_rule(user, rule):
    if not isinstance(rule, Rule):
        return False
    if rule.project_id is None:
        return user.is_admin
    return can(user, "project.view", rule.project)


def _can_edit_rule(user, rule):
    if not isinstance(rule, Rule):
        return False
    if rule.project_id is None:
        return user.is_admin
    return can(user, "project.approve", rule.project) or (
        rule.status == Rule.Status.PROPOSED
        and rule.author_id == user.pk
        and can(user, "project.view", rule.project)
    )


def _can_change_rule_status(user, rule):
    if not isinstance(rule, Rule):
        return False
    if rule.project_id is None:
        return user.is_admin
    return can(user, "project.approve", rule.project)


def _can_view_decision(user, decision):
    return isinstance(decision, Decision) and can(
        user, "project.view", decision.project
    )


def _can_edit_decision(user, decision):
    return (
        isinstance(decision, Decision)
        and decision.status == Decision.Status.PROPOSED
        and can(user, "project.view", decision.project)
        and (
            can(user, "project.approve", decision.project)
            or decision.author_id == user.pk
        )
    )


def _can_change_decision_status(user, decision):
    return isinstance(decision, Decision) and can(
        user, "project.approve", decision.project
    )


ACTIONS = {
    "users.manage": ("write", _is_admin),
    "teams.manage": ("write", _is_admin),
    "clients.manage": ("write", _is_admin),
    "projects.create": ("write", _is_admin),
    "rules.manage_shared": ("write", _is_admin),
    "project.view": ("read", _can_project_view),
    "project.edit": ("write", _can_project_admin),
    "project.manage_members": ("write", _can_project_admin),
    "project.manage_repositories": ("write", _can_project_admin),
    "project.propose": ("write", _can_project_propose),
    "project.approve": ("write", _can_project_approve),
    "rule.view": ("read", _can_view_rule),
    "rule.edit": ("write", _can_edit_rule),
    "rule.change_status": ("write", _can_change_rule_status),
    "decision.view": ("read", _can_view_decision),
    "decision.edit": ("write", _can_edit_decision),
    "decision.change_status": ("write", _can_change_decision_status),
    "tokens.manage_own": ("write", lambda user, obj: True),
    "tokens.manage_all": ("write", _is_admin),
    "audit.view": ("read", _is_admin),
    "search.view_status": ("read", _is_admin),
    "token.revoke": (
        "write",
        lambda user, token: (
            isinstance(token, PersonalAccessToken)
            and (token.user_id == user.pk or user.is_admin)
        ),
    ),
}


def can(user, action, obj=None, token=None):
    try:
        kind, predicate = ACTIONS[action]
    except (KeyError, TypeError):
        raise ValueError(f"Unknown permission action: {action}") from None
    if not _active(user):
        return False
    if token is not None:
        if (
            token.user_id != user.pk
            or token.status != PersonalAccessToken.Status.ACTIVE
        ):
            return False
        if kind == "write" and token.scope != PersonalAccessToken.Scope.WRITE:
            return False
    return predicate(user, obj)


def require(user, action, obj=None, token=None):
    if not can(user, action, obj, token):
        raise PermissionDenied
