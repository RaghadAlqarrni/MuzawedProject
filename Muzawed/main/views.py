from decimal import Decimal, InvalidOperation
from django.views.decorators.http import require_POST
from django.shortcuts import render, redirect
from django.contrib import messages
from django.urls import reverse
from django.contrib.auth.views import LoginView
from supplier.models import SupplyDetails, SupplierProfile
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from datetime import datetime
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from .models import Contact
from .security import client_ip, hit, is_limited
from products.models import Product, City
import json
from support.models import Report
from django.db.models import Q, Min, Max

from django.shortcuts import render
from products.models import  CategoryImage


#def index_view(request):
#    if hasattr(request.user, 'supplier'):
#
#        return render(request, 'main/supplier_index.html')
#    
#
#    else:
#        return render(request, 'main/index.html')


def index_view(request):
    if hasattr(request.user, 'supplier'):
        supplier = request.user.supplier

       
        report = Report.objects.filter(user=request.user).first()

        context = {'supplier': supplier, 'report_id': report.id if report else None}

        return render(request, 'main/supplier_index.html', context)
    return render(request, 'main/index.html', _home_context())


ACCEPTED = SupplierProfile.RequestStatusChoises.ACCEPTED


def _seller(product):
    """The accepted supplier selling a product (products belong to a supplier's City row)."""
    for supplier in product.City.suppliers.all():
        if supplier.status == ACCEPTED:
            return supplier
    return None


def _home_context():
    products = (
        Product.objects.filter(City__suppliers__status=ACCEPTED, stock__gt=0)
        .select_related("City")
        .prefetch_related("City__suppliers__commercial_info", "City__suppliers__supply_details")
        .distinct()
        .order_by("-id")
    )
    # Interleave suppliers so the price board is not one supplier's whole catalogue.
    by_seller = {}
    for product in products[:60]:
        seller = _seller(product)
        if seller:
            by_seller.setdefault(seller.id, []).append({"product": product, "seller": seller})
    board = []
    while any(by_seller.values()) and len(board) < 12:
        for rows in by_seller.values():
            if rows:
                board.append(rows.pop(0))
    suppliers = (
        SupplierProfile.objects.filter(status=ACCEPTED)
        .select_related("commercial_info", "supply_details")
        .order_by("id")[:6]
    )
    return {"board": board[:6], "more": board[6:12], "suppliers": suppliers}


def credits_view(request):
    from .photo_credits import credits
    return render(request, 'main/credits.html', {"photos": credits()})


def contact_view(request):
    if request.method == 'POST':
        email = (request.POST.get('email') or '').strip()
        subject = (request.POST.get('subject') or '').strip()
        message = (request.POST.get('message') or '').strip()
        ip = client_ip(request)

        if is_limited('contact', ip, limit=5):
            messages.error(request, 'أرسلت عدة رسائل مؤخرًا. حاول مرة أخرى بعد ساعة.')
        elif not (email and subject and message):
            messages.error(request, 'جميع الحقول مطلوبة.')
        elif len(message) < 10:
            messages.error(request, 'الرسالة يجب أن تحتوي على 10 أحرف على الأقل.')
        elif len(subject) > 200 or len(message) > 5000 or len(email) > 254:
            messages.error(request, 'أحد الحقول طويل جدًا.')
        else:
            try:
                validate_email(email)
            except ValidationError:
                messages.error(request, 'صيغة البريد الإلكتروني غير صحيحة.')
                return render(request, 'main/contact.html')

            hit('contact', ip, window=3600)
            Contact.objects.create(
                user=request.user if request.user.is_authenticated else None,
                email=email,
                subject=subject,
                message=message
            )
            messages.success(request, 'تم إرسال رسالتك بنجاح! سنقوم بالرد عليك قريبًا.')
            return redirect('main:contact_view')

    return render(request, 'main/contact.html')


def about_view(request):
    return render(request, 'main/about.html')




@login_required
@login_required
@require_POST
def store_status_handler(request):
    """Save or clear the period when a supplier's store is closed."""
    supplier_profile = getattr(request.user, 'supplier', None)
    if supplier_profile is None:
        messages.error(request, "هذه الخاصية للموردين فقط.", "alert-danger")
        return redirect('main:index_view')

    supply_details, _ = SupplyDetails.objects.get_or_create(supplier=supplier_profile)
    from_date = request.POST.get('available_from')
    to_date = request.POST.get('available_to')
    supply_details.unavailable_from = None
    supply_details.unavailable_to = None

    if from_date and to_date:
        try:
            from_dt = timezone.make_aware(datetime.strptime(from_date, "%Y-%m-%dT%H:%M"))
            to_dt = timezone.make_aware(datetime.strptime(to_date, "%Y-%m-%dT%H:%M"))
        except ValueError:
            messages.error(request, "صيغة التاريخ غير صحيحة. الرجاء التحقق من المدخلات.")
            return redirect('main:index_view')
        if to_dt <= from_dt:
            messages.error(request, "يجب أن يكون تاريخ النهاية بعد تاريخ البداية.")
            return redirect('main:index_view')
        supply_details.unavailable_from = from_dt
        supply_details.unavailable_to = to_dt
        messages.success(request, f"تم حفظ فترة التوقف من {from_dt:%Y-%m-%d %H:%M} إلى {to_dt:%Y-%m-%d %H:%M}.")
    else:
        messages.info(request, "تمت إزالة فترات التوقف.")

    supply_details.save()
    return redirect('main:index_view')


def _price(value):
    try:
        price = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return None
    return price if price >= 0 else None


def our_suppliers_view(request):
    """Browse approved suppliers and their products.

    Only suppliers whose request was accepted are listed. Cities are matched by
    name because every supplier has its own City rows.
    """
    accepted = SupplierProfile.RequestStatusChoises.ACCEPTED
    suppliers = SupplierProfile.objects.filter(status=accepted)
    products = Product.objects.filter(City__suppliers__status=accepted).select_related("City").distinct()

    category = request.GET.get('category')
    min_price = _price(request.GET.get('min_price'))
    max_price = _price(request.GET.get('max_price'))
    delivery_type = request.GET.get('delivery_type')
    city = request.GET.get('city')
    search_query = (request.GET.get('q') or '').strip()[:100]

    customer = getattr(request.user, 'customer', None) if request.user.is_authenticated else None
    user_city_name = customer.city if customer and customer.city else None

    # Suppliers who only deliver fast (same city) cannot serve customers in other cities.
    if user_city_name:
        fast_only_elsewhere = SupplierProfile.objects.filter(
            supply_details__delivery_service='fast'
        ).exclude(cities_covered__city=user_city_name)
        suppliers = suppliers.exclude(id__in=fast_only_elsewhere.values_list('id', flat=True))
        products = products.exclude(City__suppliers__in=fast_only_elsewhere)

    if category in Product.ProductCategory.values:
        products = products.filter(category=category)
    if min_price is not None:
        products = products.filter(price__gte=min_price)
    if max_price is not None:
        products = products.filter(price__lte=max_price)

    if delivery_type == 'fast':
        if user_city_name:
            products = products.filter(
                Q(City__suppliers__supply_details__delivery_service='fast') |
                Q(City__suppliers__supply_details__delivery_service='both'),
                City__city=user_city_name,
            )
        else:
            products = Product.objects.none()
    elif delivery_type == 'shipping':
        products = products.filter(
            Q(City__suppliers__supply_details__delivery_service='shipping') |
            Q(City__suppliers__supply_details__delivery_service='both')
        )

    if city:
        products = products.filter(City__id=city) if city.isdigit() else products.filter(City__city=city)

    if search_query:
        products = products.filter(Q(name__icontains=search_query) | Q(description__icontains=search_query))
        suppliers = suppliers.filter(
            Q(user__username__icontains=search_query) | Q(commercial_info__store_name__icontains=search_query)
        )

    supplier_products = {}
    for product in products.prefetch_related("City__suppliers"):
        for supplier in product.City.suppliers.all():
            if supplier.status == accepted:
                supplier_products.setdefault(supplier, []).append(product)

    context = {
        'suppliers': suppliers,
        'supplier_products': supplier_products,
        'categories': Product.ProductCategory.choices,
        'selected_categories': request.GET.getlist('category'),
        'covered_cities': City.CityChoices.choices,
        'request': request,
        'product_categories': Product.ProductCategory.choices,
    }
    return render(request, 'main/our_suppliers.html', context)