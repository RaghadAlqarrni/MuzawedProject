from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from order.models import CartItem, Order
from order.tests import PASSWORD, make_supplier


class RevenueReportTests(TestCase):
    def setUp(self):
        self.supplier, self.product = make_supplier("farm")
        self.other, other_product = make_supplier("rival")
        self.buyer = User.objects.create_user("truck", "t@ex.com", PASSWORD)

        def order(supplier, product, quantity, status, in_cart=False):
            o = Order.objects.create(beneficiary=self.buyer, supplier=supplier, status=status, in_cart=in_cart)
            CartItem.objects.create(order=o, product=product, quantity=quantity, unit_price=product.price)

        order(self.supplier, self.product, 4, "closed")
        order(self.supplier, self.product, 6, "closed")
        order(self.supplier, self.product, 3, "processing")
        order(self.supplier, self.product, 9, "open", in_cart=True)   # still a cart: not revenue
        order(self.other, other_product, 50, "closed")                # another supplier's sale

    def test_report_counts_only_this_suppliers_delivered_orders(self):
        self.client.login(username="farm", password=PASSWORD)
        response = self.client.get(reverse("supplier:reports_dashboard"))
        self.assertEqual(response.status_code, 200)
        price = self.product.price
        self.assertEqual(response.context["earned"], price * 10)
        self.assertEqual(response.context["pending"], price * 3)
        self.assertEqual(response.context["delivered_orders"], 2)
        rows = list(response.context["rows"])
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["quantity"], rows[0]["orders"], rows[0]["customers"]), (10, 2, 1))

    def test_report_is_for_suppliers_only(self):
        self.client.login(username="truck", password=PASSWORD)
        response = self.client.get(reverse("supplier:reports_dashboard"))
        self.assertRedirects(response, reverse("main:index_view"), fetch_redirect_response=False)
