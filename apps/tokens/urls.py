from django.urls import path

from apps.tokens.views import (
    token_admin_list,
    token_create,
    token_list,
    token_revoke,
)

urlpatterns = [
    path("account/tokens/", token_list, name="token_list"),
    path("account/tokens/create/", token_create, name="token_create"),
    path("account/tokens/<int:pk>/revoke/", token_revoke, name="token_revoke"),
    path("tokens/", token_admin_list, name="token_admin_list"),
    path(
        "tokens/<int:pk>/revoke/",
        token_revoke,
        name="token_admin_revoke",
    ),
]
