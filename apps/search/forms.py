from django import forms
from django.utils.translation import gettext_lazy as _


class SearchCollectionsFieldMixin:
    def set_collections(self, collections, current):
        choices = [(name, name) for name in dict.fromkeys(collections)]
        available = set(collections)
        choices.extend(
            (name, _("%(name)s (not listed by Onyx)") % {"name": name})
            for name in current
            if name not in available
        )
        self.fields["search_collections"].choices = choices


class ClientSearchSourcesForm(SearchCollectionsFieldMixin, forms.Form):
    search_collections = forms.MultipleChoiceField(
        label=_("Document sets"),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, collections, current, disabled=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.set_collections(collections, current)
        self.fields["search_collections"].disabled = disabled


class ProjectSearchSourcesForm(SearchCollectionsFieldMixin, forms.Form):
    search_collections = forms.MultipleChoiceField(
        label=_("Document sets"),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    ingestion_target = forms.IntegerField(
        label=_("Ingestion target (cc-pair ID)"),
        help_text=_(
            "The Onyx connector-credential pair that receives project documents."
        ),
        required=False,
        min_value=1,
    )

    def __init__(self, *args, collections, current, disabled=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.set_collections(collections, current)
        self.fields["search_collections"].disabled = disabled
        self.fields["ingestion_target"].disabled = disabled

    def clean_ingestion_target(self):
        value = self.cleaned_data["ingestion_target"]
        return str(value) if value is not None else ""
