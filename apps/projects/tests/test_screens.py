from django.urls import reverse

from apps.projects.models import Client, Membership, Project


def test_member_cannot_manage_clients_or_projects(
    client, member, client_record, project
):
    Membership.objects.create(user=member, project=project)
    client.force_login(member)
    urls = [
        reverse("client_list"),
        reverse("client_create"),
        reverse("client_edit", args=[client_record.slug]),
        reverse("project_create"),
        reverse("project_edit", args=[project.client.slug, project.slug]),
    ]

    for url in urls:
        assert client.get(url).status_code == 403


def test_admin_creates_client(client, admin):
    client.force_login(admin)

    response = client.post(
        reverse("client_create"),
        {
            "name": "Cliente X",
            "slug": "cliente-x",
            "description": "Cliente de prueba",
            "is_active": "on",
        },
        follow=True,
        HTTP_ACCEPT_LANGUAGE="en",
    )

    assert response.status_code == 200
    assert "Client created." in response.content.decode()
    created = Client.objects.get(slug="cliente-x")
    assert created.name == "Cliente X"
    assert created.is_active


def test_duplicate_client_slug_shows_form_error(client, admin, client_record):
    client.force_login(admin)

    response = client.post(
        reverse("client_create"),
        {"name": "Otro cliente", "slug": client_record.slug, "is_active": "on"},
    )

    assert response.status_code == 200
    assert response.context["form"].errors["slug"]
    assert "Client created." not in response.content.decode()


def test_admin_creates_project_at_full_slug_url(client, admin, client_record):
    client.force_login(admin)

    response = client.post(
        reverse("project_create"),
        {
            "client": client_record.pk,
            "name": "App gestión",
            "slug": "app-gestion",
            "description": "Aplicación interna",
            "stack": "Django",
            "is_active": "on",
        },
        follow=True,
        HTTP_ACCEPT_LANGUAGE="en",
    )

    Project.objects.get(slug="app-gestion")
    expected_url = reverse("project_detail", args=["cliente-x", "app-gestion"])
    assert response.status_code == 200
    assert response.redirect_chain[-1][0] == expected_url
    assert "Project created." in response.content.decode()


def test_duplicate_project_slug_shows_form_error(client, admin, project):
    client.force_login(admin)

    response = client.post(
        reverse("project_create"),
        {
            "client": project.client_id,
            "name": "Duplicado",
            "slug": project.slug,
            "is_active": "on",
        },
    )

    assert response.status_code == 200
    assert response.context["form"].errors
    assert Project.objects.count() == 1
    assert "Project created." not in response.content.decode()


def test_client_slug_is_not_editable(client, admin, client_record):
    client.force_login(admin)

    form = client.get(reverse("client_edit", args=[client_record.slug])).context["form"]
    assert form.fields["slug"].disabled
    response = client.post(
        reverse("client_edit", args=[client_record.slug]),
        {
            "name": "Cliente renombrado",
            "slug": "nuevo-slug",
            "description": "",
            "is_active": "on",
        },
        follow=True,
        HTTP_ACCEPT_LANGUAGE="en",
    )

    assert response.status_code == 200
    assert "Client updated." in response.content.decode()
    client_record.refresh_from_db()
    assert client_record.name == "Cliente renombrado"
    assert client_record.slug == "cliente-x"


def test_project_slug_is_not_editable(client, admin, project):
    client.force_login(admin)

    url = reverse("project_edit", args=[project.client.slug, project.slug])
    form = client.get(url).context["form"]
    assert form.fields["slug"].disabled
    response = client.post(
        url,
        {
            "client": project.client_id,
            "name": "Proyecto renombrado",
            "slug": "nuevo-slug",
            "description": "",
            "stack": "",
            "is_active": "on",
        },
        follow=True,
        HTTP_ACCEPT_LANGUAGE="en",
    )

    assert response.status_code == 200
    assert "Project updated." in response.content.decode()
    project.refresh_from_db()
    assert project.name == "Proyecto renombrado"
    assert project.slug == "app-gestion"


def test_member_sees_only_own_projects(client, member, project, client_record):
    other_project = Project.objects.create(
        client=client_record,
        name="Proyecto ajeno",
        slug="proyecto-ajeno",
    )
    Membership.objects.create(user=member, project=project)
    client.force_login(member)

    response = client.get(reverse("project_list"))

    assert project.name in response.content.decode()
    assert other_project.name not in response.content.decode()


def test_member_gets_404_for_other_project(client, member, project):
    client.force_login(member)

    response = client.get(
        reverse("project_detail", args=[project.client.slug, project.slug])
    )

    assert response.status_code == 404


def test_deactivated_client_hides_projects_from_member(client, admin, member, project):
    Membership.objects.create(user=member, project=project)
    project.client.is_active = False
    project.client.save()
    detail_url = reverse("project_detail", args=[project.client.slug, project.slug])

    client.force_login(member)
    assert project.name not in client.get(reverse("project_list")).content.decode()
    assert client.get(detail_url).status_code == 404

    client.force_login(admin)
    assert project.name in client.get(reverse("project_list")).content.decode()


def test_inactive_project_is_only_listed_for_admin(client, admin, member, project):
    Membership.objects.create(user=member, project=project)
    project.is_active = False
    project.save()

    client.force_login(member)
    assert project.name not in client.get(reverse("project_list")).content.decode()

    client.force_login(admin)
    assert project.name in client.get(reverse("project_list")).content.decode()


def test_project_navigation_by_role(client, admin, member):
    client.force_login(member)
    member_content = client.get(reverse("home")).content.decode()
    assert reverse("project_list") in member_content
    assert reverse("client_list") not in member_content

    client.force_login(admin)
    admin_content = client.get(reverse("home")).content.decode()
    assert reverse("project_list") in admin_content
    assert reverse("client_list") in admin_content


def test_empty_client_list_shows_empty_state(client, admin):
    client.force_login(admin)

    content = client.get(
        reverse("client_list"), HTTP_ACCEPT_LANGUAGE="en"
    ).content.decode()

    assert "No clients yet." in content
    assert reverse("client_create") in content


def test_client_select_empty_option_is_translated(client, admin, client_record):
    client.force_login(admin)

    content = client.get(
        reverse("project_create"), HTTP_ACCEPT_LANGUAGE="es"
    ).content.decode()

    assert '<option value="" selected>Selecciona un cliente</option>' in content


def test_project_form_previews_identifier(client, admin, project):
    client.force_login(admin)

    create = client.get(reverse("project_create")).content.decode()
    edit = client.get(
        reverse("project_edit", args=[project.client.slug, project.slug])
    ).content.decode()

    assert f'"{project.client.pk}": "{project.client.slug}"' in create
    assert 'id="project-identifier"' in create
    assert project.full_slug in edit
