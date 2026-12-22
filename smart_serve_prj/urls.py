from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("django-admin/", admin.site.urls),  # Optional developer-only Django admin
    path("", include("smart_serve_app.urls")),
]
# Uploaded photos are served by AttachmentView (smart_serve_app), which checks permissions.
