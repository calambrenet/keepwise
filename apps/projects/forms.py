from django import forms
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _

from apps.projects.models import (
    Client,
    Membership,
    Project,
    Repository,
    normalize_remote,
)
from apps.users.team_forms import user_choice_label

User = get_user_model()


class ClientForm(forms.ModelForm):
    class Meta:
        model = Client
        fields = ["name", "slug", "description", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["slug"].disabled = True


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ["client", "name", "slug", "description", "stack", "is_active"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "stack": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["client"].empty_label = _("Select a client")
        if self.instance.pk:
            self.fields["client"].disabled = True
            self.fields["slug"].disabled = True


class MembershipForm(forms.ModelForm):
    class Meta:
        model = Membership
        fields = ["user", "role"]

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["user"].queryset = (
            User.objects.filter(is_active=True)
            .exclude(project_memberships__project=project)
            .order_by("email")
        )
        self.fields["user"].empty_label = _("Select a user")
        self.fields["user"].label_from_instance = user_choice_label


class MembershipRoleForm(forms.ModelForm):
    class Meta:
        model = Membership
        fields = ["role"]


class RepositoryForm(forms.ModelForm):
    class Meta:
        model = Repository
        fields = ["url", "default_branch"]

    def clean_url(self):
        url = self.cleaned_data["url"]
        remote_key = normalize_remote(url)
        repositories = Repository.objects.filter(remote_key=remote_key)
        if self.instance.pk:
            repositories = repositories.exclude(pk=self.instance.pk)
        if repositories.exists():
            raise forms.ValidationError(
                _("A repository with this remote already exists.")
            )
        return url
