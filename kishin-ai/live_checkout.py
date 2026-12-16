"""PayPal live payment verification boundary. Not wired to public checkout.
Only server-fetched provider results may enter this module. Never trust browser receipts.
"""

import os
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from uuid import UUID

PACKAGES = {25: 499, 75: 999, 200: 1999, 500: 3999}
ID = re.compile(r"[A-Z0-9]{1,36}")


@dataclass(frozen=True)
class Order:
    order_id: str
    reference: str
    user_id: str
    credits: int
    amount_cents: int
    merchant_id: str


def live_ready(env=None):
    e = os.environ if env is None else env
    return (
        e.get("KISHIN_LIVE_CHECKOUT") == "yes"
        and e.get("KISHIN_MERCHANT_APPROVED") == "yes"
        and e.get("KISHIN_CAPACITY_APPROVED") == "yes"
        and e.get("KISHIN_REFUND_POLICY_APPROVED") == "yes"
        and all(
            e.get(k)
            for k in (
                "PAYPAL_LIVE_CLIENT_ID",
                "PAYPAL_LIVE_CLIENT_SECRET",
                "PAYPAL_LIVE_MERCHANT_ID",
                "PAYPAL_LIVE_WEBHOOK_ID",
            )
        )
    )


def money_cents(money):
    if not isinstance(money, dict) or money.get("currency_code") != "USD":
        raise ValueError("Currency mismatch")
    try:
        raw = money["value"]
        if not isinstance(raw, str) or not re.fullmatch(
            r"[0-9]{1,12}(?:[.][0-9]{1,2})?", raw
        ):
            raise ValueError("Invalid USD amount")
        value = Decimal(raw) * 100
        if not value.is_finite() or value != value.to_integral_value() or value <= 0:
            raise ValueError("Invalid amount")
        return int(value)
    except (KeyError, InvalidOperation, TypeError, OverflowError):
        raise ValueError("Invalid amount")


def verify_capture(order, provider_order, *, allow_refunded=False):
    """Verify a trusted order GET against a stored customer purchase.

    Args:
        order: Authenticated, locally stored purchase metadata.
        provider_order: Server-fetched PayPal order response.
        allow_refunded: Permit refund states only for atomic refund reconciliation.

    Returns:
        Verified capture identity and fixed package amounts.

    Raises:
        ValueError: Customer, seller, amount or payment state does not match.
    """
    if (
        not isinstance(order, Order)
        or not ID.fullmatch(order.order_id)
        or not order.merchant_id
    ):
        raise ValueError("Invalid stored order")
    UUID(order.user_id)
    UUID(order.reference)
    if (
        type(order.credits) is not int
        or PACKAGES.get(order.credits) != order.amount_cents
    ):
        raise ValueError("Invalid stored package")
    if (
        provider_order.get("id") != order.order_id
        or provider_order.get("status") != "COMPLETED"
    ):
        raise ValueError("Order not completed")
    units = provider_order.get("purchase_units")
    if not isinstance(units, list) or len(units) != 1:
        raise ValueError("Unexpected purchase units")
    unit = units[0]
    if unit.get("custom_id") != order.reference or unit.get("reference_id") != str(
        order.credits
    ):
        raise ValueError("Order reference mismatch")
    if unit.get("payee", {}).get("merchant_id") != order.merchant_id:
        raise ValueError("Merchant mismatch")
    if money_cents(unit.get("amount")) != order.amount_cents:
        raise ValueError("Order amount mismatch")
    captures = unit.get("payments", {}).get("captures", [])
    if not isinstance(captures, list) or len(captures) != 1:
        raise ValueError("Unexpected captures")
    cap = captures[0]
    if (
        cap.get("status")
        not in (
            ("COMPLETED", "PARTIALLY_REFUNDED", "REFUNDED")
            if allow_refunded
            else ("COMPLETED",)
        )
        or cap.get("final_capture") is not True
        or not isinstance(cap.get("id"), str)
        or not ID.fullmatch(cap["id"])
    ):
        raise ValueError("Capture not completed")
    if money_cents(cap.get("amount")) != order.amount_cents:
        raise ValueError("Capture amount mismatch")
    return {
        "provider": "paypal",
        "order_id": order.order_id,
        "capture_id": cap["id"],
        "reference": order.reference,
        "user_id": order.user_id,
        "currency": "USD",
        "amount_cents": order.amount_cents,
        "credits": order.credits,
    }
