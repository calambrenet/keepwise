import os

from .base import *  # noqa: F403

DEBUG = os.environ["DEBUG"].lower() == "true"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
