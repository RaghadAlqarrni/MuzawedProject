from django.shortcuts import render, get_object_or_404, reverse, redirect
from accounts.models import ProfileBeneficiary, SupplierProfile
from django.contrib.auth import get_user_model
from main.models import Contact
from support.models import Report, ReportReply
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from supplier.models import CommercialInfo, SupplyDetails
from products.models import Product
from notification.models import Notification
from django.db.models import Count
from order.models import Order
from django.http import HttpRequest, HttpResponse
from django.core.paginator import Paginator
from django.db.models import Sum
from django.contrib.auth.decorators import login_required
from django.db.models import Case, IntegerField, When
from triage.models import ReportTriage
from triage.services import ai_enabled
from django.views.decorators.http import require_POST
import logging
from functools import wraps
from django.contrib.auth.views import redirect_to_login


def staff_required(view):
    """Admin pages: visitors go to sign-in, signed-in non-staff go home. Applied to every view here."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.user.is_staff:
            messages.error(request, "هذه الصفحة لفريق الإدارة فقط.", "alert-danger")
            return redirect("main:index_view")
        return view(request, *args, **kwargs)
    return wrapper


logger = logging.getLogger('muzawed.admin')

User = get_user_model()



@staff_required
def dashboard(request):
    if not request.user.is_staff:
        messages.error(request, "غير مصرح لك.")
        return redirect("main:index_view")

    try:
        new_suppliers = SupplierProfile.objects.filter(status='Pending')
        new_suppliers_count = SupplierProfile.objects.count()
        beneficiaries_count = ProfileBeneficiary.objects.count()
        total_users = User.objects.count()

        status_counts = SupplierProfile.objects.values('status').annotate(count=Count('id'))
        status_data = {
            'مقبول': 0,
            'مرفوض': 0,
            'قيد المعالجة': 0,
            'لا طلب': 0
        }

        for status in status_counts:
            if status['status'] == 'Accepted':
                status_data['مقبول'] = status['count']
            elif status['status'] == 'Rejected':
                status_data['مرفوض'] = status['count']
            elif status['status'] == 'Pending':
                status_data['قيد_المعالجة'] = status['count']
            elif status['status'] == 'No-request':
                status_data['لا_طلب'] = status['count']

        open_count = Report.objects.filter(status='open').count()
        closed_count = Report.objects.filter(status='closed').count()
        in_progress_count = Report.objects.filter(status='in_progress').count()
        print(f'in_progress is: {in_progress_count}')
        
    except Exception as e:
        logger.exception("dashboard error")
        messages.error(request, "حدث خطأ أثناء تحميل لوحة التحكم.")
        new_suppliers = []
        new_suppliers_count = 0
        beneficiaries_count = 0
        total_users = 0
        status_data = {
            'مقبول': 0,
            'مرفوض': 0,
            'قيد_المعالجة': 0,
            'لا_طلب': 0
        }
        open_count = closed_count = in_progress_count = 0

    context = {
        'new_suppliers_count': new_suppliers_count,
        'beneficiaries_count': beneficiaries_count,
        'total_users': total_users,
        'status_counts': status_data, 
        'suppliers': new_suppliers,
        'open_count': open_count,
        'closed_count': closed_count,
        'in_progress_count': in_progress_count
    }

    return render(request, 'administration/dashboard.html', context)



@staff_required
def suppliers_list_view(request):
    """
    View to display all supplier profiles to admin users only.
    Only staff members can access this page. Shows supplier info with pagination support.
    """

    if not request.user.is_staff:
        messages.error(request, "غير مصرح لك.")
        return redirect("main:index_view")

    suppliers = SupplierProfile.objects.select_related('user').all()
    paginator = Paginator(suppliers, 10)  
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'administration/supplier/suppliers_list.html', {
        'suppliers': suppliers,
        'page_obj': page_obj
    })




@staff_required
def supplier_detail_view(request, supplier_id):
    """
    Admin-only view to display detailed information about a specific supplier.
    Includes commercial and supply-related data. Allows deletion of the supplier account.
    """

    if not request.user.is_staff:
        messages.error(request, "غير مصرح لك.")
        return redirect("main:index_view")

    supplier = get_object_or_404(SupplierProfile, id=supplier_id)
    
    commercial_info = CommercialInfo.objects.filter(supplier=supplier).first()
    supply_details = SupplyDetails.objects.filter(supplier=supplier).first()

    if request.method == "POST":
        try:
            if 'delete_supplier' in request.POST:
                supplier.user.delete() 
                supplier.delete()      
                messages.success(request, "تم حذف المورد بنجاح.")
                return redirect('administration:suppliers_list_view') 
        except SupplierProfile.DoesNotExist:
            messages.error(request, "المورد غير موجود.")
        except Exception as e:
            logger.exception("admin view error")
            messages.error(request, "حدث خطأ. تم تسجيل المشكلة.")

    return render(request, 'administration/supplier/supplier_detail.html', {
        'supplier': supplier,
        'commercial_info': commercial_info,
        'supply_details': supply_details
    })



@staff_required
def supplier_requests_list(request):
    """
    Displays a list of supplier requests that have both commercial and supply details submitted.
    Accessible by admin users only.
    """

    if not request.user.is_staff:
        messages.error(request, "غير مصرح لك.")
        return redirect("main:index_view")
    
    try:
        pending_suppliers = SupplierProfile.objects.filter(commercial_info__isnull=False, supply_details__isnull=False)
        return render(request, 'administration/supplier/supplier_requests.html', {'suppliers': pending_suppliers,  'hide_header': True})

    except Exception as e:
        logger.exception("admin view error")
        messages.error(request, "حدث خطأ أثناء جلب بيانات الموردين. تم تسجيل المشكلة.")
        return redirect("main:index_view")




@staff_required
def supplier_request_detail(request, supplier_id):
    """
    Displays detailed information of a specific supplier request for admin users.
    Redirects to the supplier requests list if an error occurs.
    """
    if not request.user.is_staff:
        messages.error(request, "غير مصرح لك.")
        return redirect("main:index_view")

    try:
        supplier = get_object_or_404(SupplierProfile, id=supplier_id)
        
        commercial_info = CommercialInfo.objects.filter(supplier=supplier).first()
        supply_details = SupplyDetails.objects.filter(supplier=supplier).first()

        print(55555)
        context = {
            'supplier': supplier,
            'commercial_info': commercial_info,
            'supply_details': supply_details,
            'hide_header': True
        }
        

        return render(request, 'administration/supplier/supplier_request_detail.html', context)

    except Exception as e:
        logger.exception("admin view error")
        messages.error(request, "حدث خطأ أثناء تحميل تفاصيل المورد. تم تسجيل المشكلة.")
        
        return redirect("administration:supplier_requests_view")




@staff_required
@require_POST
def approve_supplier_view(request, supplier_id):
    """
    Approves and activates a supplier's account for admin users.
    Redirects to the supplier's request details page on success or error.
    """
    if not request.user.is_staff:
        messages.warning(request, "غير مصرح لك بالوصول")
        return redirect("main:index_view")

    try:
        supplier = get_object_or_404(SupplierProfile, id=supplier_id)
        supplier.status = SupplierProfile.RequestStatusChoises.ACCEPTED
        supplier.is_active = True
        supplier.save()

        messages.success(request, "تم قبول المورد وتفعيل الحساب بنجاح.")
        return redirect("administration:supplier_request_detail", supplier_id=supplier.id)
    except Exception as e:
        logger.exception("admin view error")
        messages.error(request, "حدث خطأ أثناء قبول المورد. تم تسجيل المشكلة.")
        return redirect("administration:supplier_requests_list")




@staff_required
@require_POST
def reject_supplier_view(request, supplier_id):
    """
    Rejects a supplier's request and deactivates the account, with an optional rejection reason.
    """
    if not request.user.is_staff:
        messages.warning(request, "غير مصرح لك بالوصول")
        return redirect("main:index_view")

    try:
        supplier = get_object_or_404(SupplierProfile, id=supplier_id)
        rejection_reason = (request.POST.get('reason') or 'تم الرفض من قبل الإدارة.').strip()[:1000]

        supplier.status = SupplierProfile.RequestStatusChoises.REJECTED
        supplier.rejection_reason = rejection_reason
        supplier.is_active = False
        supplier.save()

        messages.success(request, "تم رفض المورد.")
        return redirect("administration:supplier_request_detail", supplier_id=supplier.id)
    except Exception as e:
        logger.exception("admin view error")
        messages.error(request, "حدث خطأ أثناء رفض المورد. تم تسجيل المشكلة.")
        return redirect("administration:supplier_requests_list")









@staff_required
def beneficiary_list_view(request):
    """
    Displays a list of all beneficiaries for admin users.
    """
    if not request.user.is_staff:
        messages.error(request, "غير مصرح لك.")
        return redirect("main:index_view")

    beneficiaries = ProfileBeneficiary.objects.select_related('user').all()
    return render(request, 'administration/beneficiary/beneficiary_list.html', {
        'beneficiaries': beneficiaries,
        'hide_header': True

    })




@staff_required
def beneficiary_detail_view(request, beneficiary_id):
    """
    Displays details of a specific beneficiary and allows deletion for admin users.
    """
    if not request.user.is_staff:
        messages.error(request, "غير مصرح لك.")
        return redirect("main:index_view")

    beneficiary = get_object_or_404(ProfileBeneficiary, id=beneficiary_id)

    if request.method == "POST":
        try:
            if 'delete_beneficiary' in request.POST:
                beneficiary.user.delete()  
                beneficiary.delete()      
                messages.success(request, "تم حذف المستفيد بنجاح.")
                return redirect('administration:beneficiary_list_view')
        except ProfileBeneficiary.DoesNotExist:
            messages.error(request, "المستفيد غير موجود.")
        except Exception as e:
            logger.exception("admin view error")
            messages.error(request, "حدث خطأ. تم تسجيل المشكلة.")

    return render(request, 'administration/beneficiary/beneficiary_detail.html', {
        'beneficiary': beneficiary
    })





@staff_required
def contact_messages_list_view(request):
    if not request.user.is_staff:
        messages.error(request, "غير مصرح لك.")
        return redirect("main:index_view")

    if request.method == 'POST':
        message_id = request.POST.get('message_id')
        message = get_object_or_404(Contact, id=message_id)
        message.is_read = not message.is_read  
        message.save()
        return redirect('administration:contact_messages_list')  

    contact_messages = Contact.objects.all().order_by('-created_at')
    return render(request, 'administration/contact/contact_list.html', {
        'messages': contact_messages,
        'hide_header': True
    })






@staff_required
@login_required
def report_list_view(request):
    if request.user.is_staff:
        reports = Report.objects.all()
    else:
        reports = Report.objects.filter(user=request.user)

    # Open reports first, then by AI priority (urgent first), then newest.
    priority_rank = Case(
        When(triage__priority="urgent", then=0),
        When(triage__priority="high", then=1),
        When(triage__priority="normal", then=2),
        When(triage__priority="low", then=3),
        default=4,
        output_field=IntegerField(),
    )
    status_rank = Case(When(status="closed", then=1), default=0, output_field=IntegerField())
    reports = (
        reports.select_related("user", "triage")
        .annotate(priority_rank=priority_rank, status_rank=status_rank)
        .order_by("status_rank", "priority_rank", "-created_at")
    )

    return render(request, 'administration/reports/report_list.html', {
        'reports': reports,
        'hide_header': True,
        'ai_enabled': ai_enabled(),
    })


@staff_required
@login_required
def reply_to_report_view(request, report_id):
    report = get_object_or_404(Report, id=report_id)

    replies = ReportReply.objects.filter(report=report)

    if not request.user.is_staff:
        messages.error(request, "ليس لديك صلاحية للرد على الشكوى.", 'alert-danger')
        return redirect('administration:report_list')





    if request.method == 'POST':
        try:
            message = request.POST.get('message')
            responder = request.user  
    
            new_status = request.POST.get('status')
            if new_status in ['in_progress', 'closed']:
                report.status = new_status
                report.save()
    
            if not message or not message.strip():
                messages.error(request, 'لا يمكن إرسال رد فارغ.', 'alert-danger')
                return redirect('administration:reply_to_report_view', report_id=report.id)

            ai_draft = request.POST.get('ai_draft', '')
            from_ai_draft = request.POST.get('used_ai_draft') == '1' and bool(ai_draft)
            report_reply = ReportReply(
                report=report,
                responder=responder,
                message=message,
                is_admin_reply=True,
                from_ai_draft=from_ai_draft,
                ai_draft_edited=from_ai_draft and message.strip() != ai_draft.strip(),
            )
            Notification.objects.create(
                recipient=report.user,
                notification_type="reply",
                message=f'تم الرد على بلاغك رقم {report.id}.'
            )
    
            report_reply.save()
    
            messages.success(request, 'تم الرد على الشكوى بنجاح.', 'alert-success')
            return redirect('administration:reply_to_report_view', report_id=report.id)
        

        except Exception as e:
            logger.exception("reply error report=%s", report.id)
            messages.error(request, 'حدث خطأ أثناء إرسال الرد، حاول مرة أخرى.', 'alert-danger')


    triage = ReportTriage.objects.filter(report=report).first()
    return render(request, 'administration/reports/reply_to_report.html', {
        'report': report,
        'replies': replies,
        'triage': triage,
        'ai_enabled': ai_enabled(),
        'hide_header': True

    })




@staff_required
def order_list_view(request: HttpRequest):
    status = request.GET.get('status')  

    orders = Order.objects.all()

    if status:
        orders = orders.filter(status=status)

    return render(request, 'administration/orders/order_list.html', {
        'orders': orders,
        'selected_status': status,  
    })




@staff_required
def order_detail_view(request, order_id):
    order = get_object_or_404(Order, id=order_id)

    if not request.user.is_staff:
        messages.error(request, "غير مصرح لك.")
        return redirect("main:index_view")

    return render(request, 'administration/orders/order_detail.html', {
        'order': order,
    })










#def order_requests_list(request):
#    if not request.user.is_staff:
#        messages.error(request, "غير مسموح لك بالوصول إلى هذه الصفحة.")
#        return redirect("main:index_view")
#    
#    try:
#        # استعلام الطلبات المفتوحة
#        open_orders = Order.objects.filter(status="open")
#        
#        # استعلام الطلبات المغلقة
#        closed_orders = Order.objects.filter(status="closed")
#
#        return render(request, 'administration/order_requests.html', {
#            'open_orders': open_orders,
#            'closed_orders': closed_orders,
#            'hide_header': True
#        })
#
#    except Exception as e:
#        logger.exception("admin view error")
#        messages.error(request, "حدث خطأ أثناء جلب بيانات الطلبات.")
#        return redirect("main:index_view")
#    
#
#    messages.success(request, "تم تحديث حالة المورد وإرسال الإشعار.")
#    return redirect("administration:supplier_requests_list")
#
#
















