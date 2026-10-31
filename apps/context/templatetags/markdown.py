import nh3
from django import template
from django.utils.safestring import mark_safe
from markdown_it import MarkdownIt

register = template.Library()
markdown_parser = MarkdownIt("commonmark", {"html": False})


@register.filter
def markdown(value):
    rendered = markdown_parser.render(str(value or ""))
    return mark_safe(nh3.clean(rendered))
