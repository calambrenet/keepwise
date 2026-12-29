from django.template.loader import render_to_string

from apps.context.models import Decision, Rule


def project_context(project):
    rules = list(Rule.objects.for_project(project))
    return {
        "client": project.client,
        "project": project,
        "company_rules": [
            rule for rule in rules if not rule.client_id and not rule.project_id
        ],
        "client_rules": [rule for rule in rules if rule.client_id],
        "project_rules": [rule for rule in rules if rule.project_id],
        "decisions": project.decisions.filter(status=Decision.Status.APPROVED)
        .select_related("author")
        .order_by("-decided_on", "-created_at"),
    }


def render_context_markdown(project):
    return render_to_string("context/project_context.md", project_context(project))


def render_agent_instructions(project):
    return render_to_string(
        "context/agent_instructions.md",
        {"client": project.client, "project": project},
    )
