import re
from pathlib import Path

from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import User, Complaint, Notice

MAX_IMAGES = 5
MAX_IMAGE_SIZE_MB = 10
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True

class MultipleImageField(forms.ImageField):
    widget = MultipleFileInput

    def clean(self, data, initial=None):
        if not data:
            return []
        files = data if isinstance(data, (list, tuple)) else [data]
        if len(files) > MAX_IMAGES:
            raise forms.ValidationError("You can upload a maximum of five images.")
        return [self._clean_image(item, initial) for item in files]

    def _clean_image(self, item, initial):
        if item.size > MAX_IMAGE_SIZE_MB * 1024 * 1024:
            raise forms.ValidationError(f"{item.name} is larger than {MAX_IMAGE_SIZE_MB} MB.")
        if Path(item.name).suffix.lower() not in ALLOWED_IMAGE_EXTENSIONS:
            raise forms.ValidationError(f"{item.name}: only JPG, PNG, WEBP and GIF images are allowed.")
        image = super().clean(item, initial)  # Pillow checks the real file content
        if image.image.format not in ALLOWED_IMAGE_FORMATS:
            raise forms.ValidationError(f"{item.name}: only JPG, PNG, WEBP and GIF images are allowed.")
        return image

class UserSignupForm(UserCreationForm):
    email = forms.EmailField()
    first_name = forms.CharField(max_length=150, label="Full name")
    phone = forms.CharField(max_length=20)

    class Meta:
        model = User
        fields = ("first_name", "username", "email", "phone", "password1", "password2")

    def clean_username(self):
        username = super().clean_username()
        # Login accepts a username or an email, so a username must not look like an email.
        if username and "@" in username:
            raise forms.ValidationError("Username cannot contain @. Enter your email in the email field.")
        return username

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data["email"])
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_phone(self):
        phone = self.cleaned_data["phone"]
        digits = re.sub(r"[^0-9]", "", phone)
        if not re.fullmatch(r"\+?[0-9][0-9 -]*", phone) or not 7 <= len(digits) <= 15:
            raise forms.ValidationError("Enter a valid phone number, for example +91 98765 43210.")
        return phone

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = "USER"
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
        return user

class UserLoginForm(forms.Form):
    username = forms.CharField(label="Email address or username")
    password = forms.CharField(widget=forms.PasswordInput)

class ComplaintForm(forms.ModelForm):
    images = MultipleImageField(required=False, widget=MultipleFileInput(
        attrs={"multiple": True, "accept": "image/jpeg,image/png,image/webp,image/gif"}))

    class Meta:
        model = Complaint
        fields = ("title", "category", "location", "priority", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}

class ComplaintUpdateForm(forms.ModelForm):
    class Meta:
        model = Complaint
        fields = ("status", "admin_remarks")

class NoticeForm(forms.ModelForm):
    class Meta:
        model = Notice
        fields = ("title", "message", "is_published")
