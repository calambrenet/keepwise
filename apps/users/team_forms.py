from django import forms
from django.contrib.auth import get_user_model

from apps.users.models import Team

User = get_user_model()


class TeamForm(forms.ModelForm):
    class Meta:
        model = Team
        fields = ["name", "members"]
        widgets = {"members": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        members = User.objects.filter(is_active=True)
        if self.instance.pk:
            members = members | self.instance.members.all()
        self.fields["members"].queryset = members.order_by("email")
