from django.contrib.auth.models import User
from django.test import TestCase

from order.tests import PASSWORD, make_supplier

ADMIN_PAGES = ["/administration/orders/", "/administration/contact-messages/", "/administration/suppliers/",
               "/administration/reports/", "/administration/beneficiary/", "/administration/admin/"]
SUPPLIER_PAGES = ["/products/product_stock/", "/products/add_product/", "/supplier/cities/",
                  "/supplier/store_info/", "/supplier/dashboard/reports/", "/order/supplier/orders/"]


class PageAccessTests(TestCase):
    """Pages that need an account must turn visitors away, never crash (a 500 is a bug)."""

    def setUp(self):
        self.buyer = User.objects.create_user("truck", "t@ex.com", PASSWORD)
        make_supplier("farm")

    def test_visitors_are_redirected(self):
        for path in ADMIN_PAGES + SUPPLIER_PAGES:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 302)

    def test_buyers_cannot_open_admin_or_supplier_pages(self):
        self.client.login(username="truck", password=PASSWORD)
        for path in ADMIN_PAGES + SUPPLIER_PAGES:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertIn(response.status_code, (302, 403, 404))

    def test_suppliers_still_reach_their_pages(self):
        self.client.login(username="farm", password=PASSWORD)
        for path in SUPPLIER_PAGES:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)


class NoServerErrorsTests(TestCase):
    """Every page, opened with sample ids, by a visitor, a buyer and a supplier: none may crash."""

    def setUp(self):
        from decimal import Decimal
        from order.models import CartItem, Order
        from support.models import Report
        self.supplier, self.product = make_supplier("farm")
        self.buyer = User.objects.create_user("truck", "t@ex.com", PASSWORD)
        order = Order.objects.create(beneficiary=self.buyer, supplier=self.supplier, in_cart=False)
        CartItem.objects.create(order=order, product=self.product, quantity=2, unit_price=Decimal("10"))
        Report.objects.create(user=self.buyer, subject="s", description="d")

    def _paths(self):
        from django.urls import get_resolver
        from django.urls.resolvers import URLPattern, URLResolver
        ids = {"product_id": self.product.id, "order_id": 1, "report_id": 1, "supplier_id": self.supplier.id,
               "beneficiary_id": 1, "city_id": 1, "info_id": 1, "notification_id": 1, "cartItem_id": 1,
               "user_name": "truck", "kind": "registration_document", "uidb64": "x", "token": "y"}
        out = []

        def walk(resolver, prefix=""):
            for p in resolver.url_patterns:
                route = prefix + str(p.pattern)
                if isinstance(p, URLResolver):
                    if not route.startswith(("admin/", "media")):
                        walk(p, route)
                elif isinstance(p, URLPattern) and "logout" not in route and "delete" not in route:
                    path = "/" + route
                    for key, value in ids.items():
                        path = path.replace(f"<int:{key}>", str(value)).replace(f"<{key}>", str(value)).replace(f"<str:{key}>", str(value))
                    if "<" not in path and "^" not in path:
                        out.append(path)
        walk(get_resolver())
        return out

    def test_no_page_returns_500(self):
        paths = self._paths()
        self.assertGreater(len(paths), 40)
        for who in (None, "truck", "farm"):
            self.client.logout()
            if who:
                self.client.login(username=who, password=PASSWORD)
            for path in paths:
                with self.subTest(user=who or "visitor", path=path):
                    self.assertLess(self.client.get(path).status_code, 500)
