from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, Complaint, ComplaintAttachment, Notice

@admin.register(User)
class CustomUserAdmin(UserAdmin):
    # "role" is read-only: it follows the staff/superuser checkboxes (see User.save).
    fieldsets = UserAdmin.fieldsets + (("SmartServe", {"fields": ("role", "phone")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("SmartServe", {"fields": ("email", "phone", "is_staff")}),)
    readonly_fields = ("role",)
    list_display = ("username", "email", "first_name", "last_name", "role", "is_staff")
    list_filter = ("role", "is_staff", "is_active")

class AttachmentInline(admin.TabularInline):
    model = ComplaintAttachment
    extra = 0

@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ("ticket_id", "title", "user", "category", "priority", "status", "created_at")
    list_filter = ("status", "priority", "category")
    search_fields = ("ticket_id", "title", "user__username", "user__email")
    list_editable = ("status",)
    readonly_fields = ("ticket_id",)
    inlines = [AttachmentInline]

@admin.register(Notice)
class NoticeAdmin(admin.ModelAdmin):
    list_display = ("title", "is_published", "created_by", "created_at")
    list_filter = ("is_published",)
    search_fields = ("title", "message")
