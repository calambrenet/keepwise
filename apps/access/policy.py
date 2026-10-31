from django.core.exceptions import PermissionDenied

from apps.context.models import Decision, Rule
from apps.projects.models import Membership, Project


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
    "users.manage": _is_admin,
    "teams.manage": _is_admin,
    "clients.manage": _is_admin,
    "projects.create": _is_admin,
    "rules.manage_shared": _is_admin,
    "project.view": _can_project_view,
    "project.edit": _can_project_admin,
    "project.manage_members": _can_project_admin,
    "project.manage_repositories": _can_project_admin,
    "project.propose": _can_project_propose,
    "project.approve": _can_project_approve,
    "rule.view": _can_view_rule,
    "rule.edit": _can_edit_rule,
    "rule.change_status": _can_change_rule_status,
    "decision.view": _can_view_decision,
    "decision.edit": _can_edit_decision,
    "decision.change_status": _can_change_decision_status,
}


def can(user, action, obj=None):
    try:
        predicate = ACTIONS[action]
    except (KeyError, TypeError):
        raise ValueError(f"Unknown permission action: {action}") from None
    return _active(user) and predicate(user, obj)


def require(user, action, obj=None):
    if not can(user, action, obj):
        raise PermissionDenied
