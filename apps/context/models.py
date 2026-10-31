from django.conf import settings
from django.db import models
from django.db.models import Case, IntegerField, Q, Value, When
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class RuleQuerySet(models.QuerySet):
    def for_project(self, project):
        return (
            self.filter(status=Rule.Status.ACTIVE)
            .filter(
                Q(project=project)
                | Q(client=project.client)
                | Q(client__isnull=True, project__isnull=True)
            )
            .annotate(
                level_order=Case(
                    When(client__isnull=True, project__isnull=True, then=Value(0)),
                    When(project__isnull=True, then=Value(1)),
                    default=Value(2),
                    output_field=IntegerField(),
                )
            )
            .order_by("level_order", "order", "title")
        )


class Rule(models.Model):
    class Status(models.TextChoices):
        PROPOSED = "proposed", _("Proposed")
        ACTIVE = "active", _("Active")
        ARCHIVED = "archived", _("Archived")

    client = models.ForeignKey(
        "projects.Client",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="rules",
        verbose_name=_("client"),
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="rules",
        verbose_name=_("project"),
    )
    title = models.CharField(_("title"), max_length=200)
    content = models.TextField(_("content"))
    order = models.IntegerField(_("order"), default=0)
    status = models.CharField(
        _("status"), max_length=10, choices=Status.choices, default=Status.PROPOSED
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="authored_rules",
        verbose_name=_("author"),
    )
    version = models.PositiveIntegerField(_("version"), default=1)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    objects = RuleQuerySet.as_manager()

    class Meta:
        verbose_name = _("rule")
        verbose_name_plural = _("rules")
        constraints = [
            models.CheckConstraint(
                condition=~Q(client__isnull=False, project__isnull=False),
                name="context_rule_one_scope",
            ),
        ]
        ordering = ["order", "title"]

    def __str__(self):
        return self.title


class RuleRevision(models.Model):
    rule = models.ForeignKey(
        Rule,
        on_delete=models.CASCADE,
        related_name="revisions",
        verbose_name=_("rule"),
    )
    version = models.PositiveIntegerField(_("version"))
    title = models.CharField(_("title"), max_length=200)
    content = models.TextField(_("content"))
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="authored_rule_revisions",
        verbose_name=_("author"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        verbose_name = _("rule revision")
        verbose_name_plural = _("rule revisions")

    def __str__(self):
        return f"{self.rule} v{self.version}"


class Decision(models.Model):
    class Origin(models.TextChoices):
        MANUAL = "manual", _("Manual")
        MEETING = "meeting", _("Meeting")
        CHAT = "chat", _("Chat")
        PULL_REQUEST = "pull_request", _("Pull request")
        OTHER = "other", _("Other")

    class Status(models.TextChoices):
        PROPOSED = "proposed", _("Proposed")
        APPROVED = "approved", _("Approved")
        REJECTED = "rejected", _("Rejected")
        SUPERSEDED = "superseded", _("Superseded")

    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.PROTECT,
        related_name="decisions",
        verbose_name=_("project"),
    )
    text = models.TextField(_("text"))
    reason = models.TextField(_("reason"), blank=True)
    origin = models.CharField(
        _("origin"), max_length=20, choices=Origin.choices, default=Origin.MANUAL
    )
    status = models.CharField(
        _("status"), max_length=10, choices=Status.choices, default=Status.PROPOSED
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="authored_decisions",
        verbose_name=_("author"),
    )
    decided_on = models.DateField(_("decided on"), default=timezone.localdate)
    supersedes = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="superseded_by",
        verbose_name=_("supersedes"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["-decided_on", "-created_at"]
        verbose_name = _("decision")
        verbose_name_plural = _("decisions")

    def __str__(self):
        return self.text
