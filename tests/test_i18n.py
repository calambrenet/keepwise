import pytest
from django.urls import reverse


@pytest.mark.parametrize(
    ("accept_language", "expected"),
    [
        (None, "Administración de KeepWise"),
        ("en", "KeepWise administration"),
        ("fr", "Administración de KeepWise"),
    ],
)
def test_admin_login_uses_selected_language(client, accept_language, expected):
    headers = {"HTTP_ACCEPT_LANGUAGE": accept_language} if accept_language else {}

    response = client.get(reverse("admin:login"), **headers)

    assert response.status_code == 200
    assert expected in response.content.decode()


def test_set_language_switches_to_english(client):
    response = client.post(reverse("set_language"), {"language": "en"})

    assert response.status_code == 302
    response = client.get(reverse("admin:login"))
    assert response.status_code == 200
    assert "KeepWise administration" in response.content.decode()
