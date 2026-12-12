"""Server-side verification of Moyasar card payments.

The browser only tells us a payment id. Its status, amount, currency and the
order it belongs to are read back from Moyasar's API with the secret key, so a
customer cannot mark an order as paid by sending a fake "paid" message.
"""

import logging
from decimal import Decimal

import requests
from django.conf import settings
from django.db import transaction

from .models import Payment

logger = logging.getLogger("muzawed.payments")


class PaymentVerificationError(Exception):
    pass


def to_halalas(amount: Decimal) -> int:
    return int((Decimal(amount) * 100).quantize(Decimal("1")))


def fetch_moyasar_payment(payment_id: str) -> dict:
    if not settings.MOYASAR_SECRET_KEY:
        raise PaymentVerificationError("Moyasar is not configured.")
    response = requests.get(
        f"{settings.MOYASAR_API_URL}/payments/{payment_id}",
        auth=(settings.MOYASAR_SECRET_KEY, ""),
        timeout=10,
    )
    if response.status_code != 200:
        raise PaymentVerificationError(f"Moyasar returned HTTP {response.status_code}.")
    return response.json()


def verify_and_record(order, moyasar_payment_id: str, fetch=fetch_moyasar_payment) -> Payment:
    """Mark the order's pending card payment as completed if Moyasar confirms it."""
    data = fetch(moyasar_payment_id)
    expected = to_halalas(order.total)

    problems = []
    if data.get("status") != "paid":
        problems.append(f"status is {data.get('status')!r}")
    if data.get("amount") != expected:
        problems.append(f"amount {data.get('amount')} != {expected}")
    if (data.get("currency") or "").upper() != "SAR":
        problems.append(f"currency {data.get('currency')!r}")
    if str((data.get("metadata") or {}).get("order_id")) != str(order.id):
        problems.append("payment belongs to a different order")
    if Payment.objects.filter(ref_id=data.get("id")).exclude(order=order).exists():
        problems.append("payment id already used")

    with transaction.atomic():
        payment = (
            Payment.objects.select_for_update()
            .filter(order=order, payment_method=Payment.MethodChoices.CREDIT)
            .order_by("-created_at")
            .first()
        )
        if payment is None:
            raise PaymentVerificationError("No card payment is waiting for this order.")
        if payment.status == Payment.StatusChoices.COMPLETED:
            return payment
        if problems:
            logger.warning("rejected Moyasar payment %s for order %s: %s", moyasar_payment_id, order.id, "; ".join(problems))
            raise PaymentVerificationError("; ".join(problems))

        payment.status = Payment.StatusChoices.COMPLETED
        payment.ref_id = data["id"]
        payment.save(update_fields=["status", "ref_id", "updated_at"])
        order.status = "processing"
        order.save(update_fields=["status", "updated_at"])
    logger.info("order %s paid by Moyasar payment %s", order.id, moyasar_payment_id)
    return payment
