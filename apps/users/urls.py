from django.urls import path

from apps.users.views import (
    UserActiveUpdateView,
    UserCreateView,
    UserListView,
    UserResendInvitationView,
    UserUpdateView,
)

urlpatterns = [
    path("", UserListView.as_view(), name="user_list"),
    path("create/", UserCreateView.as_view(), name="user_create"),
    path("<int:pk>/edit/", UserUpdateView.as_view(), name="user_edit"),
    path("<int:pk>/active/", UserActiveUpdateView.as_view(), name="user_toggle_active"),
    path(
        "<int:pk>/resend/",
        UserResendInvitationView.as_view(),
        name="user_resend_invitation",
    ),
]
