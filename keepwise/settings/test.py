from .base import *  # noqa: F403

DEBUG = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SEARCH_ENGINE = "apps.search.fake.FakeSearchEngine"
# The MCP app snapshots ALLOWED_HOSTS at import; tests call the app with
# Django's usual "testserver" Host header.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "testserver"]  # noqa: F405
