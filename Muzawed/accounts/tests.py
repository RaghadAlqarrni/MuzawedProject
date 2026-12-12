import shutil
import tempfile

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import ProfileBeneficiary, SupplierProfile
from notification.models import Notification
from support.models import Report

PASSWORD = "pass-12345-ok"
PDF = b"%PDF-1.4\n%%EOF"


def signup_data(**overrides):
    data = {"username": "truck1", "email": "t1@ex.com", "first_name": "Sara", "last_name": "Ali",
            "contact_info": "0501234567", "city": "riyadh", "password": "Strong-pass-2026"}
    data.update(overrides)
    return data


class SignUpTests(TestCase):
    def test_valid_signup_creates_user_and_profile_and_signs_in(self):
        self.client.post(reverse("accounts:sign_up_beneficiary"), signup_data())
        user = User.objects.get(username="truck1")
        self.assertTrue(ProfileBeneficiary.objects.filter(user=user).exists())
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.id)

    def test_weak_password_bad_phone_and_bad_city_are_rejected(self):
        for change in ({"password": "1"}, {"contact_info": "abc"}, {"city": "paris"}, {"email": "not-an-email"}):
            self.client.post(reverse("accounts:sign_up_beneficiary"), signup_data(**change))
        self.assertFalse(User.objects.filter(username="truck1").exists())

    def test_input_is_kept_after_an_error(self):
        response = self.client.post(reverse("accounts:sign_up_beneficiary"), signup_data(password="1"))
        self.assertContains(response, 'value="t1@ex.com"')

    def test_duplicate_email_is_rejected(self):
        User.objects.create_user("other", "t1@ex.com", PASSWORD)
        self.client.post(reverse("accounts:sign_up_supplier"), signup_data())
        self.assertFalse(User.objects.filter(username="truck1").exists())


class AccountSafetyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.customer = User.objects.create_user("cust", "c@ex.com", PASSWORD)
        ProfileBeneficiary.objects.create(user=self.customer, name="C", contact_info="0500000000")
        self.supplier_user = User.objects.create_user("sup", "s@ex.com", PASSWORD)
        SupplierProfile.objects.create(user=self.supplier_user, name="S", contact_info="0500000001")

    def test_customer_cannot_become_a_supplier_by_visiting_supplier_pages(self):
        self.client.login(username="cust", password=PASSWORD)
        self.client.get(reverse("accounts:supplier_profile_view", args=["cust"]))
        self.client.post(reverse("accounts:update_supplier_profile"), {"first_name": "x", "last_name": "y", "email": "c@ex.com", "contact_info": "0500000000"})
        self.assertFalse(SupplierProfile.objects.filter(user=self.customer).exists())

    def test_account_deletion_needs_post_and_password(self):
        self.client.login(username="sup", password=PASSWORD)
        url = reverse("accounts:delete_supplier_account")
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url, {"password": "wrong"})
        self.assertTrue(User.objects.filter(username="sup").exists())
        self.client.post(url, {"password": PASSWORD})
        self.assertFalse(User.objects.filter(username="sup").exists())

    def test_opening_the_edit_page_does_not_save(self):
        self.client.login(username="cust", password=PASSWORD)
        response = self.client.get(reverse("accounts:update_beneficiary_profile"))
        self.assertNotContains(response, "تم تحديث الملف الشخصي بنجاح")

    def test_logout_requires_post(self):
        self.client.login(username="cust", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:log_out")).status_code, 405)

    def test_login_lockout(self):
        url = reverse("accounts:sign_in")
        for _ in range(5):
            self.client.post(url, {"username": "cust", "password": "nope"})
        response = self.client.post(url, {"username": "cust", "password": PASSWORD})
        self.assertEqual(response.status_code, 429)

    def test_login_ignores_external_next(self):
        response = self.client.post(reverse("accounts:sign_in") + "?next=https://evil.example/", {"username": "cust", "password": PASSWORD})
        self.assertEqual(response.url, reverse("main:index_view"))

    def test_notification_redirect_stays_on_site(self):
        self.client.login(username="cust", password=PASSWORD)
        note = Notification.objects.create(recipient=self.customer, notification_type="alert", message="x")
        response = self.client.get(reverse("notification:mark_notification_as_read", args=[note.id]) + "?next=https://evil.example/")
        self.assertEqual(response.url, "/")

    def test_password_reset_sends_email_and_is_limited(self):
        for _ in range(6):
            self.client.post(reverse("accounts:password_reset"), {"email": "c@ex.com"})
        self.assertEqual(len(mail.outbox), 5)

    def test_store_status_requires_supplier(self):
        self.client.login(username="cust", password=PASSWORD)
        response = self.client.post(reverse("main:store_status_handler"), {})
        self.assertEqual(response.status_code, 302)


class PrivateUploadTests(TestCase):
    def setUp(self):
        self.private = tempfile.mkdtemp()
        self.override = override_settings(PRIVATE_MEDIA_ROOT=self.private)
        self.override.enable()
        self.owner = User.objects.create_user("owner", "o@ex.com", PASSWORD)
        User.objects.create_user("other", "x@ex.com", PASSWORD)
        self.admin = User.objects.create_user("admin", "a@ex.com", PASSWORD, is_staff=True)

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.private, ignore_errors=True)

    def test_html_attachment_is_rejected(self):
        self.client.login(username="owner", password=PASSWORD)
        evil = SimpleUploadedFile("photo.png", b"<html><script>alert(1)</script></html>", content_type="image/png")
        self.client.post(reverse("support:create_report"), {"category": "product", "subject": "s", "description": "وصل الطلب ناقصًا ونحتاج حلًا سريعًا", "attachment": evil})
        self.assertFalse(Report.objects.exists())

    def test_report_attachment_access(self):
        self.client.login(username="owner", password=PASSWORD)
        pdf = SimpleUploadedFile("receipt.pdf", PDF, content_type="application/pdf")
        self.client.post(reverse("support:create_report"), {"category": "payment", "subject": "s", "description": "وصل الطلب ناقصًا ونحتاج حلًا سريعًا", "attachment": pdf})
        report = Report.objects.get()
        self.assertTrue(report.attachment.path.startswith(self.private))
        url = reverse("support:report_attachment", args=[report.id])
        self.assertEqual(self.client.get(url)["Content-Type"], "application/pdf")
        self.client.login(username="other", password=PASSWORD)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.login(username="admin", password=PASSWORD)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get("/media/" + report.attachment.name).status_code, 404)


class HeaderTests(TestCase):
    def test_security_headers(self):
        response = self.client.get("/")
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])
        self.assertEqual(response["X-Frame-Options"], "DENY")
