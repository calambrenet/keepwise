from django.contrib.auth.mixins import UserPassesTestMixin


class AdminRequiredMixin(UserPassesTestMixin):
    """shortcut: Checks only the admin role; replace with permissions in step 6."""

    raise_exception = True

    def test_func(self):
        return self.request.user.is_admin
