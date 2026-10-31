from apps.projects.models import Membership


def project_role(user, project):
    """shortcut: use memberships until the central permission service arrives."""
    if not user.is_authenticated:
        return None
    if user.is_admin:
        return "admin"
    return (
        Membership.objects.filter(user=user, project=project)
        .values_list("role", flat=True)
        .first()
    )


def can_propose(user, project):
    return project_role(user, project) in {"admin", "lead", "member"}


def can_manage(user, project):
    return project_role(user, project) in {"admin", "lead"}


def can_manage_rule(user, rule):
    if not user.is_authenticated:
        return False
    if rule.project_id is None:
        return user.is_admin
    return can_manage(user, rule.project) or (
        rule.status == rule.Status.PROPOSED and rule.author_id == user.pk
    )
