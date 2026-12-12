from django.db import models

from decimal import Decimal
from django.contrib.auth.models import User

from products.models import Product
from accounts.models import SupplierProfile

class Order(models.Model):
    STATUS_CHOICES = [
    ('open', 'مفتوح'),
    ('processing', 'قيد المعالجة'),
    ('closed', 'مستلم'),
    ('cancelled', 'ملغاة'),
    ]


    beneficiary = models.ForeignKey(User, on_delete=models.CASCADE, 
                                    related_name='beneficiary_orders')

    
    
    supplier = models.ForeignKey(
        SupplierProfile, on_delete=models.CASCADE, related_name='supplier_orders'
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='open')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    delivery_date = models.DateTimeField(blank=True,null=True)
    in_cart = models.BooleanField(default=True)

    def _str_(self):
        return f"Order {self.id} - {self.status}"
    

    @property
    def latest_payment(self):
        return self.payments.order_by("-created_at").first()

    @property
    def awaiting_card_payment(self):
        """A card order that has not been confirmed by Moyasar yet."""
        payment = self.latest_payment
        return bool(payment and payment.payment_method == "credit" and payment.status != "completed")

    def restock(self):
        """Return the items' quantities to stock (used when an order is rejected or deleted)."""
        for item in self.items.all():
            Product.objects.filter(pk=item.product_id).update(stock=models.F("stock") + item.quantity)

    @property
    def total(self):
        total = 0
        for item in self.items.all():  
            total += item.subtotal
        return total
    



class CartItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.IntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)


    def save(self, *args, **kwargs):
        # Compute the subtotal before a single save (the old version saved twice,
        # which broke CartItem.objects.create).
        self.subtotal = Decimal(self.quantity) * Decimal(self.unit_price)
        super().save(*args, **kwargs)

    def _str_(self):
        return f"{self.quantity} x {self.product.name} in Order {self.order.id}"