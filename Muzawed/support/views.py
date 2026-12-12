from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render, reverse
from main.security import private_file_response
from notification.models import Notification

from django.db import transaction

from triage.services import triage_if_enabled
from .forms import ReportForm
from .models import Report, ReportReply


@login_required
def create_report(request):
    form = ReportForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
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

            messages.success(request, "تم إرسال الشكوى بنجاح، وستصلك الردود في صفحة شكاواي.", "alert-success")
            return redirect("support:view_report")

        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error, "alert-danger")

    return render(request, "reports/create_report.html", {"form": form})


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



@login_required
def report_attachment_view(request, report_id):
    """A report's attachment is visible to the person who filed it and to staff."""
    report = get_object_or_404(Report, pk=report_id)
    if not (request.user.is_staff or report.user_id == request.user.id):
        raise Http404
    return private_file_response(report.attachment, f"report-{report.id}-attachment")
