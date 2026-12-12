from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from order.tests import PASSWORD, make_cart, make_supplier
from .models import Payment
from .services import PaymentVerificationError, verify_and_record


@override_settings(MOYASAR_SECRET_KEY="sk_test", MOYASAR_PUBLIC_KEY="pk_test")
class MoyasarVerificationTests(TestCase):
    def setUp(self):
        supplier, product = make_supplier()
        self.user = User.objects.create_user("alice", "a@ex.com", PASSWORD)
        self.order = make_cart(self.user, supplier, product, quantity=3)  # 30 SAR
        self.order.in_cart = False
        self.order.save()
        self.payment = Payment.objects.create(order=self.order, payment_method="credit", total_amount=Decimal("30"))

    def moyasar(self, **overrides):
        data = {"id": "pay_123", "status": "paid", "amount": 3000, "currency": "SAR", "metadata": {"order_id": str(self.order.id)}}
        data.update(overrides)
        return lambda payment_id: data

    def test_valid_payment_completes_order(self):
        verify_and_record(self.order, "pay_123", fetch=self.moyasar())
        self.payment.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.payment.status, "completed")
        self.assertEqual(self.payment.ref_id, "pay_123")
        self.assertEqual(self.order.status, "processing")

    def test_tampered_payments_are_rejected(self):
        cases = [
            {"status": "failed"},
            {"amount": 100},
            {"currency": "USD"},
            {"metadata": {"order_id": "999"}},
        ]
        for case in cases:
            with self.assertRaises(PaymentVerificationError):
                verify_and_record(self.order, "pay_123", fetch=self.moyasar(**case))
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "pending")

    def test_payment_id_cannot_be_reused_for_another_order(self):
        other = make_cart(self.user, self.order.supplier, self.order.items.first().product, quantity=3)
        Payment.objects.create(order=other, payment_method="credit", total_amount=Decimal("30"), status="completed", ref_id="pay_123")
        with self.assertRaises(PaymentVerificationError):
            verify_and_record(self.order, "pay_123", fetch=self.moyasar())

    def test_callback_page_uses_server_verification(self):
        self.client.login(username="alice", password=PASSWORD)
        with mock.patch("payment.views.verify_and_record", side_effect=PaymentVerificationError("no")) as verify:
            response = self.client.get(reverse("payment:moyasar_callback", args=[self.order.id]) + "?id=pay_123&status=paid")
        verify.assert_called_once()
        self.assertRedirects(response, reverse("payment:payment_page", args=[self.order.id]), fetch_redirect_response=False)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, "pending")

    def test_other_user_cannot_open_payment_page(self):
        User.objects.create_user("bob", "b@ex.com", PASSWORD)
        self.client.login(username="bob", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("payment:payment_page", args=[self.order.id])).status_code, 404)

    def test_old_unauthenticated_save_endpoint_is_gone(self):
        response = self.client.post("/payment/save-payment/", data='{"order_id": 1, "status": "paid"}', content_type="application/json")
        self.assertEqual(response.status_code, 404)
