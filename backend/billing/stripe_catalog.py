"""
Stripe product/price catalog for Maram gold billing (semi-automatic invoices).

Lookup keys are stable so `sync_stripe_catalog` is idempotent across Test/Live.
Never commit secret keys; store price IDs in env after sync.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from django.conf import settings


LOOKUP_GOLD_INSTALLMENT = "maram_gold_installment_330"
LOOKUP_GOLD_FULL = "maram_gold_full_990"


@dataclass(frozen=True)
class CatalogItem:
    lookup_key: str
    product_name: str
    product_name_ar: str
    description: str
    amount_sar: Decimal
    metadata: dict[str, str]


def _amount_sar(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def sar_to_minor_units(amount_sar: Decimal | str | int | float) -> int:
    """Stripe expects the smallest currency unit (halalas for SAR)."""
    return int((_amount_sar(amount_sar) * 100).to_integral_value(rounding=ROUND_HALF_UP))


def gold_installment_amount() -> Decimal:
    raw = getattr(settings, "PLAN_PRICE_GOLD_INSTALLMENT", None) or "330"
    return _amount_sar(raw)


def gold_full_amount() -> Decimal:
    prices = getattr(settings, "SUBSCRIPTION_PRICES", {}) or {}
    return _amount_sar(prices.get("gold", "990"))


def catalog_items() -> list[CatalogItem]:
    installment = gold_installment_amount()
    full = gold_full_amount()
    return [
        CatalogItem(
            lookup_key=LOOKUP_GOLD_INSTALLMENT,
            product_name="Maram Gold installment",
            product_name_ar="قسط الباقة الذهبية",
            description=(
                f"One installment ({installment} SAR) of the Maram Gold plan. "
                "Cohort schedule: after free trial, then 1 Mar, then 1 Apr."
            ),
            amount_sar=installment,
            metadata={
                "maram_plan": "gold",
                "maram_kind": "installment",
                "maram_lookup": LOOKUP_GOLD_INSTALLMENT,
            },
        ),
        CatalogItem(
            lookup_key=LOOKUP_GOLD_FULL,
            product_name="Maram Gold full",
            product_name_ar="الباقة الذهبية — سداد كامل",
            description=f"Full Maram Gold plan ({full} SAR) paid once.",
            amount_sar=full,
            metadata={
                "maram_plan": "gold",
                "maram_kind": "full",
                "maram_lookup": LOOKUP_GOLD_FULL,
            },
        ),
    ]


def stripe_configured() -> bool:
    key = (getattr(settings, "STRIPE_SECRET_KEY", "") or "").strip()
    return bool(key)


def get_stripe_client():
    import stripe

    key = (getattr(settings, "STRIPE_SECRET_KEY", "") or "").strip()
    if not key:
        raise RuntimeError(
            "STRIPE_SECRET_KEY is empty. Add a Test key (sk_test_…) to backend/.env"
        )
    stripe.api_key = key
    return stripe


def create_invoice_item_with_price(
    stripe,
    *,
    customer_id: str,
    price_id: str,
    metadata: dict,
    quantity: int = 1,
):
    """
    Attach a catalog Price to a customer invoice.

    Stripe API 2025-03-31 and later reject InvoiceItem `price`.
    The current field is `pricing.price`.
    """
    return stripe.InvoiceItem.create(
        customer=customer_id,
        pricing={"price": price_id},
        quantity=quantity,
        metadata=metadata,
    )


def _find_price_by_lookup(stripe, lookup_key: str):
    # Prefer Price lookup_key (Stripe API).
    try:
        found = stripe.Price.list(lookup_keys=[lookup_key], limit=1, active=True)
        if found.data:
            return found.data[0]
    except Exception:
        pass
    # Fallback: search products by metadata then match amount.
    return None


def _env_product_id(item: CatalogItem) -> str:
    if item.lookup_key == LOOKUP_GOLD_INSTALLMENT:
        return (getattr(settings, "STRIPE_PRODUCT_GOLD_INSTALLMENT", "") or "").strip()
    if item.lookup_key == LOOKUP_GOLD_FULL:
        return (getattr(settings, "STRIPE_PRODUCT_GOLD_FULL", "") or "").strip()
    return ""


def _find_product_by_metadata(stripe, lookup_key: str) -> Any | None:
    # Avoid Product.search (not enabled on every account); page active products.
    starting_after = None
    for _ in range(5):
        kwargs = {"active": True, "limit": 100}
        if starting_after:
            kwargs["starting_after"] = starting_after
        page = stripe.Product.list(**kwargs)
        for product in page.data:
            meta = product.get("metadata") or {}
            if meta.get("maram_lookup") == lookup_key:
                return product
        if not page.has_more or not page.data:
            break
        starting_after = page.data[-1].id
    return None


def _ensure_product(stripe, item: CatalogItem) -> Any:
    product = None
    env_id = _env_product_id(item)
    if env_id:
        try:
            product = stripe.Product.retrieve(env_id)
        except Exception:
            product = None
    if product is None:
        product = _find_product_by_metadata(stripe, item.lookup_key)

    payload = {
        "name": item.product_name,
        "description": item.description,
        "metadata": {**item.metadata, "name_ar": item.product_name_ar},
        "active": True,
    }
    if product:
        return stripe.Product.modify(product.id, **payload)
    return stripe.Product.create(**payload)


def _ensure_price(stripe, product_id: str, item: CatalogItem) -> Any:
    currency = (getattr(settings, "SUBSCRIPTION_CURRENCY", "SAR") or "SAR").lower()
    unit_amount = sar_to_minor_units(item.amount_sar)

    existing = _find_price_by_lookup(stripe, item.lookup_key)
    if existing:
        # lookup_key is unique; keep existing price (Stripe prices are immutable).
        return existing

    # Also reuse an active price on the product with same amount+currency+one_time.
    listed = stripe.Price.list(product=product_id, active=True, limit=20)
    for price in listed.data:
        if (
            price.get("currency") == currency
            and price.get("unit_amount") == unit_amount
            and price.get("type") == "one_time"
        ):
            # Attach lookup_key if free.
            if not price.get("lookup_key"):
                try:
                    return stripe.Price.modify(price.id, lookup_key=item.lookup_key)
                except Exception:
                    return price
            if price.get("lookup_key") == item.lookup_key:
                return price

    return stripe.Price.create(
        product=product_id,
        currency=currency,
        unit_amount=unit_amount,
        lookup_key=item.lookup_key,
        transfer_lookup_key=True,
        metadata=item.metadata,
    )


def sync_catalog(*, dry_run: bool = False) -> dict[str, Any]:
    """
    Create/update Gold installment (330 SAR) and Gold full (990 SAR) in Stripe.
    Returns a dict of lookup_key → {product_id, price_id, amount_sar, mode}.
    """
    items = catalog_items()
    result = {
        "mode": "dry_run" if dry_run else "live_api",
        "currency": (getattr(settings, "SUBSCRIPTION_CURRENCY", "SAR") or "SAR").upper(),
        "items": {},
        "env_suggestions": {},
    }

    if dry_run or not stripe_configured():
        for item in items:
            result["items"][item.lookup_key] = {
                "product_name": item.product_name,
                "amount_sar": str(item.amount_sar),
                "unit_amount": sar_to_minor_units(item.amount_sar),
                "product_id": None,
                "price_id": None,
                "status": "skipped_no_key" if not stripe_configured() else "dry_run",
            }
        if not stripe_configured():
            result["error"] = "STRIPE_SECRET_KEY missing — nothing was sent to Stripe."
        return result

    stripe = get_stripe_client()
    for item in items:
        product = _ensure_product(stripe, item)
        price = _ensure_price(stripe, product.id, item)
        result["items"][item.lookup_key] = {
            "product_name": item.product_name,
            "amount_sar": str(item.amount_sar),
            "unit_amount": sar_to_minor_units(item.amount_sar),
            "product_id": product.id,
            "price_id": price.id,
            "status": "ok",
        }

    inst = result["items"].get(LOOKUP_GOLD_INSTALLMENT) or {}
    full = result["items"].get(LOOKUP_GOLD_FULL) or {}
    result["env_suggestions"] = {
        "STRIPE_PRICE_GOLD_INSTALLMENT": inst.get("price_id") or "",
        "STRIPE_PRICE_GOLD_FULL": full.get("price_id") or "",
        "STRIPE_PRODUCT_GOLD_INSTALLMENT": inst.get("product_id") or "",
        "STRIPE_PRODUCT_GOLD_FULL": full.get("product_id") or "",
    }
    return result


def public_gold_billing_info() -> dict[str, Any]:
    """Public fields for /api/subscription/plans/ (no secrets)."""
    return {
        "installment_amount": str(gold_installment_amount()),
        "installment_count": 3,
        "full_amount": str(gold_full_amount()),
        "installment_2_due": getattr(settings, "GOLD_INSTALLMENT_2_DUE", "2027-03-01"),
        "installment_3_due": getattr(settings, "GOLD_INSTALLMENT_3_DUE", "2027-04-01"),
        "collection_mode": "semi_automatic_invoices",
        "stripe_configured": stripe_configured(),
        "price_ids_configured": bool(
            (getattr(settings, "STRIPE_PRICE_GOLD_INSTALLMENT", "") or "").strip()
            and (getattr(settings, "STRIPE_PRICE_GOLD_FULL", "") or "").strip()
        ),
    }
