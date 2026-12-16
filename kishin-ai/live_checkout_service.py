"""Gated customer checkout orchestration, independent of HTTP UI.
The caller must use authenticated user identity, never a user ID supplied by a browser.
"""

import os
import re
from urllib.parse import urlsplit
from uuid import UUID

import paypal_live_adapter as provider
from live_checkout import PACKAGES, Order, live_ready


def release_ready():
    # Never offer checkout until message fulfillment and webhook reconciliation
    # are tested and explicitly approved in addition to merchant/capacity/policy.
    return (
        live_ready()
        and os.getenv("KISHIN_LIVE_FULFILLMENT_APPROVED") == "yes"
        and os.getenv("KISHIN_LIVE_WEBHOOK_RECONCILIATION_APPROVED") == "yes"
    )


def create(uid, request_id, credits, rpc, funding_source="paypal"):
    """Reserve an authenticated purchase before requesting provider approval.

    Args:
        uid: Authenticated customer UUID.
        request_id: Stable purchase-intent UUID used for retries.
        credits: Fixed catalog package size.
        rpc: Server-only database RPC callable.
        funding_source: PayPal or separately approved Venmo selection.

    Returns:
        Local order UUID and verified provider approval URL.

    Raises:
        ValueError: Package, stored intent or provider identity does not match.
        RuntimeError: Release gates, policy or approval link are unavailable.
    """
    if not release_ready():
        raise RuntimeError("Live checkout is not available")
    UUID(uid)
    UUID(request_id)
    if type(credits) is not int or credits not in PACKAGES:
        raise ValueError("Invalid package")
    if funding_source not in ("paypal", "venmo"):
        raise ValueError("Invalid payment method")
    if funding_source == "venmo" and os.getenv("KISHIN_VENMO_APPROVED") != "yes":
        raise RuntimeError("Venmo is not available")
    merchant = os.environ["PAYPAL_LIVE_MERCHANT_ID"]
    row = rpc(
        "kishin_paypal_reserve_order",
        {
            "p_user": uid,
            "p_request": request_id,
            "p_credits": credits,
            "p_policy": "2026-12-11-final-sale",
            "p_merchant": merchant,
            "p_funding": funding_source,
        },
    )
    if row.get("policy_version") != "2026-12-11-final-sale" or not row.get(
        "policy_accepted_at"
    ):
        raise RuntimeError("Policy acceptance not recorded")
    if (
        row.get("id") != request_id
        or row.get("provider") != "paypal"
        or row["user_id"] != uid
        or row["credits"] != credits
        or row.get("amount_cents") != PACKAGES[credits]
        or row["status"] != "pending"
        or row.get("provider_merchant_id") != merchant
        or row.get("paypal_funding_source") != funding_source
    ):
        raise ValueError("Order mismatch")
    if row.get("provider_order_id"):
        stored_id = row["provider_order_id"]
        if not isinstance(stored_id, str) or not re.fullmatch(
            r"[A-Z0-9]{1,36}", stored_id
        ):
            raise ValueError("Invalid provider order")
        data = provider.request("/v2/checkout/orders/" + stored_id)
        if data.get("id") != stored_id:
            raise ValueError("Provider order mismatch")
    else:
        if (
            rpc(
                "kishin_paypal_claim_creation", {"p_user": uid, "p_request": request_id}
            )
            is not True
        ):
            raise RuntimeError(
                "Payment creation was already attempted. Check the existing payment before trying another purchase."
            )
        data = provider.create_order(request_id, credits, funding_source)
    ident = data.get("id", "")
    if not re.fullmatch(r"[A-Z0-9]{1,36}", ident):
        raise ValueError("Invalid provider order")
    # Bind remotely created order to the authenticated local intent before redirect.
    rpc(
        "kishin_live_bind_order",
        {"p_user": uid, "p_request": request_id, "p_provider_order": ident},
    )
    for link in data.get("links", []):
        if link.get("rel") in ("approve", "payer-action"):
            url = link.get("href", "")
            p = urlsplit(url)
            if (
                p.scheme == "https"
                and p.hostname == "www.paypal.com"
                and not p.username
                and not p.password
                and p.port in (None, 443)
            ):
                return {"order": request_id, "url": url}
    raise RuntimeError("Provider approval link unavailable")


def resume(uid, request_id, row, rpc, allow_approval=False):
    """Inspect an existing purchase without creating or capturing a payment.

    Args:
        uid: Authenticated customer UUID.
        request_id: Existing local purchase-intent UUID.
        row: Server-fetched order belonging to this customer.
        rpc: Server-only reconciliation callable for completed payments.
        allow_approval: Whether current release and account gates permit approval.

    Returns:
        Bound order identity and approval, completion, paused or terminal state.

    Raises:
        ValueError: Stored or provider purchase identity does not match.
        RuntimeError: Outcome or approval link cannot be verified.
    """
    from live_checkout import money_cents

    UUID(uid)
    UUID(request_id)
    merchant = os.environ["PAYPAL_LIVE_MERCHANT_ID"]
    if (
        row.get("id") != request_id
        or row.get("user_id") != uid
        or row.get("provider") != "paypal"
        or row.get("status") not in ("pending", "verified", "refunded")
        or row.get("policy_version") != "2026-12-11-final-sale"
        or not row.get("policy_accepted_at")
        or row.get("provider_merchant_id") not in (None, merchant)
        or type(row.get("credits")) is not int
        or PACKAGES.get(row["credits"]) != row.get("amount_cents")
    ):
        raise ValueError("Order mismatch")
    ident = row.get("provider_order_id")
    if ident is None:
        # Absence of a binding does not establish absence of a remote payment.
        return {"order": request_id, "state": "unresolved"}
    if not isinstance(ident, str) or not re.fullmatch(r"[A-Z0-9]{1,36}", ident):
        raise ValueError("Invalid provider order")
    data = provider.request("/v2/checkout/orders/" + ident)
    if data.get("id") != ident:
        raise ValueError("Provider order mismatch")
    units = data.get("purchase_units")
    if not isinstance(units, list) or len(units) != 1:
        raise ValueError("Unexpected purchase units")
    unit = units[0]
    if (
        unit.get("custom_id") != request_id
        or unit.get("reference_id") != str(row["credits"])
        or unit.get("payee", {}).get("merchant_id") != merchant
        or money_cents(unit.get("amount")) != row["amount_cents"]
    ):
        raise ValueError("Provider purchase mismatch")
    state = data.get("status")
    payments = unit.get("payments", {})
    if state == "COMPLETED" or payments.get("captures") or payments.get("refunds"):
        balance = capture(uid, request_id, row, rpc, allow_new_capture=False)
        return {"order": request_id, "state": "completed", "live_balance": balance}
    if (
        row["status"] != "pending"
        or row.get("capture_id")
        or payments.get("authorizations")
    ):
        raise ValueError("Stored payment state conflicts with provider")
    if state == "VOIDED":
        recorded = rpc(
            "kishin_close_unpaid_order",
            {
                "p_order": request_id,
                "p_provider_order": ident,
                "p_terminal": "paypal_voided",
            },
        )
        if (
            not isinstance(recorded, dict)
            or recorded.get("order") != request_id
            or recorded.get("closed_unpaid") is not True
        ):
            raise RuntimeError("Unpaid payment confirmation is pending")
        return {"order": request_id, "state": "voided", "safe_to_retry": True}
    if data.get("intent") != "CAPTURE":
        raise ValueError("Unexpected payment intent")
    if state not in ("CREATED", "SAVED", "APPROVED", "PAYER_ACTION_REQUIRED"):
        raise RuntimeError("Payment outcome cannot be verified")
    funding = row.get("paypal_funding_source")
    available = (
        allow_approval
        and release_ready()
        and (
            funding == "paypal"
            or (funding == "venmo" and os.getenv("KISHIN_VENMO_APPROVED") == "yes")
        )
    )
    if not available:
        return {"order": request_id, "state": "paused"}
    if state == "APPROVED":
        return {"order": request_id, "state": "approved"}
    for link in data.get("links", []):
        if link.get("rel") not in ("approve", "payer-action"):
            continue
        url = urlsplit(link.get("href", ""))
        if (
            url.scheme == "https"
            and url.hostname == "www.paypal.com"
            and not url.username
            and not url.password
            and url.port in (None, 443)
        ):
            return {"order": request_id, "state": "approval", "url": url.geturl()}
    raise RuntimeError("Payment approval link unavailable")


def capture(uid, request_id, row, rpc, allow_new_capture=True):
    from live_checkout import verify_capture

    UUID(uid)
    UUID(request_id)
    if (
        row.get("id") != request_id
        or row.get("user_id") != uid
        or row.get("provider") != "paypal"
        or not re.fullmatch(r"[A-Z0-9]{1,36}", row.get("provider_order_id") or "")
        or row.get("status") not in ("pending", "verified", "refunded")
    ):
        raise ValueError("Order mismatch")
    if row.get("policy_version") != "2026-12-11-final-sale" or not row.get(
        "policy_accepted_at"
    ):
        raise ValueError("Policy acceptance missing")
    order = Order(
        row["provider_order_id"],
        request_id,
        uid,
        row["credits"],
        row["amount_cents"],
        os.environ["PAYPAL_LIVE_MERCHANT_ID"],
    )
    data = provider.request("/v2/checkout/orders/" + order.order_id)
    units = data.get("purchase_units")
    payments = (
        units[0].get("payments", {})
        if isinstance(units, list) and len(units) == 1
        else {}
    )
    if (
        row["status"] == "refunded"
        or payments.get("refunds")
        or any(
            c.get("status") in ("PARTIALLY_REFUNDED", "REFUNDED")
            for c in payments.get("captures", [])
        )
    ):
        from paypal_refunds import reconcile

        return reconcile(row, rpc)["live_balance"]
    if (
        allow_new_capture
        and release_ready()
        and row["status"] == "pending"
        and (
            row.get("paypal_funding_source") != "venmo"
            or os.getenv("KISHIN_VENMO_APPROVED") == "yes"
        )
    ):
        result = provider.capture_order(order)
    else:
        # Pausing sales must not strand a completed payment. A GET can verify
        # an existing capture but cannot initiate a new charge.
        if data.get("status") != "COMPLETED":
            raise RuntimeError(
                "Payment not completed; new payment capture is unavailable"
            )
        result = verify_capture(order, data)
    return rpc(
        "kishin_live_settle",
        {
            "p_order": request_id,
            "p_provider_order": result["order_id"],
            "p_capture": result["capture_id"],
            "p_cents": result["amount_cents"],
            "p_credits": result["credits"],
        },
    )


def _webhook_order(order_id, lookup, lookup_reference):
    """Find a stored intent when a signed callback arrives after a lost binding.

    Args:
        order_id: Validated provider order identifier from the verified callback.
        lookup: Server-only lookup by provider order ID.
        lookup_reference: Optional server lookup by independently fetched local UUID.

    Returns:
        Local row and optional cached provider order; no database mutation.

    Raises:
        ValueError: Provider reference or stored binding is inconsistent.
        RuntimeError: Local intent is missing or ambiguous and delivery must retry.
    """
    rows = lookup(order_id)
    data = None
    if not rows and lookup_reference is not None:
        data = provider.request("/v2/checkout/orders/" + order_id)
        units = data.get("purchase_units")
        if data.get("id") != order_id or not isinstance(units, list) or len(units) != 1:
            raise ValueError("Provider order mismatch")
        reference = units[0].get("custom_id")
        if not isinstance(reference, str):
            raise ValueError("Provider local reference missing")
        UUID(reference)
        rows = lookup_reference(reference)
        if rows and any(row.get("id") != reference for row in rows):
            raise ValueError("Local reference mismatch")
    if not rows or len(rows) != 1:
        raise RuntimeError(
            "PayPal local order unavailable or ambiguous; notification must retry"
        )
    row = rows[0]
    if row.get("provider") != "paypal" or row.get("provider_order_id") not in (
        None,
        order_id,
    ):
        raise ValueError("Order mismatch")
    if row.get("provider_order_id") is None and (
        row.get("status") != "pending"
        or row.get("capture_id") is not None
        or data is None
    ):
        raise ValueError("Unbound order is not recoverable")
    return row, data


def reconcile_capture_event(event, headers, lookup, rpc, lookup_reference=None):
    """Reconcile a signed payment/refund without initiating a provider mutation.

    Args:
        event: Parsed provider notification, requiring signature verification.
        headers: Original verification headers.
        lookup: Server lookup by provider order ID.
        rpc: Server-only credit and binding operations.
        lookup_reference: Optional lookup by the local UUID from a trusted order GET.

    Returns:
        Reconciled, refunded or ignored status.

    Raises:
        PermissionError: Notification signature is invalid.
        ValueError: Provider or stored purchase evidence does not match.
        RuntimeError: Local state is unavailable and delivery must retry.
    """
    from live_checkout import verify_capture

    if not isinstance(event, dict) or not provider.verify_webhook(event, headers):
        raise PermissionError("Webhook signature invalid")
    if event.get("event_type") == "PAYMENT.CAPTURE.REFUNDED":
        from paypal_refunds import reconcile

        resource = event.get("resource", {})
        refund_id = resource.get("id") if isinstance(resource, dict) else None
        if not isinstance(refund_id, str) or not re.fullmatch(
            r"[A-Z0-9]{1,36}", refund_id
        ):
            raise ValueError("Invalid refund identifier")
        # Parse only the fixed provider capture path. Never follow event URLs.
        capture_ids = set()
        for link in resource.get("links", []):
            if link.get("rel") != "up":
                continue
            url = urlsplit(link.get("href", ""))
            match = re.fullmatch(r"/v2/payments/captures/([A-Z0-9]{1,36})", url.path)
            if (
                match
                and url.scheme == "https"
                and url.hostname in ("api-m.paypal.com", "api.paypal.com")
                and not url.username
                and not url.password
                and url.port in (None, 443)
                and not url.query
                and not url.fragment
                and link.get("method") == "GET"
            ):
                capture_ids.add(match[1])
        if len(capture_ids) != 1:
            raise ValueError("Invalid refund capture link")
        capture_id = capture_ids.pop()
        captured = provider.request("/v2/payments/captures/" + capture_id)
        order_id = (
            captured.get("supplementary_data", {})
            .get("related_ids", {})
            .get("order_id")
        )
        if (
            captured.get("id") != capture_id
            or not isinstance(order_id, str)
            or not re.fullmatch(r"[A-Z0-9]{1,36}", order_id)
        ):
            raise ValueError("Refund order identity unavailable")
        row, _ = _webhook_order(order_id, lookup, lookup_reference)
        if row.get("capture_id") not in (
            None,
            capture_id,
        ):
            raise ValueError("Refund order mismatch")
        result = reconcile(
            row, rpc, expected_refund=refund_id, provider_order_id=order_id
        )
        return {"status": "refund_reconciled", **result}
    if event.get("event_type") != "PAYMENT.CAPTURE.COMPLETED":
        return {"status": "ignored"}
    resource = event.get("resource", {})
    if not isinstance(resource, dict):
        raise ValueError("Invalid capture event")
    related = resource.get("supplementary_data", {}).get("related_ids", {})
    order_id = related.get("order_id", "")
    capture_id = resource.get("id", "")
    if (
        not isinstance(order_id, str)
        or not isinstance(capture_id, str)
        or not re.fullmatch(r"[A-Z0-9]{1,36}", order_id)
        or not re.fullmatch(r"[A-Z0-9]{1,36}", capture_id)
    ):
        raise ValueError("Invalid provider identifiers")
    row, data = _webhook_order(order_id, lookup, lookup_reference)
    if row.get("status") == "refunded":
        return {"status": "already_refunded"}
    if (
        row.get("status") not in ("pending", "verified")
        or row.get("policy_version") != "2026-12-11-final-sale"
        or not row.get("policy_accepted_at")
    ):
        raise ValueError("Order not eligible")
    order = Order(
        order_id,
        row["id"],
        row["user_id"],
        row["credits"],
        row["amount_cents"],
        os.environ["PAYPAL_LIVE_MERCHANT_ID"],
    )
    if data is None:
        data = provider.request("/v2/checkout/orders/" + order_id)
    # A delayed completion notification must never restore refunded credits.
    units = data.get("purchase_units")
    payments = (
        units[0].get("payments", {})
        if isinstance(units, list) and len(units) == 1
        else {}
    )
    if payments.get("refunds") or any(
        c.get("status") in ("PARTIALLY_REFUNDED", "REFUNDED")
        for c in payments.get("captures", [])
    ):
        from paypal_refunds import reconcile

        result = reconcile(row, rpc, provider_order_id=order_id)
        return {"status": "refund_reconciled", **result}
    verified = verify_capture(order, data)
    if verified["capture_id"] != capture_id:
        raise ValueError("Capture event mismatch")
    if row.get("provider_merchant_id") not in (None, order.merchant_id):
        raise ValueError("Stored merchant mismatch")
    if row.get("provider_order_id") is None:
        rpc(
            "kishin_live_bind_order",
            {
                "p_user": row["user_id"],
                "p_request": row["id"],
                "p_provider_order": order_id,
            },
        )
    rpc(
        "kishin_live_settle",
        {
            "p_order": order.reference,
            "p_provider_order": order_id,
            "p_capture": verified["capture_id"],
            "p_cents": verified["amount_cents"],
            "p_credits": verified["credits"],
        },
    )
    return {"status": "reconciled"}
