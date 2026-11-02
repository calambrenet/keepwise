from contextvars import ContextVar

_audit_context = ContextVar("keepwise_audit_context", default=None)


def set_context(**values):
    context = {**(_audit_context.get() or {}), **values}
    return _audit_context.set(context)


def reset_context(token):
    _audit_context.reset(token)


def get_context():
    return _audit_context.get() or {}
