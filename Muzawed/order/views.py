import logging
from django.utils import timezone
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from notification.models import Notification 
from payment.models import Payment
from .models import Order
from django.http import HttpRequest
from django.urls import reverse
# Create your views here.
from .models import Product
from .models import Order, CartItem
from django.contrib import messages
from django.db import transaction
from django.db.models import F
from accounts.models import ProfileBeneficiary, SupplierProfile
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST

logger = logging.getLogger('muzawed.orders')

# def cart_view(request:HttpRequest):
#     items =Product.objects.all()
#     return render(request, "order/cart.html",{"items":items})



def cart_view(request: HttpRequest, order_id: int):
    """Display the contents of the cart to the user."""
    if not request.user.is_authenticated:
        messages.error(request, "يجب عليك تسجيل الدخول لعرض سلة التسوق الخاصة بك.", "alert-danger")
        return redirect("accounts:sign_in")

    cart = get_object_or_404(Order, id=order_id, beneficiary=request.user)
    items = cart.items.all()

    if not items:  # Check if the cart is empty
        cart.delete()
        messages.info(request, "سلة التسوق الخاصة بالطلب اصبحت فارغة.", "alert-info")  
        return redirect("order:cart_orders_view") 

    return render(request, "order/cart.html", {"order": cart, "items": items})

def add_to_cart_view(request: HttpRequest, product_id: int):
    if not request.user.is_authenticated:
        messages.error(request, "يجب عليك تسجيل الدخول لاضافة منتجات لسلة التسوق الخاصة بك.", "alert-danger")
        return redirect("accounts:sign_in")
    supplier_id = request.GET.get('supplier_id')
    print("this is the error ")
    print(request.GET)
    if not supplier_id:
        messages.error(request, "try", "alert-danger")
        return redirect("main:index_view")

    try:
        supplier_id = int(supplier_id)
    except ValueError as error:
        messages.error(request, "المورد غير موجود.", "alert-danger")
        print("an error ",error)
        return redirect("main:index_view")

    try:
        supplier = SupplierProfile.objects.get(pk=supplier_id)

    except SupplierProfile.DoesNotExist as error:
        messages.error(request, "المورد غير موجود.", "alert-danger")
        print("an error ",error)

        return redirect("main:index_view")

    cart = Order.objects.filter(supplier=supplier, beneficiary=request.user, in_cart=True).first()
    if cart is None:
        cart = Order(supplier=supplier, beneficiary=request.user)
        cart.save()

    """Add a product to the cart, and increase the quantity if it already exists."""
    if not request.user.is_authenticated:
        messages.error(request, "يجب عليك تسجيل الدخول لإضافة عناصر إلى سلة التسوق الخاصة بك.", "alert-danger")
        return redirect("accounts:sign_in")

    if not ProfileBeneficiary.objects.filter(user=request.user).exists():
        messages.error(request, "يمكن للمستخدم فقط إضافة عناصر إلى سلة التسوق.", "alert-danger")
        return redirect('main:index_view')

    try:
        with transaction.atomic():
            product = get_object_or_404(Product, id=product_id)
            if product.stock == 0:
                messages.warning(request, "عذرًا، هذا المنتج غير متوفر حاليًا.", "alert-warning")
                return redirect(reverse("products:product_details_view", kwargs={'product_id': product_id}) + f"?supplier_id={supplier_id}")

            quantity = int(request.GET.get('quantity', product.min_order_quantity))
            if quantity <= 0:
                messages.error(request, "الكمية غير صالحة.", "alert-danger")
                return redirect(reverse("products:product_details_view", kwargs={'product_id': product_id}) + f"?supplier_id={supplier_id}")

            # Try to get the existing cart item
            cart_item = CartItem.objects.select_for_update().filter(order=cart, product=product).first()
            if cart_item:
                # The row is locked, so a plain addition is safe and keeps the subtotal correct.
                cart_item.quantity += quantity
                cart_item.save()
            else:
                # If the item doesn't exist, create a new one
                unit_price = product.price
                cart_item = CartItem(order=cart, product=product, quantity=quantity, unit_price=unit_price)
                cart_item.save() 
     

            messages.success(request, "تمت إضافة المنتج إلى العربة بنجاح", "alert-success")

    except Exception as e:
        logger.exception("add to cart failed product=%s", product_id)
        messages.error(request, "حدث خطأ أثناء إضافة المنتج، حاول مرة أخرى.", "alert-danger")

    return redirect(reverse("supplier:store_view") + f"?supplier_id={supplier_id}")


@login_required
@require_POST
def remove_from_cart_view(request:HttpRequest ,order_id, cartItem_id):
    try:

        item = get_object_or_404(
            CartItem, id=cartItem_id, order_id=order_id,
            order__beneficiary=request.user, order__in_cart=True,
        )
        item.delete()  
        

    except Exception as error :
        messages.error(request, f"حدث خطأ أثناء حذف المنتج", "alert-danger")
    return redirect("order:cart_view", order_id)

        

def cart_orders_view(request):
    """
    Displays all 'in cart' orders for the logged-in user as cards,
    with options to view details/checkout or delete the order.
    """
    if not request.user.is_authenticated:
        messages.error(request, "يجب عليك تسجيل الدخول لعرض سلة التسوق الخاصة بك.", "alert-danger")
        return redirect("accounts:sign_in")


    cart_orders = Order.objects.filter(beneficiary=request.user, in_cart=True).order_by('created_at')

    context = {
        'cart_orders': cart_orders,
    }
    return render(request, 'order/cart_orders.html',context)


@login_required
@require_POST
def delete_cart_order_view(request, order_id):
    """
    Deletes an entire order from the cart.
    """

    order = get_object_or_404(Order, id=order_id, beneficiary=request.user, in_cart=True)
    order.delete()  
    messages.success(request, "تم حذف الطلب بنجاح!")

    return redirect('order:cart_orders_view')  



def supplier_orders_view(request):
    '''Displays all orders related to the current supplier.'''
      
    if not request.user.is_authenticated:
       messages.error(request, "يجب عليك تسجيل الدخول للوصول إلى هذه الصفحة.", "alert-danger")
       return redirect("accounts:sign_in")

    if not SupplierProfile.objects.filter(user=request.user).exists():
        messages.error(request, "هذه الصفحة مخصصة لحسابات الموردين فقط.", "alert-danger")
        return redirect('main:index_view')


    supplier: SupplierProfile = request.user.supplier
    orders = Order.objects.filter(supplier=supplier)

    order_status = request.GET.get('status')  

    if order_status:
        orders = orders.filter(status=order_status)  

    return render(request, 'order/supplier_orders_list.html', {
        'orders': orders
    })


@login_required
@require_POST
def process_order(request, order_id):
    """Check out a cart.

    Cash and deferred orders are placed straight away. Card orders are placed
    with a pending payment and the customer is sent to the Moyasar page; the
    payment is marked complete only after the server verifies it with Moyasar.
    """
    order = get_object_or_404(Order, pk=order_id, beneficiary=request.user, in_cart=True)
    payment_method = request.POST.get('payment_method')

    allowed = {Payment.MethodChoices.CASH, Payment.MethodChoices.CREDIT}
    supply_details = getattr(order.supplier, 'supply_details', None)
    if supply_details and supply_details.late_payment_options:
        allowed.add(Payment.MethodChoices.DEFERRED)
    if payment_method not in allowed:
        messages.error(request, "طريقة الدفع غير متاحة لهذا الطلب.", "alert-danger")
        return redirect('order:cart_view', order.id)

    with transaction.atomic():
        items = list(order.items.select_related('product').select_for_update())
        if not items:
            messages.error(request, "السلة فارغة.", "alert-danger")
            return redirect('order:cart_view', order.id)

        out_of_stock = [item.product.name for item in items if item.product.stock < item.quantity]
        if out_of_stock:
            messages.error(request, "المنتجات التالية غير متوفرة بالكمية المطلوبة: " + ", ".join(out_of_stock))
            return redirect('order:cart_view', order.id)

        for item in items:
            Product.objects.filter(pk=item.product_id).update(stock=F('stock') - item.quantity)

        Payment.objects.create(order=order, payment_method=payment_method, total_amount=order.total)
        order.in_cart = False
        order.save(update_fields=['in_cart', 'updated_at'])

    if payment_method == Payment.MethodChoices.CREDIT:
        return redirect('payment:payment_page', order_id=order.id)

    messages.success(request, "تم اتمام الطلب بنجاح!")
    return redirect('order:beneficiary_orders_view')




 


#def check_and_delete_expired_orders():
#    """
#    Function that checks orders with fast shipping that are not accepted by the supplier
#    after a certain amount of time (2 hours). If the order is not accepted, it gets canceled.
#    """
#    # تحديد الوقت قبل ساعتين من الآن
#    two_hours_ago = timezone.now() - timezone.timedelta(hours=2)
#
#    # البحث عن الطلبات السريعة المفتوحة ولم يتم قبولها بعد
#    pending_orders = Order.objects.filter(
#        shipping_method="fast",
#        status="open",
#        created_at__lte=two_hours_ago
#    )
#
#    for order in pending_orders:
#        # تغيير الحالة إلى ملغى
#        order.status = "cancelled"
#        order.save()
#
#        # الحصول على المستفيد من الطلب
#        beneficiary = order.beneficiary
#
#        # إنشاء الإشعار
#        message = f"عذراً، تم إلغاء الطلب رقم {order.id} بسبب عدم قبول المورد خلال ساعتين."
#        
#        # إرسال إشعار للمستفيد
#        Notification.objects.create(
#            recipient=beneficiary.user,
#            notification_type='alert',  # يمكنك تخصيص نوع الإشعار حسب الحاجة
#            message=message
#        )
#
def supplier_order_detail(request, order_id):
    '''Shows the details of a specific order for the supplier and allows them to accept, reject, delete, or mark as delivered.'''

    if not request.user.is_authenticated:
        messages.error(request, "يجب عليك تسجيل الدخول للوصول إلى هذه الصفحة.", "alert-danger")
        return redirect("accounts:sign_in")

    if not SupplierProfile.objects.filter(user=request.user).exists():
        messages.error(request, "هذه الصفحة مخصصة لحسابات الموردين فقط.", "alert-danger")
        return redirect('main:index_view')

    order = Order.objects.get(id=order_id)

    # Check if order is already in "processing" or "closed" state
    actions_disabled = order.status in ['processing', 'closed', 'cancelled']
    
    if request.method == "POST":
        action = request.POST.get("action")
        
        if action == "accept" and order.status == 'open':
            order.status = 'processing'  
            order.save()
            messages.success(request, "تم قبول الطلب وهو الآن قيد المعالجة.")

            Notification.objects.create(
                recipient=order.beneficiary,  # المستفيد
                notification_type='alert',
                message='تم قبول طلبك وهو الآن قيد المعالجة.'
            )

        
        elif action == "reject" and order.status == 'open':
            order.status = 'cancelled'  
            order.save()
            messages.warning(request, "تم رفض الطلب.")

            Notification.objects.create(
                recipient=order.beneficiary,
                notification_type='alert',
                message=' تم رفض طلبك من قبل المورد .'
            )

        
        elif action == "delete" and not actions_disabled:
            order.delete()
            messages.success(request, "تم حذف الطلب.")
            return redirect('order:supplier_orders')  
        
        elif action == "mark_delivered" and order.status == 'processing':  
            order.status = 'closed'  
            order.delivery_date = timezone.now()  
            order.save()
            messages.success(request, "تم تسليم الطلب بنجاح.")

            Notification.objects.create(
                recipient=order.beneficiary,
                notification_type='alert',
                message='تم تسليم طلبك بنجاح.'
            )

        
        return redirect('order:supplier_order_detail', order_id=order.id)

    cart_items = order.items.all()
    return render(request, 'order/supplier_order_detail.html', {
        'order': order,
        'cart_items': cart_items,
        'actions_disabled': actions_disabled
    })


#def supplier_order_detail(request, order_id):
#    '''Shows the details of a specific order for the supplier and allows them to accept, reject, delete, or mark as delivered.'''
#
#    if not request.user.is_authenticated:
#        messages.error(request, "يجب عليك تسجيل الدخول للوصول إلى هذه الصفحة.", "alert-danger")
#        return redirect("accounts:sign_in")
#
#    if not SupplierProfile.objects.filter(user=request.user).exists():
#        messages.error(request, "هذه الصفحة مخصصة لحسابات الموردين فقط.", "alert-danger")
#        return redirect('main:index_view')
#
#    order = Order.objects.get(id=order_id)
#
#    # Check if order is already in "processing" or "closed" state
#    actions_disabled = order.status in ['processing', 'closed', 'cancelled']
#    
#    # تحقق من صلاحية الطلب وحذفه إذا لزم الأمر
#    if order.shipping_method == "fast" and order.status == "open":
#        check_and_delete_expired_orders()  # تنفيذ منطق الحذف بناءً على الوقت
#    
#    if request.method == "POST":
#        action = request.POST.get("action")
#        
#        if action == "accept" and order.status == 'open':
#            order.status = 'processing'  
#            order.save()
#            messages.success(request, "تم قبول الطلب وهو الآن قيد المعالجة.")
#        
#        elif action == "reject" and order.status == 'open':
#            order.status = 'cancelled'  
#            order.save()
#            messages.warning(request, "تم رفض الطلب.")
#        
#        elif action == "delete" and not actions_disabled:
#            order.delete()
#            messages.success(request, "تم حذف الطلب.")
#            return redirect('order:supplier_orders')  
#        
#        elif action == "mark_delivered" and order.status == 'processing':  
#            order.status = 'closed'  
#            order.delivery_date = timezone.now()  
#            order.save()
#            messages.success(request, "تم تسليم الطلب بنجاح.")
#        
#        return redirect('order:supplier_order_detail', order_id=order.id)
#
#    cart_items = order.items.all()
#    return render(request, 'order/supplier_order_detail.html', {
#        'order': order,
#        'cart_items': cart_items,
#        'actions_disabled': actions_disabled
#    })

@login_required
def beneficiary_orders_view(request):
    my_orders = Order.objects.filter(beneficiary=request.user, in_cart=False)
    current_orders = my_orders.filter(status__in=['open', 'processing'])
    closed_orders = my_orders.filter(status='closed')

    context = {
        'current_orders': current_orders,
        'closed_orders': closed_orders,
    }
    return render(request, 'order/orders.html', context)