from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from order.tests import PASSWORD, make_supplier
from .models import Product


class ProductOwnershipTests(TestCase):
    def setUp(self):
        self.owner, self.product = make_supplier("owner")
        self.rival, _ = make_supplier("rival")

    def test_anonymous_and_other_suppliers_cannot_delete(self):
        url = reverse("products:remove_product_view", args=[self.product.id])
        self.client.post(url)
        self.client.login(username="rival", password=PASSWORD)
        self.client.post(url)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    def test_delete_requires_post(self):
        self.client.login(username="owner", password=PASSWORD)
        response = self.client.get(reverse("products:remove_product_view", args=[self.product.id]))
        self.assertEqual(response.status_code, 405)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    def test_owner_can_delete(self):
        self.client.login(username="owner", password=PASSWORD)
        self.client.post(reverse("products:remove_product_view", args=[self.product.id]))
        self.assertFalse(Product.objects.filter(pk=self.product.pk).exists())

    def test_other_supplier_cannot_edit(self):
        self.client.login(username="rival", password=PASSWORD)
        self.client.post(reverse("products:update_product_view", args=[self.product.id]), {"name": "hacked", "price": "1", "stock": "1"})
        self.product.refresh_from_db()
        self.assertNotEqual(self.product.name, "hacked")
