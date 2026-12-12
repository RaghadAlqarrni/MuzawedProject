from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.models import ProfileBeneficiary, SupplierProfile
from payment.models import Payment
from products.models import Product
from supplier.models import City
from .models import CartItem, Order

PASSWORD = "pass-12345-ok"


def make_supplier(username="supplier"):
    user = User.objects.create_user(username, f"{username}@ex.com", PASSWORD)
    supplier = SupplierProfile.objects.create(user=user, name=username, contact_info="050")
    city = City.objects.create(city="riyadh")
    city.suppliers.add(supplier)
    product = Product.objects.create(
        name=f"{username} tomatoes", price=Decimal("10"), stock=100, unit="kg",
        category="agricultural", subcategory="vegetables", City=city,
    )
    return supplier, product


def make_cart(user, supplier, product, quantity=5):
    order = Order.objects.create(beneficiary=user, supplier=supplier)
    CartItem.objects.create(order=order, product=product, quantity=quantity, unit_price=product.price)
    return order


class CartAndCheckoutAccessTests(TestCase):
    def setUp(self):
        self.supplier, self.product = make_supplier()
        self.alice = User.objects.create_user("alice", "a@ex.com", PASSWORD)
        self.bob = User.objects.create_user("bob", "b@ex.com", PASSWORD)
        self.alice_cart = make_cart(self.alice, self.supplier, self.product)

    def test_other_user_cannot_view_or_change_a_cart(self):
        self.client.login(username="bob", password=PASSWORD)
        item = self.alice_cart.items.first()
        self.assertEqual(self.client.get(reverse("order:cart_view", args=[self.alice_cart.id])).status_code, 404)
        self.client.post(reverse("order:remove_from_cart_view", args=[self.alice_cart.id, item.id]))
        self.client.post(reverse("order:delete_cart_order_view", args=[self.alice_cart.id]))
        self.client.post(reverse("order:process_order", args=[self.alice_cart.id]), {"payment_method": "cash"})
        self.assertTrue(CartItem.objects.filter(pk=item.pk).exists())
        self.alice_cart.refresh_from_db()
        self.assertTrue(self.alice_cart.in_cart)

    def test_destructive_cart_actions_reject_get(self):
        self.client.login(username="alice", password=PASSWORD)
        item = self.alice_cart.items.first()
        response = self.client.get(reverse("order:remove_from_cart_view", args=[self.alice_cart.id, item.id]))
        self.assertEqual(response.status_code, 405)

    def test_my_orders_lists_only_my_orders(self):
        self.client.login(username="alice", password=PASSWORD)
        self.client.post(reverse("order:process_order", args=[self.alice_cart.id]), {"payment_method": "cash"})
        bob_order = make_cart(self.bob, self.supplier, self.product)
        bob_order.in_cart = False
        bob_order.status = "processing"
        bob_order.save()
        self.client.logout()
        self.client.login(username="bob", password=PASSWORD)
        response = self.client.get(reverse("order:beneficiary_orders_view"))
        ids = [o.id for o in response.context["current_orders"]]
        self.assertEqual(ids, [bob_order.id])

    def test_cash_checkout_reduces_stock_and_records_pending_payment(self):
        self.client.login(username="alice", password=PASSWORD)
        self.client.post(reverse("order:process_order", args=[self.alice_cart.id]), {"payment_method": "cash"})
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 95)
        payment = Payment.objects.get(order=self.alice_cart)
        self.assertEqual(payment.status, "pending")
        self.assertEqual(payment.total_amount, Decimal("50"))

    def test_deferred_payment_requires_supplier_permission(self):
        self.client.login(username="alice", password=PASSWORD)
        self.client.post(reverse("order:process_order", args=[self.alice_cart.id]), {"payment_method": "deferred"})
        self.alice_cart.refresh_from_db()
        self.assertTrue(self.alice_cart.in_cart)
        self.assertFalse(Payment.objects.exists())

    def test_card_checkout_goes_to_payment_page_without_marking_paid(self):
        self.client.login(username="alice", password=PASSWORD)
        response = self.client.post(reverse("order:process_order", args=[self.alice_cart.id]), {"payment_method": "credit"})
        self.assertRedirects(response, reverse("payment:payment_page", args=[self.alice_cart.id]), fetch_redirect_response=False)
        self.assertEqual(Payment.objects.get().status, "pending")


class AddToCartTests(TestCase):
    def test_adding_the_same_product_twice_updates_quantity_and_subtotal(self):
        supplier, product = make_supplier()
        alice = User.objects.create_user("alice", "a@ex.com", PASSWORD)
        ProfileBeneficiary.objects.create(user=alice, name="Alice Truck", contact_info="050")
        self.client.login(username="alice", password=PASSWORD)
        url = reverse("order:add_to_cart_view", args=[product.id]) + f"?supplier_id={supplier.id}&quantity=2"
        self.client.get(url)
        self.client.get(url)
        item = CartItem.objects.get()
        self.assertEqual(item.quantity, 4)
        self.assertEqual(item.subtotal, Decimal("40"))
