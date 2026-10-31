from django.template import Context, Template

from apps.context.context import project_context, render_context_markdown
from apps.context.models import Decision, Rule


def test_project_context_groups_rules_and_excludes_other_scope(project, admin):
    company = Rule.objects.create(
        author=admin, title="Company", content="Company body", status="active"
    )
    client = Rule.objects.create(
        client=project.client,
        author=admin,
        title="Client",
        content="Client body",
        status="active",
    )
    project_rule = Rule.objects.create(
        project=project,
        author=admin,
        title="Project",
        content="Project body",
        status="active",
    )
    Rule.objects.create(project=project, author=admin, title="Draft", content="Hidden")

    context = project_context(project)

    assert context["company_rules"] == [company]
    assert context["client_rules"] == [client]
    assert context["project_rules"] == [project_rule]
    assert context["client"] == project.client
    assert context["project"] == project


def test_context_markdown_orders_sections_and_includes_only_approved_decisions(
    project, admin
):
    Rule.objects.create(
        author=admin, title="Company", content="Company body", status="active"
    )
    Rule.objects.create(
        client=project.client,
        author=admin,
        title="Client",
        content="Client body",
        status="active",
    )
    Rule.objects.create(
        project=project,
        author=admin,
        title="Project",
        content="Project body",
        status="active",
    )
    Decision.objects.create(
        project=project,
        text="Approved decision",
        reason="Reason included",
        status=Decision.Status.APPROVED,
    )
    Decision.objects.create(
        project=project,
        text="Proposal",
        reason="Hidden reason",
        status=Decision.Status.PROPOSED,
    )

    markdown = render_context_markdown(project)

    assert markdown.index("## Project") < markdown.index("## Company rules")
    assert markdown.index("## Company rules") < markdown.index("## Client rules")
    assert markdown.index("## Client rules") < markdown.index("## Project rules")
    assert markdown.index("## Project rules") < markdown.index("## Decisions in force")
    assert "Approved decision" in markdown and "Reason: Reason included" in markdown
    assert "Proposal" not in markdown and "Hidden reason" not in markdown


def test_markdown_filter_does_not_render_script_element():
    rendered = Template("{% load markdown %}{{ value|markdown }}").render(
        Context({"value": "<script>alert(1)</script>"})
    )

    assert "<script" not in rendered
