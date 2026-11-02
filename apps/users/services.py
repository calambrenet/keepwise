from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.exceptions import ValidationError
from django.db import transaction
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils.translation import gettext_lazy as _

from apps.audit.services import record
from apps.users.models import User


def send_invitation(user, request):
    context = {
        "user": user,
        "uid": urlsafe_base64_encode(force_bytes(user.pk)),
        "token": default_token_generator.make_token(user),
        "protocol": "https" if request.is_secure() else "http",
        "domain": request.get_host(),
    }
    subject = render_to_string("users/invitation_subject.txt", context).strip()
    body = render_to_string("users/invitation_email.txt", context)
    mail.send_mail(subject, body, None, [user.email])
    record("user.invitation_sent", obj=user)


def ensure_admin_remains(user, *, role, is_active):
    with transaction.atomic():
        active_admin_ids = set(
            User.objects.select_for_update()
            .filter(role=User.Role.ADMIN, is_active=True)
            .values_list("pk", flat=True)
        )
        removes_last_admin = (
            user.pk in active_admin_ids
            and len(active_admin_ids) == 1
            and (role != User.Role.ADMIN or not is_active)
        )
        if removes_last_admin:
            raise ValidationError(_("At least one active administrator is required."))
