from django.urls import path
from . import views

urlpatterns = [
    path("", views.LoginView.as_view(), name="login"),
    path("signup/", views.SignupView.as_view(), name="signup"),
    path("admin-login/", views.AdminLoginView.as_view(), name="admin_login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
    path("complaints/", views.ComplaintListView.as_view(), name="complaints"),
    path("complaints/raise/", views.ComplaintCreateView.as_view(), name="raise_complaint"),
    path("complaints/<int:pk>/", views.ComplaintDetailView.as_view(), name="ticket_details"),
    path("media/<path:path>", views.AttachmentView.as_view(), name="attachment"),
    path("notices/", views.NoticeListView.as_view(), name="notice_board"),
    path("portal-admin/", views.AdminDashboardView.as_view(), name="admin_dashboard"),
    path("portal-admin/complaints/", views.AdminComplaintListView.as_view(), name="admin_complaints"),
    path("portal-admin/complaints/<int:pk>/update/", views.AdminComplaintUpdateView.as_view(), name="admin_update_complaint"),
    path("portal-admin/notices/", views.AdminNoticeListView.as_view(), name="admin_notices"),
    path("portal-admin/notices/create/", views.AdminNoticeCreateView.as_view(), name="admin_notice_create"),
    path("portal-admin/notices/<int:pk>/edit/", views.AdminNoticeUpdateView.as_view(), name="admin_notice_edit"),
    path("portal-admin/notices/<int:pk>/delete/", views.AdminNoticeDeleteView.as_view(), name="admin_notice_delete"),
]
