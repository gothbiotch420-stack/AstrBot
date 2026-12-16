"""Verify Square server responses without sending requests or modifying credits.

This module never initiates payments. Browser receipts must never be passed
as trusted evidence. A future integration must fetch payment and location from
Square using the server's production credentials and a stored customer order.
"""

import base64
import hashlib
import hmac
import re
from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID

from live_checkout import PACKAGES


@dataclass(frozen=True)
class SquareOrder:
    reference: str
    user_id: str
    payment_id: str
    credits: int
    amount_cents: int
    location_id: str
    merchant_id: str


def verify_payment(order, payment, location, *, required_status="COMPLETED"):
    """Validate server-fetched payment and location against a stored order.

    Args:
        order: Immutable order bound to an authenticated customer before payment.
        payment: Payment object retrieved from Square by the server.
        location: Location object retrieved from Square by the server.
        required_status: Exact expected status. Only completed payments return
            settlement fields; FAILED and CANCELED return a terminal marker.

    Returns:
        Settlement fields for completion, or a terminal status without credits.

    Raises:
        ValueError: Stored order or provider evidence does not match.
    """
    if required_status not in ("COMPLETED", "FAILED", "CANCELED"):
        raise ValueError("Invalid expected Square status")
    if not isinstance(order, SquareOrder):
        raise ValueError("Invalid stored Square order")
    UUID(order.reference)
    UUID(order.user_id)
    if (
        type(order.credits) is not int
        or type(order.amount_cents) is not int
        or PACKAGES.get(order.credits) != order.amount_cents
    ):
        raise ValueError("Invalid stored package")
    for ident in (order.payment_id, order.location_id, order.merchant_id):
        if not isinstance(ident, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{1,255}", ident
        ):
            raise ValueError("Invalid stored Square identifier")
    if not isinstance(payment, dict) or not isinstance(location, dict):
        raise ValueError("Invalid Square response")
    if (
        location.get("id") != order.location_id
        or location.get("merchant_id") != order.merchant_id
    ):
        raise ValueError("Square merchant mismatch")
    if (
        payment.get("id") != order.payment_id
        or payment.get("reference_id") != order.reference
    ):
        raise ValueError("Square order mismatch")
    if (
        payment.get("location_id") != order.location_id
        or payment.get("status") != required_status
    ):
        raise ValueError("Square payment status or location mismatch")
    if payment.get("source_type") not in ("CARD", "WALLET"):
        raise ValueError("Unverified payment source")
    if payment.get("is_offline_payment") is True:
        raise ValueError("Offline payment not eligible")
    for key in ("amount_money", "total_money"):
        money = payment.get(key)
        if (
            not isinstance(money, dict)
            or money.get("currency") != "USD"
            or type(money.get("amount")) is not int
            or money["amount"] != order.amount_cents
        ):
            raise ValueError("Square amount mismatch")
    if "refunded_money" in payment:
        refund = payment["refunded_money"]
        if (
            not isinstance(refund, dict)
            or refund.get("currency") != "USD"
            or type(refund.get("amount")) is not int
            or refund["amount"] != 0
        ):
            raise ValueError("Square refunded payment not eligible")
    if payment.get("refund_ids"):
        raise ValueError("Square refund requires reconciliation")
    if required_status != "COMPLETED":
        return {"payment_status": required_status.lower()}
    return {
        "provider": "square",
        "reference": order.reference,
        "user_id": order.user_id,
        "capture_id": order.payment_id,
        "amount_cents": order.amount_cents,
        "credits": order.credits,
        "currency": "USD",
    }


def verify_webhook_signature(raw_body, signature, notification_url, signature_key):
    """Check the Square HMAC over the exact registered URL and raw request body.

    Args:
        raw_body: Unmodified request bytes.
        signature: x-square-hmacsha256-signature header value.
        notification_url: Trusted configured URL registered with Square.
        signature_key: Server-only Square webhook signature key.

    Returns:
        Whether the signature matches. This does not authorize ledger settlement.
    """
    if (
        not isinstance(raw_body, bytes)
        or not 0 < len(raw_body) <= 131072
        or not isinstance(signature, str)
        or not signature.isascii()
        or not isinstance(notification_url, str)
        or not isinstance(signature_key, str)
        or not signature_key
    ):
        return False
    try:
        parsed = urlsplit(notification_url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.fragment
        ):
            return False
        expected = base64.b64encode(
            hmac.digest(
                signature_key.encode(),
                notification_url.encode() + raw_body,
                hashlib.sha256,
            )
        ).decode("ascii")
        return hmac.compare_digest(expected, signature)
    except (ValueError, UnicodeError):
        return False


def verify_refund(order, refund_id, refund, payment, location):
    """Verify a completed refund from independently retrieved provider data.

    Args:
        order: Stored customer order.
        refund_id: Requested provider refund identifier.
        refund: Server-fetched refund object.
        payment: Server-fetched original payment object.
        location: Server-fetched location object.

    Returns:
        Bound refund identifier and individual amount for atomic reconciliation.

    Raises:
        ValueError: Refund, payment, location, or stored order is inconsistent.
    """
    if not isinstance(refund_id, str) or not re.fullmatch(
        r"[A-Za-z0-9_-]{1,255}", refund_id
    ):
        raise ValueError("Invalid Square refund identifier")
    if not isinstance(payment, dict) or not isinstance(refund, dict):
        raise ValueError("Invalid Square refund evidence")
    # Validate the original payment binding independently of its refund totals.
    # Keep the original objects unchanged, then check the actual refund fields.
    original = {
        k: v for k, v in payment.items() if k not in ("refunded_money", "refund_ids")
    }
    verify_payment(order, original, location)
    if (
        refund.get("id") != refund_id
        or refund.get("status") != "COMPLETED"
        or refund.get("payment_id") != order.payment_id
        or refund.get("location_id", order.location_id) != order.location_id
        or refund.get("unlinked", False) is not False
    ):
        raise ValueError("Square refund mismatch")
    for money in (refund.get("amount_money"), payment.get("refunded_money")):
        if (
            not isinstance(money, dict)
            or money.get("currency") != "USD"
            or type(money.get("amount")) is not int
            or not 0 < money["amount"] <= order.amount_cents
        ):
            raise ValueError("Square refund amount mismatch")
    if refund["amount_money"]["amount"] > payment["refunded_money"]["amount"]:
        raise ValueError("Square refund exceeds provider total")
    if (
        not isinstance(payment.get("refund_ids"), list)
        or refund_id not in payment["refund_ids"]
    ):
        raise ValueError("Square refund is not linked to payment")
    return {
        "refund_id": refund_id,
        "capture_id": order.payment_id,
        "amount_cents": refund["amount_money"]["amount"],
    }
