from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import TemplateView, ListView, DetailView, CreateView, UpdateView, FormView
from . import login_guard
from .models import Complaint, ComplaintAttachment, Notice, User
from .forms import (
    ALLOWED_IMAGE_EXTENSIONS, UserSignupForm, UserLoginForm, ComplaintForm, ComplaintUpdateForm, NoticeForm,
)
from .decorators import AdminRequiredMixin, UserRequiredMixin

class RedirectLoggedInMixin:
    """Logged-in people have no use for the login and signup pages."""
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("admin_dashboard" if request.user.is_portal_admin else "dashboard")
        return super().dispatch(request, *args, **kwargs)

class BaseLoginView(RedirectLoggedInMixin, FormView):
    form_class = UserLoginForm
    error_message = ""

    def is_allowed(self, user):
        raise NotImplementedError

    def get_success_url(self):
        # Follow ?next= only when it stays on this site.
        next_url = self.request.GET.get("next", "")
        if url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={self.request.get_host()}, require_https=self.request.is_secure()
        ):
            return next_url
        return super().get_success_url()

    def form_valid(self, form):
        identifier = form.cleaned_data["username"]
        candidate = (User.objects.filter(username__iexact=identifier).first()
                     or User.objects.filter(email__iexact=identifier).first())
        username = candidate.username if candidate else identifier
        if login_guard.is_locked(self.request, username):
            minutes = settings.LOGIN_LOCKOUT_SECONDS // 60
            messages.error(self.request, f"Too many failed attempts. Try again in {minutes} minutes.")
            return self.form_invalid(form)
        user = authenticate(self.request, username=username, password=form.cleaned_data["password"])
        if user and self.is_allowed(user):
            login_guard.clear_failures(self.request, username)
            login(self.request, user)
            return redirect(self.get_success_url())
        login_guard.record_failure(self.request, username)
        messages.error(self.request, self.error_message)
        return self.form_invalid(form)

class LoginView(BaseLoginView):
    template_name = "smart_serve_app/login.html"
    success_url = reverse_lazy("dashboard")
    error_message = "Invalid user credentials. Admins must use the admin login."

    def is_allowed(self, user):
        return not user.is_portal_admin

class SignupView(RedirectLoggedInMixin, FormView):
    template_name = "smart_serve_app/login.html"
    form_class = UserSignupForm
    success_url = reverse_lazy("dashboard")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["signup_mode"] = True
        return context

    def form_valid(self, form):
        user = form.save()
        login(self.request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(self.request, "Your account has been created.")
        return redirect(self.success_url)

class AdminLoginView(BaseLoginView):
    template_name = "smart_serve_app/admin_login.html"
    success_url = reverse_lazy("admin_dashboard")
    error_message = "Invalid administrator credentials."

    def is_allowed(self, user):
        return user.is_portal_admin

class LogoutView(View):
    # POST only, so another website cannot log people out with a link or image.
    http_method_names = ["post", "options"]

    def post(self, request):
        logout(request)
        return redirect("login")

class DashboardView(LoginRequiredMixin, UserRequiredMixin, TemplateView):
    template_name = "smart_serve_app/dashboard.html"
    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        qs = Complaint.objects.filter(user=self.request.user)
        notices = Notice.objects.filter(is_published=True)
        ctx.update(total_count=qs.count(), open_count=qs.exclude(status__in=["Resolved","Closed"]).count(),
                   resolved_count=qs.filter(status__in=["Resolved","Closed"]).count(), recent_complaints=qs[:5],
                   notices=notices[:3], notice_count=notices.count())
        return ctx

class ComplaintListView(LoginRequiredMixin, UserRequiredMixin, ListView):
    model = Complaint
    template_name = "smart_serve_app/complaints.html"
    context_object_name = "complaints"
    paginate_by = 20
    def get_queryset(self):
        return Complaint.objects.filter(user=self.request.user)

class ComplaintCreateView(LoginRequiredMixin, UserRequiredMixin, CreateView):
    model = Complaint
    form_class = ComplaintForm
    template_name = "smart_serve_app/raise_complaint.html"
    success_url = reverse_lazy("complaints")
    def form_valid(self, form):
        form.instance.user = self.request.user
        # Save the complaint and its photos together, or not at all.
        with transaction.atomic():
            response = super().form_valid(form)
            for image in form.cleaned_data["images"]:
                ComplaintAttachment.objects.create(complaint=self.object, image=image)
        messages.success(self.request, f"Complaint {self.object.ticket_id} submitted.")
        return response

class ComplaintDetailView(LoginRequiredMixin, UserRequiredMixin, DetailView):
    model = Complaint
    template_name = "smart_serve_app/ticket_details.html"
    context_object_name = "complaint"
    def get_queryset(self):
        return Complaint.objects.filter(user=self.request.user)

class AttachmentView(LoginRequiredMixin, View):
    """Serves an uploaded photo only to the complaint owner and administrators."""
    def get(self, request, path):
        attachments = ComplaintAttachment.objects.all()
        if not request.user.is_portal_admin:
            attachments = attachments.filter(complaint__user=request.user)
        attachment = get_object_or_404(attachments, image=path)
        try:
            image = attachment.image.open("rb")
        except FileNotFoundError:
            raise Http404("File not found")
        # Anything that is not a known image type is downloaded, never opened in the browser.
        is_image = Path(path).suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
        response = FileResponse(image, as_attachment=not is_image)
        response["Cache-Control"] = "private, no-store"
        return response

class NoticeListView(LoginRequiredMixin, ListView):
    template_name = "smart_serve_app/notice_board.html"
    context_object_name = "notices"
    paginate_by = 10
    def get_queryset(self):
        if self.request.user.is_portal_admin:
            return Notice.objects.all()
        return Notice.objects.filter(is_published=True)

class AdminDashboardView(LoginRequiredMixin, AdminRequiredMixin, TemplateView):
    template_name = "smart_serve_app/admin_dashboard.html"
    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(total_complaints=Complaint.objects.count(),
                   pending_complaints=Complaint.objects.exclude(status__in=["Resolved","Closed"]).count(),
                   total_users=User.objects.filter(role="USER").count(),
                   recent_complaints=Complaint.objects.select_related("user")[:8])
        return ctx

class AdminComplaintListView(LoginRequiredMixin, AdminRequiredMixin, ListView):
    template_name = "smart_serve_app/admin_complaints.html"
    context_object_name = "complaints"
    paginate_by = 20
    def get_queryset(self):
        qs = Complaint.objects.select_related("user")
        status = self.request.GET.get("status")
        if status:
            qs = qs.filter(status=status)
        return qs
    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(status_choices=Complaint.STATUS_CHOICES, selected_status=self.request.GET.get("status", ""))
        return ctx

class AdminComplaintUpdateView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = Complaint
    form_class = ComplaintUpdateForm
    template_name = "smart_serve_app/admin_update_complaint.html"
    success_url = reverse_lazy("admin_complaints")
    def form_valid(self, form):
        messages.success(self.request, "Complaint updated successfully.")
        return super().form_valid(form)

class AdminNoticeListView(LoginRequiredMixin, AdminRequiredMixin, ListView):
    template_name = "smart_serve_app/admin_notices.html"
    context_object_name = "notices"
    paginate_by = 20
    queryset = Notice.objects.all()

class AdminNoticeCreateView(LoginRequiredMixin, AdminRequiredMixin, CreateView):
    model = Notice
    form_class = NoticeForm
    template_name = "smart_serve_app/admin_notice_form.html"
    success_url = reverse_lazy("admin_notices")
    def form_valid(self, form):
        form.instance.created_by = self.request.user
        messages.success(self.request, "Notice published." if form.instance.is_published else "Notice saved as a draft.")
        return super().form_valid(form)

class AdminNoticeUpdateView(LoginRequiredMixin, AdminRequiredMixin, UpdateView):
    model = Notice
    form_class = NoticeForm
    template_name = "smart_serve_app/admin_notice_form.html"
    success_url = reverse_lazy("admin_notices")
    def form_valid(self, form):
        messages.success(self.request, "Notice updated." if form.instance.is_published else "Notice saved as a draft.")
        return super().form_valid(form)

class AdminNoticeDeleteView(LoginRequiredMixin, AdminRequiredMixin, View):
    def post(self, request, pk):
        get_object_or_404(Notice, pk=pk).delete()
        messages.success(request, "Notice deleted.")
        return redirect("admin_notices")
