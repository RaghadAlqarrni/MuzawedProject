from django.db import models

from support.models import Report


class ReportTriage(models.Model):
    """The AI's first read of a support report: priority, summary and a reply draft.

    The draft is never sent automatically. An admin reviews it, edits it if
    needed and sends it from the reply page.
    """

    class Priority(models.TextChoices):
        URGENT = "urgent", "عاجل"
        HIGH = "high", "مرتفع"
        NORMAL = "normal", "عادي"
        LOW = "low", "منخفض"

    class Status(models.TextChoices):
        DONE = "done", "Done"
        FAILED = "failed", "Failed"

    PRIORITY_ORDER = {"urgent": 0, "high": 1, "normal": 2, "low": 3}

    report = models.OneToOneField(Report, on_delete=models.CASCADE, related_name="triage")
    status = models.CharField(max_length=10, choices=Status.choices)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    suggested_category = models.CharField(max_length=20, choices=Report.CategoryChoices.choices, blank=True)
    summary = models.CharField(max_length=300, blank=True)
    reason = models.CharField(max_length=300, blank=True)
    flags = models.JSONField(default=list, blank=True)
    suggested_reply = models.TextField(blank=True)

    model_name = models.CharField(max_length=100, blank=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Triage for report {self.report_id}: {self.priority}"

    @property
    def category_differs(self):
        return bool(self.suggested_category) and self.suggested_category != self.report.category
