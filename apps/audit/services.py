from apps.audit.context import get_context
from apps.audit.models import AuditEvent

_UNSET = object()


def _object_repr(obj):
    for attribute in ("full_slug", "slug", "email", "prefix", "name"):
        value = getattr(obj, attribute, None)
        if value:
            return str(value)[:150]
    return f"{obj._meta.verbose_name} #{obj.pk}"[:150]


def record(
    action,
    *,
    actor=_UNSET,
    obj=None,
    project=None,
    outcome=AuditEvent.Outcome.SUCCESS,
    metadata=None,
):
    context = get_context()
    if actor is _UNSET:
        actor = context.get("actor")
    if actor is not None and not actor.is_authenticated:
        actor = None

    token = context.get("token")
    if project is None and obj is not None:
        if obj._meta.label_lower == "projects.project":
            project = obj
        else:
            project = getattr(obj, "project", None)

    event = AuditEvent(
        actor=actor,
        actor_email=actor.email if actor else "",
        source=context.get("source", AuditEvent.Source.SYSTEM),
        token=token,
        token_prefix=token.prefix if token else "",
        action=action,
        outcome=outcome,
        object_type=obj._meta.label_lower if obj is not None else "",
        object_id=str(obj.pk) if obj is not None and obj.pk is not None else "",
        object_repr=_object_repr(obj) if obj is not None else "",
        project=project,
        metadata=metadata or {},
        ip=context.get("ip"),
        user_agent=context.get("user_agent", "")[:200],
    )
    event.save()
    return event
