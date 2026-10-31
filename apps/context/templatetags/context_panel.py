from django import template

from apps.access.policy import can
from apps.context.models import Decision, Rule

register = template.Library()


@register.inclusion_tag("context/_project_cards.html")
def project_context_cards(project, user):
    return {
        "project": project,
        "active_rule_count": Rule.objects.filter(
            project=project, status=Rule.Status.ACTIVE
        ).count(),
        "pending_rule_count": Rule.objects.filter(
            project=project, status=Rule.Status.PROPOSED
        ).count(),
        "approved_decision_count": Decision.objects.filter(
            project=project, status=Decision.Status.APPROVED
        ).count(),
        "pending_decision_count": Decision.objects.filter(
            project=project, status=Decision.Status.PROPOSED
        ).count(),
        "can_propose_context": can(user, "project.propose", project),
    }
