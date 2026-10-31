from runpy import run_path

import pytest
from django.conf import settings

from keepwise.settings import production


def test_production_security_settings():
    assert production.DEBUG is False
    assert production.SECURE_SSL_REDIRECT is True
    assert production.SESSION_COOKIE_SECURE is True
    assert production.CSRF_COOKIE_SECURE is True
    assert production.SECURE_HSTS_SECONDS == 31536000
    assert production.SECURE_HSTS_INCLUDE_SUBDOMAINS is True
    assert production.SECURE_CONTENT_TYPE_NOSNIFF is True
    assert production.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")
    assert "security.W021" in production.SILENCED_SYSTEM_CHECKS


def test_missing_secret_key_fails(monkeypatch):
    monkeypatch.delenv("SECRET_KEY")

    with pytest.raises(KeyError, match="SECRET_KEY"):
        run_path("keepwise/settings/base.py")


def test_language_and_time_zone_settings():
    assert settings.LANGUAGE_CODE == "es"
    assert [code for code, _name in settings.LANGUAGES] == ["es", "en"]
    assert settings.TIME_ZONE == "Europe/Madrid"
    assert settings.USE_TZ is True
