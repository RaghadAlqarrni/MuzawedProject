"""Triage open reports that have no AI triage yet (or whose triage failed).

Run it on a schedule, for example every 10 minutes with cron:
    */10 * * * * cd /app/Muzawed && python manage.py triage_reports
"""

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from support.models import Report
from triage.services import ai_enabled, triage_report


class Command(BaseCommand):
    help = "Triage open support reports with the AI."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=50)

    def handle(self, *args, limit, **options):
        if not ai_enabled():
            raise CommandError("Set GEMINI_API_KEY or ANTHROPIC_API_KEY to triage reports.")
        pending = (
            Report.objects.exclude(status=Report.StatusChoices.CLOSED)
            .filter(Q(triage__isnull=True) | Q(triage__status="failed"))
            .order_by("created_at")[:limit]
        )
        done = failed = 0
        for report in pending:
            result = triage_report(report)
            if result.status == "done":
                done += 1
            else:
                failed += 1
        self.stdout.write(self.style.SUCCESS(f"Triaged {done} reports, {failed} failed."))
