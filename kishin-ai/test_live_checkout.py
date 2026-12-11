import unittest,copy
from live_checkout import Order,verify_capture,live_ready
O=Order("ORDER123","11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222",25,499,"MERCHANT123")
def receipt():
 return {"id":O.order_id,"status":"COMPLETED","purchase_units":[{"reference_id":"25","custom_id":O.reference,"payee":{"merchant_id":O.merchant_id},"amount":{"currency_code":"USD","value":"4.99"},"payments":{"captures":[{"id":"CAPTURE123","status":"COMPLETED","final_capture":True,"amount":{"currency_code":"USD","value":"4.99"}}]}}]}
class Check(unittest.TestCase):
 def test_verified(self):
  self.assertEqual(verify_capture(O,receipt())["credits"],25)
 def test_disabled_by_default(self):
  self.assertFalse(live_ready({}))
 def test_gate_requires_all(self):
  env={k:"yes" for k in ("KISHIN_LIVE_CHECKOUT","KISHIN_MERCHANT_APPROVED","KISHIN_CAPACITY_APPROVED","KISHIN_REFUND_POLICY_APPROVED","PAYPAL_LIVE_CLIENT_ID","PAYPAL_LIVE_CLIENT_SECRET","PAYPAL_LIVE_MERCHANT_ID","PAYPAL_LIVE_WEBHOOK_ID")}
  self.assertTrue(live_ready(env))
  for k in env:
   c=env.copy();del c[k];self.assertFalse(live_ready(c))
 def test_reject_tampering(self):
  for path,value in [(("id",),"OTHER"),(("status",),"APPROVED"),(("purchase_units",0,"reference_id"),"75"),(("purchase_units",0,"custom_id"),"other"),(("purchase_units",0,"payee","merchant_id"),"OTHER"),(("purchase_units",0,"amount","value"),"0.01"),(("purchase_units",0,"payments","captures",0,"amount","currency_code"),"EUR"),(("purchase_units",0,"payments","captures",0,"amount","value"),"4.98"),(("purchase_units",0,"payments","captures",0,"status"),"REFUNDED"),(("purchase_units",0,"payments","captures",0,"final_capture"),False)]:
   d=receipt();x=d
   for p in path[:-1]:x=x[p]
   x[path[-1]]=value
   with self.subTest(path=path),self.assertRaises(ValueError):verify_capture(O,d)
if __name__=="__main__":unittest.main()
