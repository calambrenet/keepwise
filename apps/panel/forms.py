from django.forms.renderers import TemplatesSetting


class PanelFormRenderer(TemplatesSetting):
    """Render every form field with the panel's shared field template."""

    field_template_name = "panel/forms/field.html"
