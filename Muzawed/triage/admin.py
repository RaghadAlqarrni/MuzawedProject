from django.contrib import admin

from .models import ReportTriage


@admin.register(ReportTriage)
class ReportTriageAdmin(admin.ModelAdmin):
    list_display = ("report", "status", "priority", "suggested_category", "input_tokens", "output_tokens", "created_at")
    list_filter = ("status", "priority")
    readonly_fields = [f.name for f in ReportTriage._meta.fields]
