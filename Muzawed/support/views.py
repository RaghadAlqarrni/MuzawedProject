from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render, reverse
from notification.models import Notification

from django.db import transaction

from triage.services import triage_if_enabled
from .forms import ReportForm
from .models import Report, ReportReply


@login_required
def create_report(request):
    if request.method == "POST":
        form = ReportForm(request.POST, request.FILES)
        if form.is_valid():
            report = form.save(commit=False)
            report.user = request.user
            report.save()
            transaction.on_commit(lambda: triage_if_enabled(report.id))

            Notification.objects.create(
                recipient=request.user,
                notification_type="alert",
                message=f'تم استلام بلاغك بعنوان "{report.subject}". سنتواصل معك قريبًا.',
            )

            messages.success(request, "تم إرسال الشكوى بنجاح.", "alert-success")

        return redirect("support:create_report")

    return render(request, "reports/create_report.html")


@login_required
def view_report_replies(request, report_id):
    report = get_object_or_404(Report, id=report_id)

    if not request.user.is_staff and report.user != request.user:
        messages.error(request, "ليس لديك صلاحية لعرض هذه الشكوى.", "alert-danger")
        return redirect("administration:report_list")

    if request.user.is_staff:
        replies = ReportReply.objects.filter(report=report).order_by("-created_at")
    else:
        replies = ReportReply.objects.filter(
            report=report, is_admin_reply=True
        ).order_by("-created_at")

    return render(
        request, "reports/report_replies.html", {"report": report, "replies": replies}
    )





@login_required
def view_reports(request):
    # عرض جميع الشكاوى
    reports = Report.objects.filter(user=request.user)
    
    return render(request, "reports/report_list.html", {
        "reports": reports
    })
