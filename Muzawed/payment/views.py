from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from order.models import Order
from .models import Payment
from .services import PaymentVerificationError, to_halalas, verify_and_record


def _pending_card_order(request, order_id):
    order = get_object_or_404(Order, id=order_id, beneficiary=request.user, in_cart=False)
    payment = order.payments.filter(payment_method=Payment.MethodChoices.CREDIT).order_by("-created_at").first()
    if payment is None:
        return order, None
    return order, payment


@login_required
def payment_page(request, order_id):
    order, payment = _pending_card_order(request, order_id)
    if payment is None or payment.status == Payment.StatusChoices.COMPLETED:
        return redirect("order:beneficiary_orders_view")
    return render(request, "payment/payment.html", {
        "order": order,
        "amount": to_halalas(order.total),
        "publishable_key": settings.MOYASAR_PUBLIC_KEY,
        "callback_url": request.build_absolute_uri(reverse("payment:moyasar_callback", args=[order.id])),
    })


@login_required
def moyasar_callback(request, order_id):
    """Moyasar redirects here with ?id=<payment id>. The id is verified with Moyasar before anything changes."""
    order, payment = _pending_card_order(request, order_id)
    moyasar_id = request.GET.get("id", "")
    if payment is None or not moyasar_id:
        messages.error(request, "لم نجد عملية دفع لهذا الطلب.", "alert-danger")
        return redirect("order:beneficiary_orders_view")
    try:
        verify_and_record(order, moyasar_id)
    except PaymentVerificationError:
        messages.error(request, "لم يتم تأكيد الدفع. لم يُخصم أي مبلغ إضافي، ويمكنك المحاولة مرة أخرى.", "alert-danger")
        return redirect("payment:payment_page", order_id=order.id)
    messages.success(request, "تم الدفع بنجاح وطلبك قيد المعالجة.", "alert-success")
    return redirect("order:beneficiary_orders_view")
