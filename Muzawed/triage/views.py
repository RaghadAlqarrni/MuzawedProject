from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from support.models import Report
from .services import ai_enabled, triage_report


@staff_member_required
@require_POST
def retriage_view(request, report_id):
    report = get_object_or_404(Report, pk=report_id)
    if not ai_enabled():
        messages.error(request, "الفرز الآلي غير مفعّل على هذا الخادم.", "alert-danger")
    else:
        result = triage_report(report)
        if result.status == "done":
            messages.success(request, "تم تحديث الفرز الآلي.", "alert-success")
        else:
            messages.error(request, "تعذّر الفرز الآلي، حاول لاحقًا.", "alert-danger")
    return redirect("administration:reply_to_report_view", report_id=report.id)
