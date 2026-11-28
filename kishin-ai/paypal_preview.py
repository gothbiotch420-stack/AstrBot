import os, json, base64, urllib.request, re
from urllib.parse import urlsplit
from decimal import Decimal
import uuid

PACKAGES = {25:"4.99",75:"9.99",200:"19.99",500:"39.99"}
BASE="https://api-m.sandbox.paypal.com"
RETURN="https://kishin-ai.onrender.com/"
def configured():
    return os.environ.get("PAYPAL_MODE")=="sandbox" and bool(os.environ.get("PAYPAL_CLIENT_ID")) and bool(os.environ.get("PAYPAL_CLIENT_SECRET"))
def request(path,method="GET",body=None,token=None,request_id=None):
    if not configured():raise RuntimeError("Sandbox checkout is not configured")
    if token is None:
        auth=base64.b64encode((os.environ["PAYPAL_CLIENT_ID"]+":"+os.environ["PAYPAL_CLIENT_SECRET"]).encode()).decode()
        req=urllib.request.Request(BASE+"/v1/oauth2/token",data=b"grant_type=client_credentials",headers={"Authorization":"Basic "+auth,"Content-Type":"application/x-www-form-urlencoded"},method="POST")
        with urllib.request.urlopen(req,timeout=20) as res:token=json.loads(res.read(1000000))["access_token"]
    headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Prefer":"return=representation"}
    if request_id:headers["PayPal-Request-Id"]=request_id
    req=urllib.request.Request(BASE+path,data=None if body is None else json.dumps(body).encode(),headers=headers,method=method)
    with urllib.request.urlopen(req,timeout=25) as res:return json.loads(res.read(1000000))
def create(credits):
    if type(credits) is not int or credits not in PACKAGES:raise RuntimeError("Invalid credit package")
    ref="kishin-sandbox-"+str(uuid.uuid4())
    data=request("/v2/checkout/orders","POST",{"intent":"CAPTURE","purchase_units":[{"reference_id":str(credits),"custom_id":ref,"description":f"KISHIN AI — {credits} sandbox message credits","amount":{"currency_code":"USD","value":PACKAGES[credits]}}],"payment_source":{"paypal":{"experience_context":{"shipping_preference":"NO_SHIPPING","user_action":"PAY_NOW","return_url":RETURN,"cancel_url":RETURN}}}},request_id=ref)
    for link in data.get("links",[]):
        if link.get("rel") in ("approve","payer-action"):
            url=link["href"];p=urlsplit(url)
            if p.scheme=="https" and p.hostname=="www.sandbox.paypal.com":return {"id":data["id"],"url":url,"credits":credits}
    raise RuntimeError("Sandbox approval link unavailable")
def capture(order):
    if not isinstance(order,str) or not re.fullmatch("[A-Z0-9]{1,36}",order):raise RuntimeError("Invalid sandbox order")
    path="/v2/checkout/orders/"+order
    d=request(path)
    units=d.get("purchase_units",[])
    if len(units)!=1:raise RuntimeError("Unexpected purchase units")
    unit=units[0];credits=int(unit.get("reference_id","0"))
    if credits not in PACKAGES or not unit.get("custom_id","").startswith("kishin-sandbox-") or unit.get("amount")!={"currency_code":"USD","value":PACKAGES[credits]}:raise RuntimeError("Order does not match a sandbox package")
    if d.get("status")=="APPROVED":d=request(path+"/capture","POST",{},request_id="kishin-capture-"+order)
    if d.get("status")!="COMPLETED":raise RuntimeError("Payment not completed")
    caps=d["purchase_units"][0]["payments"]["captures"]
    if len(caps)!=1 or caps[0].get("status")!="COMPLETED" or caps[0]["amount"]["currency_code"]!="USD" or Decimal(caps[0]["amount"]["value"])!=Decimal(PACKAGES[credits]):raise RuntimeError("Capture not verified")
    return {"id":order,"capture":caps[0]["id"],"credits":credits,"amount":PACKAGES[credits],"status":"COMPLETED","sandbox":True}
