import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models, transaction
from django.db.models.functions import Lower

class User(AbstractUser):
    ROLE_CHOICES = (("USER", "User"), ("ADMIN", "Admin"))
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="USER")
    phone = models.CharField(max_length=20, blank=True)

    class Meta(AbstractUser.Meta):
        constraints = [
            # Case-insensitive. Blank emails are allowed (createsuperuser can skip it).
            models.UniqueConstraint(
                Lower("email"),
                condition=~models.Q(email=""),
                name="unique_user_email_ci",
                violation_error_message="An account with this email already exists.",
            ),
        ]

    def save(self, *args, **kwargs):
        # The role always follows staff/superuser access, in both directions,
        # so removing staff access turns the account back into a normal user.
        self.role = "ADMIN" if (self.is_superuser or self.is_staff) else "USER"
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and {"is_staff", "is_superuser"} & set(update_fields):
            kwargs["update_fields"] = {*update_fields, "role"}
        super().save(*args, **kwargs)

    @property
    def is_portal_admin(self):
        return self.role == "ADMIN" and (self.is_staff or self.is_superuser)

class Complaint(models.Model):
    CATEGORY_CHOICES = [
        ("Electrical", "Electrical"), ("Plumbing", "Plumbing"),
        ("Air Conditioning", "Air Conditioning"), ("Cleaning", "Cleaning"),
        ("Other", "Other"),
    ]
    PRIORITY_CHOICES = [("Low", "Low"), ("Normal", "Normal"), ("High", "High"), ("Urgent", "Urgent")]
    STATUS_CHOICES = [
        ("Submitted", "Submitted"), ("In Progress", "In Progress"),
        ("On Hold", "On Hold"), ("Resolved", "Resolved"), ("Closed", "Closed"),
    ]
    ticket_id = models.CharField(max_length=12, unique=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="complaints")
    title = models.CharField(max_length=160)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, default="Other")
    location = models.CharField(max_length=160)
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default="Normal")
    description = models.TextField(max_length=2000)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Submitted")
    admin_remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def save(self, *args, **kwargs):
        if self.ticket_id:
            return super().save(*args, **kwargs)
        # Build the ticket number from the database ID, which is unique even when
        # two complaints are submitted at the same moment.
        with transaction.atomic():
            self.ticket_id = f"T{uuid.uuid4().hex[:11]}"  # temporary unique value
            super().save(*args, **kwargs)
            self.ticket_id = f"SS-{self.pk:05d}"
            Complaint.objects.filter(pk=self.pk).update(ticket_id=self.ticket_id)

    @property
    def status_class(self):
        """CSS class for the status badge (style.css: .status.open / .status.closed)."""
        return {
            "Submitted": "open", "In Progress": "open",
            "Resolved": "closed", "Closed": "closed",
        }.get(self.status, "")

    def __str__(self):
        return f"{self.ticket_id} - {self.title}"

class ComplaintAttachment(models.Model):
    complaint = models.ForeignKey(Complaint, on_delete=models.CASCADE, related_name="attachments")
    image = models.ImageField(upload_to="complaints/")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.complaint.ticket_id

class StoredFile(models.Model):
    """Photo content on the live site. Used by storage.DatabaseStorage."""
    name = models.CharField(max_length=255, unique=True)
    content = models.BinaryField()
    size = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class Notice(models.Model):
    title = models.CharField(max_length=180)
    message = models.TextField()
    is_published = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.title