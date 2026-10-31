from django import template

from apps.access.policy import can as user_can

register = template.Library()


@register.simple_tag(takes_context=True)
def can(context, action, obj=None):
    return user_can(context["user"], action, obj)
