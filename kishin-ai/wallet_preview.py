import os,json,urllib.request,uuid
from decimal import Decimal
import paypal_preview
def config():
    app=os.getenv("SQUARE_APPLICATION_ID","")
    loc=os.getenv("SQUARE_LOCATION_ID","")
    ready=os.getenv("SQUARE_MODE")=="sandbox" and app.startswith("sandbox-") and bool(loc and os.getenv("SQUARE_ACCESS_TOKEN"))
    return {"square":bool(ready),"application_id":app if ready else "","location_id":loc if ready else "","paypal_client_id":os.getenv("PAYPAL_CLIENT_ID","") if paypal_preview.configured() else ""}
def pay(source,credits,key):
    cfg=config()
    if not cfg["square"]:raise RuntimeError("Square sandbox credentials missing")
    if type(credits) is not int or credits not in paypal_preview.PACKAGES:raise RuntimeError("Invalid package")
    if not isinstance(source,str) or not 1<=len(source)<=4096:raise RuntimeError("Invalid payment token")
    if not isinstance(key,str) or str(uuid.UUID(key))!=key:raise RuntimeError("Invalid request key")
    cents=int(Decimal(paypal_preview.PACKAGES[credits])*100)
    body={"source_id":source,"idempotency_key":key,"amount_money":{"amount":cents,"currency":"USD"},"location_id":cfg["location_id"],"autocomplete":True,"note":"KISHIN AI sandbox test"}
    req=urllib.request.Request("https://connect.squareupsandbox.com/v2/payments",data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+os.environ["SQUARE_ACCESS_TOKEN"],"Content-Type":"application/json","Square-Version":"2025-10-16"},method="POST")
    with urllib.request.urlopen(req,timeout=25) as r:d=json.loads(r.read(1000000))
    p=d["payment"]
    if p.get("status")!="COMPLETED" or p.get("amount_money")!=body["amount_money"] or p.get("location_id")!=cfg["location_id"]:raise RuntimeError("Payment not verified")
    return {"id":p["id"],"credits":credits,"amount":paypal_preview.PACKAGES[credits],"status":"COMPLETED","sandbox":True,"provider":"Square","source_type":p.get("source_type","")}
