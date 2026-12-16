"""Server-only PayPal REST transport. Not exposed by the preview HTTP server."""

import base64
import json
import os
import re
import urllib.request
from uuid import NAMESPACE_URL, UUID, uuid5

from live_checkout import PACKAGES, Order, live_ready, verify_capture

BASE = "https://api-m.paypal.com"


def request(path, method="GET", body=None, request_id=None):
    # Read-only reconciliation and signature verification remain available when new sales are paused.
    read_only = method == "GET" or (
        method == "POST" and path == "/v1/notifications/verify-webhook-signature"
    )
    if read_only:
        if not all(
            os.environ.get(k)
            for k in (
                "PAYPAL_LIVE_CLIENT_ID",
                "PAYPAL_LIVE_CLIENT_SECRET",
                "PAYPAL_LIVE_MERCHANT_ID",
                "PAYPAL_LIVE_WEBHOOK_ID",
            )
        ):
            raise RuntimeError("Live reconciliation credentials missing")
    elif not live_ready():
        raise RuntimeError("Live checkout gates are not satisfied")
    if not re.fullmatch(
        r"/(?:v2/checkout/orders(?:/[A-Z0-9]{1,36}(?:/capture)?)?|v1/notifications/verify-webhook-signature|v2/payments/(?:refunds|captures)/[A-Z0-9]{1,36})",
        path,
    ):
        raise ValueError("Unsupported provider endpoint")
    if "/v2/payments/" in path and method != "GET":
        raise ValueError("Payment reconciliation is read-only")
    auth = base64.b64encode(
        (
            os.environ["PAYPAL_LIVE_CLIENT_ID"]
            + ":"
            + os.environ["PAYPAL_LIVE_CLIENT_SECRET"]
        ).encode()
    ).decode()
    token_req = urllib.request.Request(
        BASE + "/v1/oauth2/token",
        data=b"grant_type=client_credentials",
        headers={
            "Authorization": "Basic " + auth,
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    with urllib.request.urlopen(token_req, timeout=20) as res:
        token = json.loads(res.read(1000000))["access_token"]
    headers = {
        "Authorization": "Bearer " + token,
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    if request_id:
        headers["PayPal-Request-Id"] = request_id
    req = urllib.request.Request(
        BASE + path,
        data=None if body is None else json.dumps(body).encode(),
        headers=headers,
        method=method,
    )
    with urllib.request.urlopen(req, timeout=25) as res:
        return json.loads(res.read(1000000))


def create_order(reference, credits, funding_source="paypal"):
    """Create a one-time order for a previously stored customer intent.

    Args:
        reference: Authenticated local purchase-intent UUID.
        credits: Fixed catalog package size.
        funding_source: PayPal or separately approved Venmo selection.

    Returns:
        Provider order response, requiring verification before capture.

    Raises:
        ValueError: Intent, package, funding or merchant is invalid.
        RuntimeError: Provider configuration or release gates are unavailable.
    """
    UUID(reference)
    if type(credits) is not int or credits not in PACKAGES:
        raise ValueError("Invalid package")
    if funding_source not in ("paypal", "venmo"):
        raise ValueError("Invalid payment method")
    if funding_source == "venmo" and os.getenv("KISHIN_VENMO_APPROVED") != "yes":
        raise RuntimeError("Venmo is not available")
    merchant = os.getenv("PAYPAL_LIVE_MERCHANT_ID", "")
    if not re.fullmatch(r"[A-Za-z0-9]{1,128}", merchant):
        raise ValueError("Invalid merchant")
    cents = PACKAGES[credits]
    return request(
        "/v2/checkout/orders",
        "POST",
        {
            "intent": "CAPTURE",
            "purchase_units": [
                {
                    "reference_id": str(credits),
                    "custom_id": reference,
                    "payee": {"merchant_id": merchant},
                    "amount": {
                        "currency_code": "USD",
                        "value": f"{cents // 100}.{cents % 100:02d}",
                    },
                }
            ],
            "payment_source": {
                funding_source: {
                    "experience_context": {
                        "shipping_preference": "NO_SHIPPING",
                        "user_action": "PAY_NOW",
                        "return_url": "https://kishin-ai.onrender.com/",
                        "cancel_url": "https://kishin-ai.onrender.com/",
                    }
                }
            },
        },
        request_id=reference,
    )


def capture_order(order):
    if not isinstance(order, Order) or not re.fullmatch(
        r"[A-Z0-9]{1,36}", order.order_id
    ):
        raise ValueError("Invalid stored order")
    UUID(order.reference)
    UUID(order.user_id)
    if (
        type(order.credits) is not int
        or PACKAGES.get(order.credits) != order.amount_cents
    ):
        raise ValueError("Invalid stored package")
    if order.merchant_id != os.environ.get("PAYPAL_LIVE_MERCHANT_ID"):
        raise ValueError("Merchant mismatch")
    path = "/v2/checkout/orders/" + order.order_id
    d = request(path)
    if d.get("status") == "APPROVED":
        # Validate binding and amount before requesting any capture. Final verification
        # below independently re-fetches the completed provider order.
        from live_checkout import money_cents

        units = d.get("purchase_units", [])
        if (
            d.get("id") != order.order_id
            or len(units) != 1
            or units[0].get("custom_id") != order.reference
            or units[0].get("reference_id") != str(order.credits)
            or units[0].get("payee", {}).get("merchant_id") != order.merchant_id
            or money_cents(units[0].get("amount")) != order.amount_cents
            or PACKAGES.get(order.credits) != order.amount_cents
        ):
            raise ValueError("Approved order mismatch")
        request(
            path + "/capture",
            "POST",
            {},
            request_id=str(
                uuid5(NAMESPACE_URL, "kishin-paypal-capture:" + order.reference)
            ),
        )
    return verify_capture(order, request(path))


def verify_webhook(event, headers):
    """Returns a verdict only. Never settle from event data; re-fetch the provider order."""
    h = {str(k).lower(): v for k, v in headers.items()}
    needed = {
        "transmission_id": "paypal-transmission-id",
        "transmission_time": "paypal-transmission-time",
        "cert_url": "paypal-cert-url",
        "auth_algo": "paypal-auth-algo",
        "transmission_sig": "paypal-transmission-sig",
    }
    if any(not h.get(k) for k in needed.values()):
        return False
    payload = {name: h[key] for name, key in needed.items()}
    payload.update(
        webhook_id=os.environ.get("PAYPAL_LIVE_WEBHOOK_ID", ""), webhook_event=event
    )
    return (
        request("/v1/notifications/verify-webhook-signature", "POST", payload).get(
            "verification_status"
        )
        == "SUCCESS"
    )


def verify_full_refund(order, refund_id, capture_id):
    """Validate a server-fetched completed refund; never initiate a refund."""
    from live_checkout import money_cents

    if not re.fullmatch(r"[A-Z0-9]{1,36}", refund_id) or not re.fullmatch(
        r"[A-Z0-9]{1,36}", capture_id
    ):
        raise ValueError("Invalid refund identifiers")
    d = request("/v2/payments/refunds/" + refund_id)
    if (
        d.get("id") != refund_id
        or d.get("status") != "COMPLETED"
        or money_cents(d.get("amount")) != order.amount_cents
    ):
        raise ValueError("Refund not verified")
    from urllib.parse import urlsplit

    expected = "/v2/payments/captures/" + capture_id
    if not any(
        link.get("rel") == "up"
        and urlsplit(link.get("href", "")).scheme == "https"
        and urlsplit(link.get("href", "")).hostname
        in ("api-m.paypal.com", "api.paypal.com")
        and urlsplit(link.get("href", "")).path == expected
        for link in d.get("links", [])
    ):
        raise ValueError("Refund capture mismatch")
    return {
        "refund_id": refund_id,
        "capture_id": capture_id,
        "amount_cents": order.amount_cents,
    }
