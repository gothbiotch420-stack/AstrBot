"""Square checkout orchestration candidate for authenticated server routes.

Production schema support and a tested client integration are required before
release. The caller must supply the identity verified by the authentication API.
"""

import json
import os
import re
from uuid import UUID

import square_live_adapter as provider
from live_checkout import PACKAGES
from square_verification import (
    SquareOrder,
    verify_payment,
    verify_refund,
    verify_webhook_signature,
)

POLICY = "2026-12-11-final-sale"


def reconcile_refunds(order, payment, location, rpc):
    """Verify all completed refunds and reconcile their snapshot atomically.

    Args:
        order: Stored customer/payment binding.
        payment: Independently retrieved Square payment.
        location: Independently retrieved merchant location.
        rpc: Trusted server-only ledger callable.

    Returns:
        Verified current balance and refund marker, without sending money.

    Raises:
        ValueError: Refund IDs, amounts, linkage or provider totals disagree.
    """
    identifiers = payment.get("refund_ids")
    if not isinstance(identifiers, list) or not 1 <= len(identifiers) <= 100:
        raise ValueError("Square refund identifiers missing")
    if any(
        not isinstance(i, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", i)
        for i in identifiers
    ):
        raise ValueError("Invalid Square refund identifier")
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("Duplicate Square refund identifier")
    receipts = []
    for ident in identifiers:
        refund = provider.request("/v2/refunds/" + ident).get("refund")
        if (
            not isinstance(refund, dict)
            or refund.get("id") != ident
            or refund.get("payment_id") != order.payment_id
        ):
            raise ValueError("Square refund mismatch")
        if refund.get("status") in ("PENDING", "FAILED", "REJECTED"):
            continue
        receipts.append(verify_refund(order, ident, refund, payment, location))
    total = payment.get("refunded_money")
    if (
        not receipts
        or not isinstance(total, dict)
        or type(total.get("amount")) is not int
        or total.get("currency") != "USD"
        or sum(r["amount_cents"] for r in receipts) != total["amount"]
    ):
        raise ValueError("Square refund snapshot is incomplete")
    result = rpc(
        "kishin_square_reconcile_refunds",
        {
            "p_order": order.reference,
            "p_payment": order.payment_id,
            "p_refunds": [
                {"refund_id": r["refund_id"], "amount_cents": r["amount_cents"]}
                for r in receipts
            ],
        },
    )
    if (
        not isinstance(result, dict)
        or type(result.get("live_balance")) is not int
        or result["live_balance"] < 0
        or result.get("refund_reconciled") is not True
    ):
        raise ValueError("Refund reconciliation is pending")
    return {"order": order.reference, **result}


def pay(
    uid,
    request_id,
    credits,
    source,
    rpc,
    policy_version,
    policy_ack,
    verification_token=None,
    wallet_method=None,
):
    """Reserve an owned intent before a gated, idempotent Square payment.

    Args:
        uid: Verified signed-in customer ID.
        request_id: Stable UUID reused for retries of this purchase.
        credits: Catalog package size.
        source: Token obtained from Square's payment SDK.
        rpc: Trusted server-only ledger RPC callable.
        policy_version: Version explicitly acknowledged by the buyer.
        policy_ack: Explicit boolean acceptance supplied by the customer.
        verification_token: Optional buyer verification token from Square.
        wallet_method: Customer-selected wallet, subject to independent approval.

    Returns:
        Local order ID and the settled live balance.

    Raises:
        ValueError: Invalid or mismatched order, source, or policy.
        RuntimeError: Sales are paused or payment is not verified.
    """
    commercial = provider.ready()
    pilot = None if commercial else provider.pilot_order(uid)
    if not commercial and pilot is None:
        raise RuntimeError("Square live checkout is unavailable")
    if pilot is not None and (request_id != pilot or credits != provider.PILOT_CREDITS):
        raise ValueError("Use the assigned Square pilot order and 25-credit package")
    allowed = (
        provider.approved_methods()
        if commercial
        else [os.getenv("KISHIN_SQUARE_PILOT_METHOD")]
    )
    if (
        not isinstance(wallet_method, str)
        or wallet_method not in provider.WALLET_APPROVALS
        or wallet_method not in allowed
    ):
        raise RuntimeError("Square wallet is unavailable")
    UUID(uid)
    UUID(request_id)
    if type(credits) is not int or credits not in PACKAGES:
        raise ValueError("Invalid package")
    if policy_ack is not True or policy_version != POLICY:
        raise ValueError("Current final-sale acknowledgment required")
    if (
        not isinstance(source, str)
        or not 1 <= len(source) <= 4096
        or source.strip().upper() in ("CASH", "EXTERNAL")
    ):
        raise ValueError("Invalid payment token")
    if verification_token is not None and (
        not isinstance(verification_token, str)
        or not 1 <= len(verification_token) <= 4096
    ):
        raise ValueError("Invalid buyer verification token")
    merchant = os.environ["SQUARE_LIVE_MERCHANT_ID"]
    location_id = os.environ["SQUARE_LIVE_LOCATION_ID"]
    row = rpc(
        "kishin_square_limited_order",
        {
            "p_user": uid,
            "p_request": request_id,
            "p_credits": credits,
            "p_policy": POLICY,
            "p_location": location_id,
            "p_merchant": merchant,
        },
    )
    if isinstance(row, dict) and row.get("capacity_full") is True:
        return {"order": request_id, "capacity_full": True}
    if (
        not isinstance(row, dict)
        or row.get("id") != request_id
        or row.get("user_id") != uid
        or row.get("provider") != "square"
        or row.get("credits") != credits
        or row.get("amount_cents") != PACKAGES[credits]
        or row.get("status") not in ("pending", "verified")
        or row.get("policy_version") != POLICY
        or not row.get("policy_accepted_at")
        or row.get("provider_location_id") != location_id
        or row.get("provider_merchant_id") != merchant
    ):
        raise ValueError("Stored Square order mismatch")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", location_id):
        raise ValueError("Invalid Square location")
    location = provider.request("/v2/locations/" + location_id).get("location")
    if (
        not isinstance(location, dict)
        or location.get("id") != location_id
        or location.get("merchant_id") != merchant
    ):
        raise ValueError("Square merchant mismatch")
    ident = row.get("provider_order_id")
    if not ident:
        if row["status"] != "pending" or location.get("status") != "ACTIVE":
            raise ValueError("Square order is not payable")
        if (
            rpc(
                "kishin_square_claim_creation", {"p_user": uid, "p_request": request_id}
            )
            is not True
        ):
            raise RuntimeError(
                "Payment was already attempted. Check the existing payment before trying another purchase."
            )
        extra = (
            {"verification_token": verification_token}
            if verification_token is not None
            else {}
        )
        created = provider.request(
            "/v2/payments",
            "POST",
            {
                **extra,
                "source_id": source,
                "idempotency_key": request_id,
                "reference_id": request_id,
                "location_id": location_id,
                "autocomplete": True,
                "amount_money": {"amount": PACKAGES[credits], "currency": "USD"},
            },
            wallet_method=wallet_method,
            **({"pilot_user_id": uid} if pilot is not None else {}),
        )
        if created == {"declined": True}:
            if rpc("kishin_square_declined", {"p_user": uid, "p_request": request_id}) is not True:
                raise RuntimeError("Unable to record Square payment status")
            return {"order": request_id, "payment_status": "failed", "retry_allowed": True}
        payment = created.get("payment")
        ident = payment.get("id") if isinstance(payment, dict) else None
        if not isinstance(ident, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{1,255}", ident
        ):
            raise ValueError("Square payment identifier missing")
        rpc(
            "kishin_live_bind_order",
            {"p_user": uid, "p_request": request_id, "p_provider_order": ident},
        )
    if not isinstance(ident, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", ident):
        raise ValueError("Invalid stored Square payment")
    order = SquareOrder(
        request_id, uid, ident, credits, PACKAGES[credits], location_id, merchant
    )
    payment = provider.request("/v2/payments/" + ident).get("payment")
    if isinstance(payment, dict) and payment.get("refund_ids"):
        return reconcile_refunds(order, payment, location, rpc)
    verified = verify_payment(order, payment, location)
    balance = rpc(
        "kishin_live_settle",
        {
            "p_order": request_id,
            "p_provider_order": ident,
            "p_capture": verified["capture_id"],
            "p_cents": verified["amount_cents"],
            "p_credits": credits,
        },
    )
    return {"order": request_id, "live_balance": balance}


def reconcile(raw_body, signature, lookup, rpc):
    """Reconcile a signed Square notification using independent GET responses.

    Args:
        raw_body: Original notification bytes.
        signature: Signature header from Square.
        lookup: Server-only lookup by local order UUID.
        rpc: Server-only ledger RPC callable.

    Returns:
        Reconciliation status. Never initiates a payment.

    Raises:
        PermissionError: Signature is invalid.
        ValueError: Notification or retrieved order is inconsistent.
    """
    if not verify_webhook_signature(
        raw_body,
        signature,
        os.getenv("SQUARE_LIVE_WEBHOOK_URL", ""),
        os.getenv("SQUARE_LIVE_WEBHOOK_SIGNATURE_KEY", ""),
    ):
        raise PermissionError("Square notification signature invalid")
    event = json.loads(raw_body)
    if not isinstance(event, dict):
        raise ValueError("Invalid Square notification")
    refund_event = event.get("type") in ("refund.created", "refund.updated")
    if event.get("type") not in (
        "payment.created",
        "payment.updated",
        "refund.created",
        "refund.updated",
    ):
        return {"status": "ignored"}
    data = event.get("data", {})
    ident = data.get("id") if isinstance(data, dict) else None
    if not isinstance(ident, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,255}", ident):
        raise ValueError("Invalid Square notification identifier")
    # Square Developer Console sends static examples, not retrievable payments.
    # https://developer.squareup.com/reference/square/payments-api/webhooks/payment.updated
    # Verify the signature above even for these exact sample identities.
    samples = {
        "payment.created": ("13b867cf-db3d-4b1c-90b6-2f32a9d78124", "KkAkhdMsgzn59SM8A89WgKwekxLZY"),
        "payment.updated": ("6a8f5f28-54a1-4eb0-a98a-3111513fd4fc", "hYy9pRFVxpDsO1FB05SunFWUe9JZY"),
        # The console uses the same static refund identity for both event types.
        "refund.created": ("bc316346-6691-4243-88ed-6d651a0d0c47", "KkAkhdMsgzn59SM8A89WgKwekxLZY_ptNBVqHYxt5gAdfcobBe4u1AZsXhoz06KTtuq9Ls24P"),
        "refund.updated": ("bc316346-6691-4243-88ed-6d651a0d0c47", "KkAkhdMsgzn59SM8A89WgKwekxLZY_ptNBVqHYxt5gAdfcobBe4u1AZsXhoz06KTtuq9Ls24P"),
    }
    if (
        event.get("merchant_id") == "6SSW7HV8K2ST5"
        and data.get("type") == ("refund" if refund_event else "payment")
        and samples.get(event["type"]) == (event.get("event_id"), ident)
    ):
        print("Square signed example received:", event["type"], flush=True)
        return {"status": "sample_received"}
    refund, refund_id = None, None
    if refund_event:
        refund_id = ident
        refund = provider.request("/v2/refunds/" + refund_id).get("refund")
        if not isinstance(refund, dict):
            raise ValueError("Square refund missing")
        if refund.get("id") != refund_id:
            raise ValueError("Square refund mismatch")
        if refund.get("status") != "COMPLETED":
            return {"status": "refund_not_completed"}
        ident = refund.get("payment_id")
        if not isinstance(ident, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{1,255}", ident
        ):
            raise ValueError("Invalid Square payment")
    payment = provider.request("/v2/payments/" + ident).get("payment")
    if not isinstance(payment, dict):
        raise ValueError("Square payment missing")
    reference = payment.get("reference_id")
    if not isinstance(reference, str):
        raise ValueError("Square reference missing")
    UUID(reference)
    rows = lookup(reference)
    if not rows:
        raise RuntimeError("Square local order unavailable; notification must retry")
    if len(rows) != 1:
        raise ValueError("Ambiguous Square order")
    row = rows[0]
    if (
        row.get("provider") != "square"
        or row.get("id") != reference
        or row.get("status") not in ("pending", "verified", "refunded")
        or row.get("policy_version") != POLICY
        or not row.get("policy_accepted_at")
        or row.get("provider_order_id") not in (None, ident)
        or event.get("merchant_id") != row.get("provider_merchant_id")
    ):
        raise ValueError("Square order mismatch")
    if row["status"] == "refunded" and not refund_event:
        return {"status": "already_refunded"}
    location_id = row.get("provider_location_id")
    if not isinstance(location_id, str) or not re.fullmatch(
        r"[A-Za-z0-9_-]{1,255}", location_id
    ):
        raise ValueError("Invalid stored Square location")
    location = provider.request("/v2/locations/" + location_id).get("location")
    order = SquareOrder(
        reference,
        row["user_id"],
        ident,
        row["credits"],
        row["amount_cents"],
        location_id,
        row["provider_merchant_id"],
    )
    if refund_event:
        verify_refund(order, refund_id, refund, payment, location)
        reconcile_refunds(order, payment, location, rpc)
        return {"status": "refund_reconciled"}
    if payment.get("refund_ids"):
        reconcile_refunds(order, payment, location, rpc)
        return {"status": "refund_reconciled"}
    terminal = payment.get("status") in ("FAILED", "CANCELED")
    if terminal and row["status"] != "pending":
        raise ValueError("Square terminal status conflicts with settled order")
    verified = verify_payment(
        order,
        payment,
        location,
        required_status=payment["status"] if terminal else "COMPLETED",
    )
    if row.get("provider_order_id") is None:
        rpc(
            "kishin_live_bind_order",
            {
                "p_user": order.user_id,
                "p_request": reference,
                "p_provider_order": ident,
            },
        )
    if terminal:
        recorded = rpc(
            "kishin_close_unpaid_order",
            {
                "p_order": reference,
                "p_provider_order": ident,
                "p_terminal": "square_" + verified["payment_status"],
            },
        )
        if (
            not isinstance(recorded, dict)
            or recorded.get("order") != reference
            or recorded.get("closed_unpaid") is not True
        ):
            raise RuntimeError("Unpaid payment confirmation is pending")
        return {"status": "payment_" + verified["payment_status"]}
    rpc(
        "kishin_live_settle",
        {
            "p_order": reference,
            "p_provider_order": ident,
            "p_capture": verified["capture_id"],
            "p_cents": verified["amount_cents"],
            "p_credits": verified["credits"],
        },
    )
    return {"status": "reconciled"}


def recover(uid, request_id, row, rpc):
    """Check an already bound payment while new sales are paused.

    Args:
        uid: Verified signed-in customer ID.
        request_id: Local purchase UUID.
        row: Server-fetched order scoped to uid.
        rpc: Trusted server-only ledger callable.

    Returns:
        Reconciled live balance or a verified terminal status permitting retry.
        Never initiates a payment or cancels a provider authorization.

    Raises:
        ValueError: Order ownership, policy, or provider evidence is inconsistent.
        RuntimeError: No provider payment ID is available to verify the outcome.
    """
    UUID(uid)
    UUID(request_id)
    if (
        not isinstance(row, dict)
        or row.get("id") != request_id
        or row.get("user_id") != uid
        or row.get("provider") != "square"
        or row.get("status") not in ("pending", "verified", "refunded")
        or row.get("policy_version") != POLICY
        or not row.get("policy_accepted_at")
    ):
        raise ValueError("Square recovery order mismatch")
    ident, location_id = row.get("provider_order_id"), row.get("provider_location_id")
    if ident is None and row.get("unpaid_terminal_status") == "square_declined":
        return {"order": request_id, "payment_status": "failed", "retry_allowed": True}
    if ident is None:
        raise RuntimeError(
            "Payment outcome is not yet known. Check again later before making another purchase."
        )
    for value in (ident, location_id):
        if not isinstance(value, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{1,255}", value
        ):
            raise ValueError("Invalid stored Square identifier")
    order = SquareOrder(
        request_id,
        uid,
        ident,
        row["credits"],
        row["amount_cents"],
        location_id,
        row["provider_merchant_id"],
    )
    location = provider.request("/v2/locations/" + location_id).get("location")
    payment = provider.request("/v2/payments/" + ident).get("payment")
    if isinstance(payment, dict) and payment.get("refund_ids"):
        return reconcile_refunds(order, payment, location, rpc)
    if isinstance(payment, dict) and payment.get("status") in ("FAILED", "CANCELED"):
        if row["status"] != "pending":
            raise ValueError("Square terminal status conflicts with settled order")
        terminal = verify_payment(
            order, payment, location, required_status=payment["status"]
        )
        recorded = rpc(
            "kishin_close_unpaid_order",
            {
                "p_order": request_id,
                "p_provider_order": ident,
                "p_terminal": "square_" + terminal["payment_status"],
            },
        )
        if (
            not isinstance(recorded, dict)
            or recorded.get("order") != request_id
            or recorded.get("closed_unpaid") is not True
        ):
            raise RuntimeError("Unpaid payment confirmation is pending")
        return {"order": request_id, **terminal, "retry_allowed": True}
    verified = verify_payment(order, payment, location)
    balance = rpc(
        "kishin_live_settle",
        {
            "p_order": request_id,
            "p_provider_order": ident,
            "p_capture": verified["capture_id"],
            "p_cents": verified["amount_cents"],
            "p_credits": verified["credits"],
        },
    )
    return {"order": request_id, "live_balance": balance}
