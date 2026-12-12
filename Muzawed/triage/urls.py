from django.urls import path

from . import views

app_name = "triage"

urlpatterns = [
    path("retriage/<int:report_id>/", views.retriage_view, name="retriage"),
]
