from django import forms
from django.utils.translation import gettext_lazy as _

from apps.tokens.models import PersonalAccessToken
from apps.tokens.services import EXPIRY_DAYS


class TokenCreateForm(forms.Form):
    name = forms.CharField(label=_("Name"), max_length=100)
    scope = forms.ChoiceField(
        choices=PersonalAccessToken.Scope.choices,
        initial=PersonalAccessToken.Scope.READ,
        label=_("Scope"),
        widget=forms.RadioSelect,
    )
    days = forms.TypedChoiceField(
        choices=[(days, _("%(days)s days") % {"days": days}) for days in EXPIRY_DAYS],
        coerce=int,
        initial=90,
        label=_("Expires after"),
    )
