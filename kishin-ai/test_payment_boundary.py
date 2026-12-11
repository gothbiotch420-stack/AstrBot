"""Payment boundary checks. Mock all provider calls; never use real credentials."""
from unittest.mock import patch
import unittest
import paypal_preview as pp
import wallet_preview as sq

def completed(amount="4.99", currency="USD", status="COMPLETED"):
    return {
        "status": "COMPLETED",
        "purchase_units": [{
            "reference_id": "25", "custom_id": "kishin-sandbox-test",
            "amount": {"currency_code": "USD", "value": "4.99"},
            "payments": {"captures": [{"status": status, "id": "CAPTURETEST",
                "amount": {"currency_code": currency, "value": amount}}]}
        }]
    }

class PayPalBoundary(unittest.TestCase):
    @patch.object(pp, "request", return_value=None)
    def test_invalid_order_id_avoids_provider(self, req):
        with self.assertRaises(RuntimeError):
            pp.capture("../orders")
        req.assert_not_called()

    @patch.object(pp, "request", return_value=completed())
    def test_verified_capture(self, req):
        result = pp.capture("ORDERTEST")
        self.assertEqual((result["credits"], result["amount"], result["capture"]), (25, "4.99", "CAPTURETEST"))

    def test_wrong_currency_amount_or_status_rejected(self):
        for payload in (completed("0.01"), completed(currency="EUR"), completed(status="PENDING")):
            with self.subTest(payload=payload), patch.object(pp, "request", return_value=payload):
                with self.assertRaises(RuntimeError):
                    pp.capture("ORDERTEST")

    def test_unowned_sandbox_reference_rejected(self):
        payload = completed()
        payload["purchase_units"][0]["custom_id"] = "unrelated-transaction"
        with patch.object(pp, "request", return_value=payload):
            with self.assertRaises(RuntimeError):
                pp.capture("ORDERTEST")

    def test_live_config_does_not_enable_sandbox(self):
        with patch.dict(pp.os.environ, {"PAYPAL_MODE": "live", "PAYPAL_CLIENT_ID": "test", "PAYPAL_CLIENT_SECRET": "test"}, clear=True):
            self.assertFalse(pp.configured())

class SquareBoundary(unittest.TestCase):
    def test_live_config_does_not_enable_sandbox(self):
        with patch.dict(sq.os.environ, {"SQUARE_MODE": "production", "SQUARE_APPLICATION_ID": "sandbox-test", "SQUARE_LOCATION_ID": "test", "SQUARE_ACCESS_TOKEN": "test"}, clear=True):
            self.assertFalse(sq.config()["square"])

    def test_reject_invalid_pack_before_network(self):
        with patch.object(sq, "config", return_value={"square": True}), patch.object(sq.urllib.request, "urlopen") as req:
            with self.assertRaises(RuntimeError):
                sq.pay("fake", 1, "bad-key")
            req.assert_not_called()

if __name__ == "__main__":
    unittest.main()
