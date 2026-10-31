from django.db import models
from django.utils.translation import gettext_lazy as _


class Organization(models.Model):
    name = models.CharField(_("name"), max_length=150, blank=True)

    class Meta:
        verbose_name = _("organization")
        verbose_name_plural = _("organization")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(pk=1), name="organization_singleton"
            ),
        ]

    def __str__(self):
        return self.name

    @classmethod
    def load(cls):
        organization, _ = cls.objects.get_or_create(pk=1)
        return organization
