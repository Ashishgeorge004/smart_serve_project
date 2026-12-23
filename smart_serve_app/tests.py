import io
import shutil
import tempfile
from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Complaint, ComplaintAttachment, Notice, StoredFile, User

PASSWORD = "Zx9!kkfoo22"
MEDIA = tempfile.mkdtemp()

def photo(name="a.png", image_format="PNG"):
    data = io.BytesIO()
    Image.new("RGB", (5, 5)).save(data, image_format)
    return SimpleUploadedFile(name, data.getvalue())

@override_settings(MEDIA_ROOT=MEDIA)
class SmartServeTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.bob = User.objects.create_user("bob", "bob@x.com", PASSWORD, first_name="Bob")
        self.root = User.objects.create_superuser("root", "root@x.com", PASSWORD)
        self.data = {"title": "Fan broken", "category": "Electrical", "location": "Block Z 404",
                     "priority": "High", "description": "Not working"}

    def raise_complaint(self, *images):
        return self.client.post(reverse("raise_complaint"), {**self.data, "images": images})

    def signup(self, **changes):
        return self.client.post(reverse("signup"), {
            "first_name": "Eve", "username": "eve", "email": "eve@x.com", "phone": "+91 98765 43210",
            "password1": PASSWORD, "password2": PASSWORD, **changes})

    def sign_in(self, url_name, username, password=PASSWORD, query=""):
        return self.client.post(reverse(url_name) + query, {"username": username, "password": password})

    # Pages
    def test_user_pages_open(self):
        self.client.force_login(self.bob)
        self.raise_complaint(photo())
        Notice.objects.create(title="Power cut", message="Sunday")
        for url in ("/dashboard/", "/complaints/", "/complaints/raise/", "/notices/",
                    f"/complaints/{Complaint.objects.get().pk}/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertContains(self.client.get("/dashboard/"), "Power cut")
        self.assertEqual(self.client.get("/portal-admin/").status_code, 403)

    def test_admin_pages_open(self):
        self.client.force_login(self.root)
        notice = Notice.objects.create(title="n", message="m")
        for url in ("/portal-admin/", "/portal-admin/complaints/", "/portal-admin/notices/",
                    "/portal-admin/notices/create/", f"/portal-admin/notices/{notice.pk}/edit/", "/notices/",
                    "/django-admin/smart_serve_app/user/add/",
                    f"/django-admin/smart_serve_app/user/{self.bob.pk}/change/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    # Uploads
    def test_only_real_images_are_accepted(self):
        self.client.force_login(self.bob)
        script = b"<script>alert(1)</script>"
        for bad in (SimpleUploadedFile("evil.html", script), SimpleUploadedFile("evil.png", script),
                    photo("real.html"), photo("scan.tiff", "TIFF"), photo("hidden.png", "TIFF")):
            self.assertEqual(self.raise_complaint(bad).status_code, 200, bad.name)
        self.assertFalse(Complaint.objects.exists())

    def test_image_count_and_size_limits(self):
        self.client.force_login(self.bob)
        self.assertContains(self.raise_complaint(*[photo(f"{i}.png") for i in range(6)]), "maximum of five")
        with mock.patch("smart_serve_app.forms.MAX_IMAGE_SIZE_MB", 0):
            self.assertContains(self.raise_complaint(photo()), "larger than")
        self.assertRedirects(self.raise_complaint(photo(), photo("b.jpg", "JPEG")), "/complaints/")
        self.assertEqual(ComplaintAttachment.objects.count(), 2)
        self.assertRedirects(self.raise_complaint(), "/complaints/")

    def test_complaint_is_not_saved_when_a_photo_fails(self):
        self.client.force_login(self.bob)
        with mock.patch.object(ComplaintAttachment.objects, "create", side_effect=OSError):
            with self.assertRaises(OSError):
                self.raise_complaint(photo())
        self.assertFalse(Complaint.objects.exists())

    def test_photo_is_private(self):
        self.client.force_login(self.bob)
        self.raise_complaint(photo())
        url = ComplaintAttachment.objects.get().image.url
        response = self.client.get(url)
        self.assertEqual((response.status_code, response["Content-Type"]), (200, "image/png"))
        b"".join(response.streaming_content)  # read the file, which also closes it
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(User.objects.create_user("eve", "eve@x.com", PASSWORD))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.root)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        b"".join(response.streaming_content)  # read the file, which also closes it

    def test_old_unsafe_upload_is_downloaded_not_opened(self):
        complaint = Complaint.objects.create(user=self.bob, **self.data)
        item = ComplaintAttachment.objects.create(
            complaint=complaint, image=SimpleUploadedFile("evil.html", b"<script></script>"))
        self.client.force_login(self.bob)
        response = self.client.get(item.image.url)
        self.assertTrue(response["Content-Disposition"].startswith("attachment"))
        b"".join(response.streaming_content)  # read the file, which also closes it

    @override_settings(STORAGES={
        "default": {"BACKEND": "smart_serve_app.storage.DatabaseStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    })
    def test_photos_can_be_kept_in_the_database(self):
        self.client.force_login(self.bob)
        self.raise_complaint(photo("same.png"), photo("same.png"))
        self.assertEqual(StoredFile.objects.count(), 2)
        for item in ComplaintAttachment.objects.all():
            response = self.client.get(item.image.url)
            self.assertEqual((response.status_code, response["Content-Type"]), (200, "image/png"))
            self.assertEqual(b"".join(response.streaming_content), photo().read())
        StoredFile.objects.all().delete()
        self.assertEqual(self.client.get(item.image.url).status_code, 404)

    # Complaints
    def test_admin_sees_full_complaint(self):
        self.client.force_login(self.bob)
        self.raise_complaint(photo())
        complaint = Complaint.objects.get()
        self.client.force_login(self.root)
        response = self.client.get(reverse("admin_update_complaint", args=[complaint.pk]))
        for text in ("Block Z 404", "Electrical", "High", complaint.attachments.get().image.url):
            self.assertContains(response, text)

    def test_ticket_ids_are_not_reused(self):
        first = Complaint.objects.create(user=self.bob, **self.data)
        self.assertEqual(first.ticket_id, f"SS-{first.pk:05d}")
        old_ticket = first.ticket_id
        first.delete()
        second = Complaint.objects.create(user=self.bob, **self.data)
        self.assertNotEqual(second.ticket_id, old_ticket)
        second.title = "Changed"
        second.save()
        second.refresh_from_db()
        self.assertEqual(second.ticket_id, f"SS-{second.pk:05d}")

    def test_admin_status_filter_and_pagination(self):
        for _ in range(25):
            Complaint.objects.create(user=self.bob, **self.data)
        Complaint.objects.create(user=self.bob, status="Closed", **self.data)
        self.client.force_login(self.root)
        response = self.client.get("/portal-admin/complaints/?status=Submitted")
        self.assertEqual(len(response.context["complaints"]), 20)
        self.assertContains(response, "status=Submitted&amp;page=2")
        response = self.client.get("/portal-admin/complaints/?status=Submitted&page=2")
        self.assertEqual(len(response.context["complaints"]), 5)

    def test_closed_counts_as_resolved(self):
        for status in ("Resolved", "Closed", "On Hold"):
            Complaint.objects.create(user=self.bob, status=status, **self.data)
        self.client.force_login(self.bob)
        context = self.client.get("/dashboard/").context
        self.assertEqual((context["resolved_count"], context["open_count"]), (2, 1))

    # Accounts
    def test_signup(self):
        self.assertRedirects(self.signup(), "/dashboard/")
        self.assertEqual(User.objects.get(username="eve").role, "USER")

    def test_signup_rejects_bad_data(self):
        for changes in ({"email": "BOB@x.com"}, {"phone": "abc!!"}, {"phone": "123"},
                        {"username": "bob@x.com"}, {"username": "BOB"}):
            self.assertEqual(self.signup(**changes).status_code, 200, changes)
        self.assertEqual(User.objects.count(), 2)

    def test_email_is_unique_in_database_but_may_be_blank(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("bob2", "BOB@x.com", PASSWORD)
        User.objects.create_user("no1", "", PASSWORD)
        User.objects.create_user("no2", "", PASSWORD)

    def test_django_admin_reports_duplicate_email(self):
        self.client.force_login(self.root)
        url = "/django-admin/smart_serve_app/user/add/"
        data = {"username": "new", "usable_password": "true", "password1": PASSWORD, "password2": PASSWORD,
                "email": "Bob@x.com", "phone": ""}
        self.assertContains(self.client.post(url, data), "An account with this email already exists.")
        self.assertEqual(self.client.post(url, {**data, "email": "new@x.com", "is_staff": "on"}).status_code, 302)
        self.assertEqual(User.objects.get(username="new").role, "ADMIN")

    def test_login_by_username_or_email(self):
        for name in ("bob", "BOB@x.com"):
            self.assertRedirects(self.sign_in("login", name), "/dashboard/")
            self.client.logout()
        self.assertEqual(self.sign_in("login", "root").status_code, 200)
        self.assertEqual(self.sign_in("admin_login", "bob").status_code, 200)

    def test_login_next(self):
        self.assertRedirects(self.sign_in("login", "bob", query="?next=/notices/"), "/notices/")
        self.client.logout()
        self.assertRedirects(self.sign_in("login", "bob", query="?next=https://evil.com/"), "/dashboard/")

    def test_admin_pages_use_admin_login(self):
        response = self.client.get("/portal-admin/complaints/")
        self.assertRedirects(response, "/admin-login/?next=/portal-admin/complaints/")
        self.assertRedirects(self.sign_in("admin_login", "root", query="?next=/portal-admin/complaints/"),
                             "/portal-admin/complaints/")

    def test_login_lock(self):
        for _ in range(5):
            self.sign_in("login", "bob", "wrong")
        self.assertContains(self.sign_in("login", "bob@x.com"), "Too many failed attempts")
        self.assertRedirects(self.sign_in("admin_login", "root"), "/portal-admin/")

    def test_demoted_admin_becomes_user(self):
        self.root.is_staff = self.root.is_superuser = False
        self.root.save(update_fields=["is_staff", "is_superuser"])
        self.root.refresh_from_db()
        self.assertEqual(self.root.role, "USER")
        self.assertRedirects(self.sign_in("login", "root"), "/dashboard/")

    def test_logout_needs_post(self):
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get("/logout/").status_code, 405)
        self.assertEqual(self.client.get("/dashboard/").status_code, 200)
        self.assertRedirects(self.client.post("/logout/"), "/")

    def test_logged_in_people_skip_login_pages(self):
        for user, target in ((self.bob, "/dashboard/"), (self.root, "/portal-admin/")):
            self.client.force_login(user)
            for url in ("/", "/signup/", "/admin-login/"):
                self.assertRedirects(self.client.get(url), target)

    # Notices
    def test_notice_create_and_edit(self):
        self.client.force_login(self.root)
        response = self.client.post("/portal-admin/notices/create/", {"title": "t", "message": "m"}, follow=True)
        self.assertContains(response, "Notice saved as a draft.")
        notice = Notice.objects.get()
        response = self.client.post(f"/portal-admin/notices/{notice.pk}/edit/",
                                    {"title": "new", "message": "m", "is_published": "on"}, follow=True)
        self.assertContains(response, "Notice updated.")
        notice.refresh_from_db()
        self.assertEqual((notice.title, notice.is_published, notice.created_by), ("new", True, self.root))