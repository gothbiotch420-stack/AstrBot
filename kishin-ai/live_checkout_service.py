"""Gated customer checkout orchestration, independent of HTTP UI.
The caller must use authenticated user identity, never a user ID supplied by a browser.
"""
import os,re
from urllib.parse import urlsplit
from uuid import UUID
from live_checkout import Order,PACKAGES,live_ready
import paypal_live_adapter as provider

def release_ready():
    # Never offer checkout until message fulfillment and webhook reconciliation
    # are tested and explicitly approved in addition to merchant/capacity/policy.
    return live_ready() and os.getenv("KISHIN_LIVE_FULFILLMENT_APPROVED")=="yes" and os.getenv("KISHIN_LIVE_WEBHOOK_RECONCILIATION_APPROVED")=="yes"

def create(uid,request_id,credits,rpc):
    if not release_ready():raise RuntimeError("Live checkout is not available")
    UUID(uid);UUID(request_id)
    if type(credits) is not int or credits not in PACKAGES:raise ValueError("Invalid package")
    row=rpc("kishin_live_reserve_order_with_policy",{"p_user":uid,"p_request":request_id,"p_credits":credits,"p_policy":"2026-12-11-final-sale"})
    if row.get("policy_version")!="2026-12-11-final-sale" or not row.get("policy_accepted_at"):raise RuntimeError("Policy acceptance not recorded")
    if row["user_id"]!=uid or row["credits"]!=credits or row["status"]!="pending":raise ValueError("Order mismatch")
    if row.get("provider_order_id"):
        data=provider.request("/v2/checkout/orders/"+row["provider_order_id"])
    else:
        data=provider.create_order(request_id,credits)
    ident=data.get("id","")
    if not re.fullmatch(r"[A-Z0-9]{1,36}",ident):raise ValueError("Invalid provider order")
    # Bind remotely created order to the authenticated local intent before redirect.
    rpc("kishin_live_bind_order",{"p_user":uid,"p_request":request_id,"p_provider_order":ident})
    for link in data.get("links",[]):
        if link.get("rel") in ("approve","payer-action"):
            url=link.get("href",""); p=urlsplit(url)
            if p.scheme=="https" and p.hostname=="www.paypal.com" and not p.username and not p.password and p.port in (None,443):
                return {"order":request_id,"url":url}
    raise RuntimeError("Provider approval link unavailable")

def capture(uid,request_id,row,rpc):
    if not release_ready():raise RuntimeError("Live checkout is not available")
    UUID(uid);UUID(request_id)
    if row.get("id")!=request_id or row.get("user_id")!=uid or not row.get("provider_order_id") or row.get("status") not in ("pending","verified"):raise ValueError("Order mismatch")
    order=Order(row["provider_order_id"],request_id,uid,row["credits"],row["amount_cents"],os.environ["PAYPAL_LIVE_MERCHANT_ID"])
    result=provider.capture_order(order)
    return rpc("kishin_live_settle",{"p_order":request_id,"p_provider_order":result["order_id"],"p_capture":result["capture_id"],"p_cents":result["amount_cents"],"p_credits":result["credits"]})
