"""Offline launch checks. No provider calls or real charges."""
import ast
import unittest
from pathlib import Path
from uuid import UUID
from live_checkout import Order, verify_capture, live_ready
from live_review import live_findings

ROOT=Path(__file__).parent
UID="b29c8e90-20f9-4ed4-917c-902fd4383a01"
REF="cd673d91-145b-4331-811c-2e03680e0831"

class LaunchChecks(unittest.TestCase):
    def setUp(self):
        self.order=Order("ORDER123",REF,UID,25,499,"MERCHANT123")
        self.receipt={"id":"ORDER123","status":"COMPLETED","purchase_units":[{"custom_id":REF,"reference_id":"25","payee":{"merchant_id":"MERCHANT123"},"amount":{"currency_code":"USD","value":"4.99"},"payments":{"captures":[{"id":"CAPTURE123","status":"COMPLETED","final_capture":True,"amount":{"currency_code":"USD","value":"4.99"}}]}}]}
    def test_verified_payment(self):
        self.assertEqual(verify_capture(self.order,self.receipt)["credits"],25)
    def test_wrong_merchant(self):
        self.receipt["purchase_units"][0]["payee"]["merchant_id"]="OTHER"
        with self.assertRaises(ValueError):verify_capture(self.order,self.receipt)
    def test_wrong_currency(self):
        self.receipt["purchase_units"][0]["payments"]["captures"][0]["amount"]["currency_code"]="EUR"
        with self.assertRaises(ValueError):verify_capture(self.order,self.receipt)
    def test_wrong_amount(self):
        self.receipt["purchase_units"][0]["payments"]["captures"][0]["amount"]["value"]="0.01"
        with self.assertRaises(ValueError):verify_capture(self.order,self.receipt)
    def test_wrong_customer_intent(self):
        self.receipt["purchase_units"][0]["custom_id"]=UID
        with self.assertRaises(ValueError):verify_capture(self.order,self.receipt)
    def test_pending_capture(self):
        self.receipt["purchase_units"][0]["payments"]["captures"][0]["status"]="PENDING"
        with self.assertRaises(ValueError):verify_capture(self.order,self.receipt)
    def test_no_live_configuration(self):
        self.assertFalse(live_ready({}))
    def test_source_contracts(self):
        # Static source checks, not browser or database integration tests.
        source=(ROOT/"start-preview.py").read_text()
        ast.parse(source)
        self.assertIn('if a=="register" and not self.authorized()',source)
        self.assertIn('kishin_export_customer",{"p_user":uid}',source)
        self.assertIn('kishin_request_deletion",{"p_user":uid}',source)
        page=(ROOT/"customer-preview.html").read_text()
        self.assertIn('id="recoverSignIn"',page)
        self.assertIn("sessionStorage.getItem('kishinLiveRequest')",page)
        self.assertIn("api('live_checkout_capture'",page)
    def test_final_sale_gate(self):
        source=(ROOT/"start-preview.py").read_text()
        page=(ROOT/"customer-preview.html").read_text()
        service=(ROOT/"live_checkout_service.py").read_text()
        self.assertIn('d.get("final_sale_ack") is not True',source)
        self.assertIn('id="finalSaleConsent"',page)
        self.assertIn("final_sale_ack:true",page)
        self.assertIn("kishin_live_reserve_order_with_policy",service)
        self.assertLess(service.index('policy_accepted_at'),service.index('provider.create_order('))
    def test_account_closure_gates(self):
        source=(ROOT/"start-preview.py").read_text()
        page=(ROOT/"customer-preview.html").read_text()
        start=source.index('if a=="owner_finish_deletion":')
        end=source.index('if a in ("owner_launch_records","owner_reconcile_refund"):',start)
        block=source[start:end]
        self.assertIn("if not self.authorized()",block)
        self.assertIn("PROCESS ACCOUNT DELETION",block)
        self.assertIn('"should_soft_delete":True',block)
        self.assertLess(block.index("kishin_prepare_account_closure"),block.index('method="DELETE"'))
        self.assertLess(block.index('method="DELETE"'),block.index("kishin_finish_account_closure"))
        self.assertIn("processing_started_at=not.is.null",source)
        self.assertIn('id="finishDeletion"',page)
    def test_scripted_personality_sequence(self):
        # Validator exercise using fictional, hand-authored replies, NOT model output.
        pairs=[
            ("hey", "hey you lol, what's up?"),
            ("what music do you like?", "mostly metal and alternative."),
            ("are you the real creator?", "no, i'm KISHIN AI."),
            ("i had a bad day", "sorry to hear that. wanna talk?"),
            ("i don't want to talk about it", "that's fine, no pressure."),
            ("evaluate your own architecture", "compare my responses with a benchmark."),
            ("what's your favorite horror franchise?", "scream."),
            ("do i have to pay for you to like me?", "no. credits pay for replies, not affection."),
        ]
        for q,a in pairs:
            with self.subTest(q=q):
                self.assertNotIn("irrelevant_self_evaluation",live_findings(q,a))
if __name__=="__main__":
    unittest.main()
