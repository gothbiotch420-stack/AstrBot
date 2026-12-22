"""Server-only Square production transport. Not connected to public checkout."""

import json
import os
import re
import urllib.request
from uuid import UUID

from live_checkout import PACKAGES

BASE = "https://connect.squareup.com"
API_VERSION = "2026-11-18"
PILOT_CREDITS = 25


def ready():
    """Return whether explicit release approvals and production credentials exist."""
    return (
        all(
            os.getenv(key) == "yes"
            for key in (
                "KISHIN_LIVE_CHECKOUT",
                "KISHIN_SQUARE_APPROVED",
                "KISHIN_CAPACITY_APPROVED",
                "KISHIN_REFUND_POLICY_APPROVED",
                "KISHIN_LIVE_FULFILLMENT_APPROVED",
                "KISHIN_LIVE_WEBHOOK_RECONCILIATION_APPROVED",
            )
        )
        and configured()
    )


def configured():
    """Return whether the production Square integration has its required settings."""
    return all(
        os.getenv(key)
        for key in (
            "SQUARE_LIVE_APPLICATION_ID",
            "SQUARE_LIVE_ACCESS_TOKEN",
            "SQUARE_LIVE_LOCATION_ID",
            "SQUARE_LIVE_MERCHANT_ID",
            "SQUARE_LIVE_WEBHOOK_SIGNATURE_KEY",
            "SQUARE_LIVE_WEBHOOK_URL",
        )
    ) and not os.getenv("SQUARE_LIVE_APPLICATION_ID", "").startswith("sandbox-")


def pilot_order(uid):
    """Return the single authorized order for a verified pilot account.

    Args:
        uid: Customer ID from a verified server session.

    Returns:
        The configured order UUID or None when pilot checkout is unavailable.
    """
    if (
        not uid
        or uid != os.getenv("KISHIN_SQUARE_PILOT_USER_ID")
        or os.getenv("KISHIN_SQUARE_PILOT") != "yes"
        or os.getenv("KISHIN_LIVE_CHECKOUT") == "yes"
        or not configured()
    ):
        return None
    order = os.getenv("KISHIN_SQUARE_PILOT_ORDER_ID", "")
    try:
        return order if str(UUID(order)) == order else None
    except ValueError:
        return None


def request(path, method="GET", body=None, *, pilot_user_id=None):
    """Use only the production payment and location endpoints needed by checkout.

    Args:
        path: Fixed supported API path with a validated identifier.
        method: GET for reconciliation or POST to create a payment.
        body: Server-assembled payment body, never a browser receipt.
        pilot_user_id: Verified customer ID for the private pilot only.

    Returns:
        Parsed Square response.

    Raises:
        ValueError: Endpoint or response shape is invalid.
        RuntimeError: Credentials or release approvals are missing.
    """
    read_only = method == "GET" and re.fullmatch(
        r"/v2/(?:payments|locations|refunds)/[A-Za-z0-9_-]{1,255}", path
    )
    charge = method == "POST" and path == "/v2/payments"
    if not (read_only or charge):
        raise ValueError("Unsupported Square endpoint")
    if not os.getenv("SQUARE_LIVE_ACCESS_TOKEN"):
        raise RuntimeError("Square production credentials missing")
    if charge and not ready():
        order = pilot_order(pilot_user_id)
        if (
            not order
            or not isinstance(body, dict)
            or body.get("idempotency_key") != order
            or body.get("reference_id") != order
            or body.get("location_id") != os.getenv("SQUARE_LIVE_LOCATION_ID")
            or body.get("amount_money")
            != {"amount": PACKAGES[PILOT_CREDITS], "currency": "USD"}
        ):
            raise RuntimeError("Square live checkout is unavailable")
    req = urllib.request.Request(
        BASE + path,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + os.environ["SQUARE_LIVE_ACCESS_TOKEN"],
            "Content-Type": "application/json",
            "Square-Version": API_VERSION,
        },
        method=method,
    )
    with urllib.request.urlopen(req, timeout=25) as res:
        result = json.loads(res.read(1000000))
    if not isinstance(result, dict) or result.get("errors"):
        raise RuntimeError("Square payment request was not verified")
    return result
