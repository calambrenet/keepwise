import pytest
from django.urls import reverse


@pytest.mark.parametrize(
    ("accept_language", "expected"),
    [
        (None, "Iniciar sesión"),
        ("en", "Sign in"),
        ("fr", "Iniciar sesión"),
    ],
)
def test_panel_login_uses_selected_language(client, accept_language, expected):
    headers = {"HTTP_ACCEPT_LANGUAGE": accept_language} if accept_language else {}

    response = client.get(reverse("login"), **headers)

    assert response.status_code == 200
    assert expected in response.content.decode()


def test_set_language_switches_to_english(client):
    response = client.post(
        reverse("set_language"),
        {"language": "en", "next": reverse("login")},
    )

    assert response.status_code == 302
    response = client.get(reverse("login"))
    assert response.status_code == 200
    assert "Sign in" in response.content.decode()
