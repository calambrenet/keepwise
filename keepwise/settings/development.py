import os

from .base import *  # noqa: F403

DEBUG = os.environ["DEBUG"].lower() == "true"
