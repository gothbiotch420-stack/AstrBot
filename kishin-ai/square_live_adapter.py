"""Server-only Square production transport."""

import json
import os
import re
import urllib.error
import urllib.request
from uuid import UUID

from live_checkout import PACKAGES

BASE = "https://connect.squareup.com"
API_VERSION = "2026-11-18"
PILOT_CREDITS = 25
WALLET_APPROVALS = {
    "apple_pay": "KISHIN_APPLE_PAY_APPROVED",
    "cash_app": "KISHIN_CASH_APP_PAY_APPROVED",
    "card": "KISHIN_CARD_APPROVED",
    "google_pay": "KISHIN_GOOGLE_PAY_APPROVED",
}


def approved_methods():
    """Return only individually approved customer wallet selections.

    Returns:
        List of wallet identifiers with affirmative approval flags.
    """
    return [method for method, flag in WALLET_APPROVALS.items() if os.getenv(flag) == "yes"]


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
        and bool(approved_methods())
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
        or os.getenv("KISHIN_SQUARE_PILOT_METHOD") not in WALLET_APPROVALS
    ):
        return None
    order = os.getenv("KISHIN_SQUARE_PILOT_ORDER_ID", "")
    try:
        return order if str(UUID(order)) == order else None
    except ValueError:
        return None


def definite_decline(code, data):
    """Only trust direct, explicit Square rejections without a payment object."""
    if code not in (400, 402) or not isinstance(data, dict) or data.get("payment") is not None:
        return False
    errors = data.get("errors")
    return isinstance(errors, list) and bool(errors) and all(
        isinstance(error, dict) and error.get("code") in (
            "CARD_DECLINED", "GENERIC_DECLINE", "CVV_FAILURE", "ADDRESS_VERIFICATION_FAILURE",
            "INSUFFICIENT_FUNDS", "CARD_EXPIRED", "CARD_DECLINED_VERIFICATION_REQUIRED",
            "INVALID_EXPIRATION", "INVALID_CARD", "INVALID_CARD_DATA",
        ) for error in errors
    )


def request(path, method="GET", body=None, *, pilot_user_id=None, wallet_method=None):
    """Use only the production payment and location endpoints needed by checkout.

    Args:
        path: Fixed supported API path with a validated identifier.
        method: GET for reconciliation or POST to create a payment.
        body: Server-assembled payment body, never a browser receipt.
        pilot_user_id: Verified customer ID for the private pilot only.
        wallet_method: Selected wallet, required for new payment requests.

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
    commercial = charge and ready()
    if commercial and wallet_method not in approved_methods():
        raise RuntimeError("Square wallet is unavailable")
    if charge and not commercial:
        order = pilot_order(pilot_user_id)
        if (
            not order
            or wallet_method != os.getenv("KISHIN_SQUARE_PILOT_METHOD")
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
    try:
        with urllib.request.urlopen(req, timeout=25) as res:
            result = json.loads(res.read(1000000))
    except urllib.error.HTTPError as exc:
        # Never log URLs, provider response bodies, identifiers or tokens.
        print("Square API", method, path.split("/")[2], exc.code, flush=True)
        if charge and exc.code in (400, 402):
            try:
                rejection = json.loads(exc.read(65536))
            except (ValueError, OSError, AttributeError):
                rejection = None
            if definite_decline(exc.code, rejection):
                return {"declined": True}
        raise
    if not isinstance(result, dict) or result.get("errors"):
        raise RuntimeError("Square payment request was not verified")
    return result


def check_location():
    """Report production location readiness without initiating a transaction."""
    if not configured():
        return "unconfigured"
    ident = os.environ["SQUARE_LIVE_LOCATION_ID"]
    try:
        location = request("/v2/locations/" + ident).get("location")
        if not isinstance(location, dict) or location.get("id") != ident:
            return "location mismatch"
        if location.get("merchant_id") != os.environ["SQUARE_LIVE_MERCHANT_ID"]:
            return "merchant mismatch"
        if location.get("status") != "ACTIVE" or location.get("currency") != "USD":
            return "inactive or incompatible currency"
        if "CREDIT_CARD_PROCESSING" not in (location.get("capabilities") or []):
            return "processing capability missing"
        return "active USD merchant matched"
    except Exception as exc:
        return "unavailable: " + type(exc).__name__
