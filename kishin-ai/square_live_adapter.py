"""Server-only Square production transport. Not connected to public checkout."""

import json
import os
import re
import urllib.request

BASE = "https://connect.squareup.com"
API_VERSION = "2026-11-18"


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
        and all(
            os.getenv(key)
            for key in (
                "SQUARE_LIVE_APPLICATION_ID",
                "SQUARE_LIVE_ACCESS_TOKEN",
                "SQUARE_LIVE_LOCATION_ID",
                "SQUARE_LIVE_MERCHANT_ID",
                "SQUARE_LIVE_WEBHOOK_SIGNATURE_KEY",
                "SQUARE_LIVE_WEBHOOK_URL",
            )
        )
        and not os.getenv("SQUARE_LIVE_APPLICATION_ID", "").startswith("sandbox-")
    )


def request(path, method="GET", body=None):
    """Use only the production payment and location endpoints needed by checkout.

    Args:
        path: Fixed supported API path with a validated identifier.
        method: GET for reconciliation or POST to create a payment.
        body: Server-assembled payment body, never a browser receipt.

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
