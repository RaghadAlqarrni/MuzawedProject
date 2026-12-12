from django.contrib import admin

from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    """Payments are written only by checkout and Moyasar verification; read-only here for audits."""

    list_display = ("id", "order", "payment_method", "status", "total_amount", "ref_id", "created_at")
    list_filter = ("status", "payment_method")
    search_fields = ("ref_id", "order__id")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
