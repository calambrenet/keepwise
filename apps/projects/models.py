from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.utils.translation import gettext_lazy as _


class Client(models.Model):
    name = models.CharField(_("name"), max_length=150, unique=True)
    slug = models.SlugField(_("slug"), max_length=150, unique=True)
    description = models.TextField(_("description"), blank=True)
    search_collections = ArrayField(
        models.CharField(max_length=150),
        default=list,
        blank=True,
        verbose_name=_("search collections"),
    )
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("client")
        verbose_name_plural = _("clients")

    def __str__(self):
        return self.name


class ProjectQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True, client__is_active=True)

    def get_by_full_slug(self, full_slug):
        client_slug, project_slug = full_slug.split("/", 1)
        return self.select_related("client").get(
            client__slug=client_slug,
            slug=project_slug,
        )


class Project(models.Model):
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name="projects",
        verbose_name=_("client"),
    )
    name = models.CharField(_("name"), max_length=150)
    slug = models.SlugField(_("slug"), max_length=150)
    description = models.TextField(_("description"), blank=True)
    stack = models.TextField(_("stack"), blank=True)
    search_collections = ArrayField(
        models.CharField(max_length=150),
        default=list,
        blank=True,
        verbose_name=_("search collections"),
    )
    ingestion_target = models.CharField(
        _("ingestion target"), max_length=255, blank=True
    )
    is_active = models.BooleanField(_("active"), default=True)

    objects = ProjectQuerySet.as_manager()

    class Meta:
        verbose_name = _("project")
        verbose_name_plural = _("projects")
        constraints = [
            models.UniqueConstraint(
                fields=["client", "slug"],
                name="projects_project_client_slug_unique",
            ),
        ]

    def __str__(self):
        return self.full_slug

    @property
    def full_slug(self):
        return f"{self.client.slug}/{self.slug}"


class Membership(models.Model):
    class Role(models.TextChoices):
        LEAD = "lead", _("Lead")
        MEMBER = "member", _("Member")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="project_memberships",
        verbose_name=_("user"),
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="memberships",
        verbose_name=_("project"),
    )
    role = models.CharField(
        _("role"), max_length=10, choices=Role.choices, default=Role.MEMBER
    )

    class Meta:
        verbose_name = _("membership")
        verbose_name_plural = _("memberships")
        constraints = [
            models.UniqueConstraint(
                fields=["user", "project"],
                name="projects_membership_user_project_unique",
            ),
        ]

    def __str__(self):
        return f"{self.user} / {self.project}"


def normalize_remote(url):
    remote = url.strip().lower()
    if "://" in remote:
        remote = remote.split("://", 1)[1]
    remote = remote.rsplit("@", 1)[-1]

    host, colon, remainder = remote.partition(":")
    if colon:
        port, slash, path = remainder.partition("/")
        if port.isdigit():
            remote = f"{host}/{path}" if slash else host
        else:
            remote = f"{host}/{remainder}"

    return remote.rstrip("/").removesuffix(".git")


class RepositoryManager(models.Manager):
    def find_project(self, url):
        repository = (
            self.select_related("project")
            .filter(remote_key=normalize_remote(url))
            .first()
        )
        return repository.project if repository else None


class Repository(models.Model):
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="repositories",
        verbose_name=_("project"),
    )
    url = models.CharField(_("URL"), max_length=500)
    remote_key = models.CharField(max_length=500, unique=True, editable=False)
    default_branch = models.CharField(
        _("default branch"), max_length=255, default="main"
    )

    objects = RepositoryManager()

    class Meta:
        verbose_name = _("repository")
        verbose_name_plural = _("repositories")

    def __str__(self):
        return self.url

    def save(self, *args, **kwargs):
        self.remote_key = normalize_remote(self.url)
        super().save(*args, **kwargs)
