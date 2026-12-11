"""Open Stripe invoices for gold cohort installments that are due."""

from django.core.management.base import BaseCommand

from billing.invoices import issue_due_installments


class Command(BaseCommand):
    help = "Issue/open Stripe invoices for due gold installments (semi-automatic path)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force-all-open",
            action="store_true",
            help="Also open future scheduled installments (not only due ones).",
        )

    def handle(self, *args, **options):
        result = issue_due_installments(force_all_open=bool(options.get("force_all_open")))
        self.stdout.write(
            self.style.NOTICE(
                f"stripe_configured={result['stripe_configured']} "
                f"opened={result['opened']} skipped={result['skipped']}"
            )
        )
        for err in result.get("errors") or []:
            self.stdout.write(self.style.ERROR(str(err)))
