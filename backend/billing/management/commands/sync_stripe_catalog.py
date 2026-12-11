"""
Create/update Stripe catalog for Gold billing (Test or Live depending on key).

Usage:
  python manage.py sync_stripe_catalog
  python manage.py sync_stripe_catalog --dry-run

Then copy printed STRIPE_PRICE_* / STRIPE_PRODUCT_* into backend/.env (never commit).
"""

from django.core.management.base import BaseCommand

from billing.stripe_catalog import sync_catalog


class Command(BaseCommand):
    help = "Sync Maram Gold Stripe products/prices (330 SAR installment + 990 SAR full)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Print what would be created without calling Stripe.",
        )

    def handle(self, *args, **options):
        dry_run = bool(options.get("dry_run"))
        result = sync_catalog(dry_run=dry_run)

        self.stdout.write(self.style.NOTICE(f"mode={result.get('mode')} currency={result.get('currency')}"))
        if result.get("error"):
            self.stdout.write(self.style.ERROR(result["error"]))

        for lookup, row in (result.get("items") or {}).items():
            self.stdout.write(
                f"- {lookup}: amount={row.get('amount_sar')} SAR "
                f"unit_amount={row.get('unit_amount')} "
                f"product={row.get('product_id') or '—'} "
                f"price={row.get('price_id') or '—'} "
                f"[{row.get('status')}]"
            )

        suggestions = result.get("env_suggestions") or {}
        if any(suggestions.values()):
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("Add these to backend/.env (do not commit):"))
            for key, value in suggestions.items():
                if value:
                    self.stdout.write(f"{key}={value}")
        elif dry_run or result.get("error"):
            self.stdout.write("")
            self.stdout.write(
                "After adding STRIPE_SECRET_KEY=sk_test_… run again without --dry-run."
            )
