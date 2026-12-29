import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import translation

from apps.tokens.models import PersonalAccessToken
from apps.tokens.services import create_token

User = get_user_model()


@pytest.mark.django_db
def test_connect_page_requires_login(client):
    response = client.get(reverse("mcp_connect"))

    assert response.status_code == 302
    assert reverse("login") in response["Location"]


@pytest.mark.django_db
def test_connect_page_renders_http_and_https_snippets_without_tokens(client):
    user = User.objects.create_user(email="dev@example.com")
    token, raw = create_token(user, "IDE", PersonalAccessToken.Scope.READ, 90)
    client.force_login(user)

    http_response = client.get(reverse("mcp_connect"))
    assert http_response.status_code == 200
    http_html = http_response.content.decode()
    assert "http://testserver/mcp" in http_html
    assert "--scope user" in http_html
    assert "{env:KEEPWISE_TOKEN}" in http_html
    assert "Authorization:${AUTH_HEADER}" in http_html
    assert "--allow-http" in http_html
    assert f'href="{reverse("token_create")}"' in http_html
    assert "AGENTS.md" in http_html
    assert raw not in http_html
    assert token.prefix not in http_html

    https_response = client.get(reverse("mcp_connect"), secure=True)
    assert https_response.status_code == 200
    https_html = https_response.content.decode()
    assert "https://testserver/mcp" in https_html
    assert "--allow-http" not in https_html
    assert raw not in https_html
    assert token.prefix not in https_html


@pytest.mark.django_db
def test_connect_page_renders_title_in_spanish(client):
    user = User.objects.create_user(email="es@example.com")
    client.force_login(user)

    with translation.override("es"):
        response = client.get(reverse("mcp_connect"), headers={"Accept-Language": "es"})

    assert response.status_code == 200
    assert "Conectar un agente" in response.content.decode()
