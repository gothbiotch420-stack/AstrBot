import unittest
from unittest.mock import patch
from test_live_checkout import O,receipt
import paypal_live_adapter as p
class Adapter(unittest.TestCase):
 def test_no_network_by_default(self):
  with patch.dict(p.os.environ,{},clear=True),patch.object(p.urllib.request,"urlopen") as net:
   with self.assertRaises(RuntimeError):p.request("/v2/checkout/orders")
   net.assert_not_called()
 def test_create_binding(self):
  with patch.object(p,"request",return_value={}) as req:
   p.create_order(O.reference,25)
   args,kw=req.call_args
   self.assertEqual(args[2]["purchase_units"][0]["custom_id"],O.reference)
   self.assertEqual(kw["request_id"],O.reference)
 def test_capture_mismatch_never_captures(self):
  d=receipt();d["status"]="APPROVED";d["purchase_units"][0]["amount"]["value"]="0.01"
  with patch.dict(p.os.environ,{"PAYPAL_LIVE_MERCHANT_ID":O.merchant_id}),patch.object(p,"request",return_value=d) as req:
   with self.assertRaises(ValueError):p.capture_order(O)
   self.assertEqual(req.call_count,1)
 def test_verified_completed_re_fetch(self):
  with patch.dict(p.os.environ,{"PAYPAL_LIVE_MERCHANT_ID":O.merchant_id}),patch.object(p,"request",return_value=receipt()) as req:
   self.assertEqual(p.capture_order(O)["capture_id"],"CAPTURE123")
   self.assertEqual(req.call_count,2)
 def test_webhook_requires_headers_and_verdict(self):
  with patch.object(p,"request") as req:
   self.assertFalse(p.verify_webhook({},{}));req.assert_not_called()
  hdr={k:"fixture" for k in ("paypal-transmission-id","paypal-transmission-time","paypal-cert-url","paypal-auth-algo","paypal-transmission-sig")}
  with patch.object(p,"request",return_value={"verification_status":"FAILURE"}):self.assertFalse(p.verify_webhook({},hdr))
  with patch.object(p,"request",return_value={"verification_status":"SUCCESS"}):self.assertTrue(p.verify_webhook({},hdr))
if __name__=="__main__":unittest.main()
