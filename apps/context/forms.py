from django import forms
from django.utils.translation import gettext_lazy as _

from apps.context.models import Decision, Rule


class RuleForm(forms.ModelForm):
    class Meta:
        model = Rule
        fields = ["title", "content", "order"]
        widgets = {"content": forms.Textarea(attrs={"rows": 8})}


class DecisionForm(forms.ModelForm):
    class Meta:
        model = Decision
        fields = ["text", "reason", "origin", "decided_on", "supersedes"]
        widgets = {
            "text": forms.Textarea(attrs={"rows": 4}),
            "reason": forms.Textarea(attrs={"rows": 3}),
            "decided_on": forms.DateInput(attrs={"type": "date"}),
        }
        help_texts = {"supersedes": _("Optionally replace an approved decision.")}

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["supersedes"].queryset = Decision.objects.filter(
            project=project, status=Decision.Status.APPROVED
        ).exclude(pk=self.instance.pk)
        self.fields["supersedes"].required = False
        self.fields["supersedes"].empty_label = _("No decision")
