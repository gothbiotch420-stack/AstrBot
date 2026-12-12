import unittest
from unittest.mock import patch
from test_live_checkout import O
import paypal_live_adapter as p
def payload():
 return {"id":"REFUND123","status":"COMPLETED","amount":{"currency_code":"USD","value":"4.99"},"links":[{"rel":"up","href":"https://api.paypal.com/v2/payments/captures/CAPTURE123"}]}
class Refund(unittest.TestCase):
 def test_verified(self):
  with patch.object(p,"request",return_value=payload()):self.assertEqual(p.verify_full_refund(O,"REFUND123","CAPTURE123")["amount_cents"],499)
 def test_wrong_capture(self):
  with patch.object(p,"request",return_value=payload()),self.assertRaises(ValueError):p.verify_full_refund(O,"REFUND123","OTHER")
 def test_partial_or_pending_rejected(self):
  for d in [{**payload(),"status":"PENDING"},{**payload(),"amount":{"currency_code":"USD","value":"1.00"}}]:
   with patch.object(p,"request",return_value=d),self.assertRaises(ValueError):p.verify_full_refund(O,"REFUND123","CAPTURE123")
if __name__=="__main__":unittest.main()
