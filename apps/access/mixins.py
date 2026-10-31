from django.contrib.auth.mixins import UserPassesTestMixin

from apps.access.policy import can


class PermissionRequiredMixin(UserPassesTestMixin):
    permission_action = None
    raise_exception = True

    def get_permission_object(self):
        return None

    def test_func(self):
        return can(
            self.request.user,
            self.permission_action,
            self.get_permission_object(),
        )
