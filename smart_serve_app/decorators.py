from django.contrib.auth.mixins import UserPassesTestMixin

class AdminRequiredMixin(UserPassesTestMixin):
    # Logged-out visitors of admin pages go to the admin login, not the user login.
    login_url = "admin_login"

    def test_func(self):
        user = self.request.user
        return user.is_authenticated and user.is_portal_admin

class UserRequiredMixin(UserPassesTestMixin):
    def test_func(self):
        user = self.request.user
        return user.is_authenticated and not user.is_portal_admin
