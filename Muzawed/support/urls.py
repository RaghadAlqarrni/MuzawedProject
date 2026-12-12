from django.urls import path

from . import views

app_name = "support"

urlpatterns = [
    path("reports/<int:report_id>/attachment/", views.report_attachment_view, name="report_attachment"),
    path("reports/", views.view_reports, name="view_report"),
    path("reports/create/", views.create_report, name="create_report"),
    path("reports/<int:report_id>/replies/", views.view_report_replies, name="view_report_replies"),
]