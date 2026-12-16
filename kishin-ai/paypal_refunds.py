"""Read-only PayPal refund verification followed by atomic credit reconciliation."""

import os
import re
from urllib.parse import urlsplit

import paypal_live_adapter as provider
from live_checkout import Order, money_cents, verify_capture


def reconcile(row, rpc, expected_refund=None, provider_order_id=None):
    """Verify a completed-refund snapshot before changing any credits.

    Args:
        row: Server-fetched local PayPal order, never browser receipt data.
        rpc: Server-only database RPC callable.
        expected_refund: Notification or owner-selected receipt that must be present.
        provider_order_id: Signed-webhook order ID for a lost local binding.

    Returns:
        Atomic reconciliation result with current balance and refund totals.

    Raises:
        ValueError: Stored order or trusted provider records do not match.
        RuntimeError: Refund snapshot is incomplete and must be retried.
    """
    merchant = os.environ["PAYPAL_LIVE_MERCHANT_ID"]
    ident = row.get("provider_order_id") or provider_order_id
    if (
        row.get("provider") != "paypal"
        or row.get("status") not in ("pending", "verified", "refunded")
        or row.get("policy_version") != "2026-12-11-final-sale"
        or not row.get("policy_accepted_at")
        or row.get("provider_merchant_id") not in (None, merchant)
        or not isinstance(ident, str)
        or not re.fullmatch(r"[A-Z0-9]{1,36}", ident)
        or (provider_order_id is not None and ident != provider_order_id)
        or (
            row.get("provider_order_id") is None
            and (row.get("status") != "pending" or row.get("capture_id") is not None)
        )
    ):
        raise ValueError("Refund order mismatch")
    order = Order(
        ident,
        row["id"],
        row["user_id"],
        row["credits"],
        row["amount_cents"],
        merchant,
    )
    data = provider.request("/v2/checkout/orders/" + order.order_id)
    verified = verify_capture(order, data, allow_refunded=True)
    capture_id = verified["capture_id"]
    if row.get("capture_id") not in (None, capture_id):
        raise ValueError("Refund capture mismatch")
    payments = data["purchase_units"][0]["payments"]
    capture_status = payments["captures"][0]["status"]
    refunds = payments.get("refunds")
    if not isinstance(refunds, list) or not 1 <= len(refunds) <= 100:
        raise RuntimeError("Refund snapshot unavailable")
    seen, completed, cumulative = set(), [], []
    for summary in refunds:
        ident = summary.get("id") if isinstance(summary, dict) else None
        if (
            not isinstance(ident, str)
            or not re.fullmatch(r"[A-Z0-9]{1,36}", ident)
            or ident in seen
        ):
            raise ValueError("Invalid refund snapshot")
        seen.add(ident)
        if summary.get("status") in ("PENDING", "FAILED", "CANCELLED"):
            continue
        if summary.get("status") != "COMPLETED":
            raise ValueError("Unknown refund status")
        receipt = provider.request("/v2/payments/refunds/" + ident)
        if receipt.get("id") != ident or receipt.get("status") != "COMPLETED":
            raise RuntimeError("Refund receipt not completed")
        cents = money_cents(receipt.get("amount"))
        if cents != money_cents(summary.get("amount")):
            raise RuntimeError("Refund snapshot amount changed")
        linked = False
        for link in receipt.get("links", []):
            if link.get("rel") != "up":
                continue
            url = urlsplit(link.get("href", ""))
            if (
                url.scheme == "https"
                and url.hostname in ("api-m.paypal.com", "api.paypal.com")
                and not url.username
                and not url.password
                and url.port in (None, 443)
                and not url.query
                and not url.fragment
                and link.get("method") == "GET"
                and url.path == "/v2/payments/captures/" + capture_id
            ):
                linked = True
        if not linked:
            raise ValueError("Refund receipt capture mismatch")
        # The latest receipt's cumulative total detects missing completed receipts.
        total = receipt.get("seller_payable_breakdown", {}).get("total_refunded_amount")
        if total is not None:
            cumulative.append(money_cents(total))
        completed.append({"refund_id": ident, "amount_cents": cents})
    total = sum(item["amount_cents"] for item in completed)
    if expected_refund and expected_refund not in {
        item["refund_id"] for item in completed
    }:
        raise RuntimeError("Expected completed refund is not in the snapshot")
    if (
        not completed
        or total > order.amount_cents
        or not cumulative
        or max(cumulative) != total
        or (capture_status == "REFUNDED" and total != order.amount_cents)
        or (capture_status == "PARTIALLY_REFUNDED" and total >= order.amount_cents)
        or capture_status not in ("REFUNDED", "PARTIALLY_REFUNDED")
    ):
        raise RuntimeError("Refund snapshot is incomplete")
    if row.get("provider_order_id") is None:
        # No credits are granted by binding. If the following batch fails, the
        # verified binding remains recoverable and no temporary credits escape.
        rpc(
            "kishin_live_bind_order",
            {
                "p_user": row["user_id"],
                "p_request": row["id"],
                "p_provider_order": ident,
            },
        )
    return rpc(
        "kishin_paypal_reconcile_refunds",
        {
            "p_order": order.reference,
            "p_provider_order": order.order_id,
            "p_capture": capture_id,
            "p_refunds": completed,
        },
    )
