"""Exercise signed synthetic webhooks against a disposable PGlite ledger."""

import json
import subprocess
import unittest
from pathlib import Path

import test_square_checkout_service as fixtures
import test_square_webhook_http as http


class Replay(unittest.TestCase):
    def query(self, sql, *values):
        print(json.dumps([sql, values]), file=self.db.stdin, flush=True)
        result = json.loads(self.db.stdout.readline())
        self.assertIsInstance(result, list)
        return result

    def rpc(self, name, params):
        self.assertIn(name, {
            "kishin_live_bind_order", "kishin_live_settle",
            "kishin_square_claim_creation", "kishin_square_limited_order",
        })
        args = ",".join(f"{key} => ${i}" for i, key in enumerate(params, 1))
        sql = f"select public.{name}({args}) as result"
        return self.query(sql, *params.values())[0]["result"]

    def lookup(self, path):
        self.assertTrue(path.startswith("kishin_live_checkout_orders?id=eq." + fixtures.REF + "&provider=eq.square"))
        return self.query("select * from public.kishin_live_checkout_orders where id=$1 and provider='square'", fixtures.REF)

    def totals(self, events, credits):
        rows = self.query("select (select count(*)::int from public.kishin_live_credit_events) as events, coalesce(sum(balance),0)::int as credits from public.kishin_live_credit_balances")
        self.assertEqual(rows, [{"events": events, "credits": credits}])

    def test_lost_response(self):
        self.replay_lost_response("apple_pay")

    def test_cash_app_lost_response(self):
        self.replay_lost_response("cash_app")

    def test_card_lost_response(self):
        self.replay_lost_response("card")

    def test_google_pay_lost_response(self):
        self.replay_lost_response("google_pay")

    def replay_lost_response(self, method):
        directory = Path(__file__).resolve().parent / "database-tests"
        with subprocess.Popen(["node", "replay.mjs"], cwd=directory, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True) as self.db:
            self.query("begin")
            self.query("insert into auth.users(id,email) values($1,'qa@example.invalid')", fixtures.UID)
            self.query("set local role service_role")
            flow = fixtures.SquareFlow()
            self.addCleanup(flow.doCleanups)
            flow.setUp()
            if method in ("card", "google_pay"):
                import os
                os.environ[fixtures.provider.WALLET_APPROVALS[method]] = "yes"
                flow.payment["source_type"] = "CARD"
            webhook = http.WebhookHTTP()
            webhook.setUp()
            webhook.ns.update(persona_read=self.lookup, credit_rpc=self.rpc)

            def receive(kind="payment.updated", bad=False):
                body, signature = flow.notification(type=kind)
                headers = {"x-square-hmacsha256-signature": "invalid" if bad else signature}
                return webhook.ns["square_webhook"](webhook.handler(body, **headers))

            def lost(path, *args, **kwargs):
                if path == "/v2/payments":
                    raise TimeoutError()
                return flow.transport(path, *args, **kwargs)

            flow.request.side_effect = lost
            with self.assertRaises(TimeoutError):
                flow.pay(rpc=self.rpc, wallet_method=method)
            self.totals(0, 0)
            self.assertEqual(receive(bad=True)[0], 403)
            flow.request.side_effect = ConnectionError()
            self.assertEqual(receive()[0], 503)
            self.totals(0, 0)
            flow.request.side_effect = flow.transport
            for kind in ("payment.updated", "payment.created", "payment.updated"):
                self.assertEqual(receive(kind), (200, {"status": "reconciled"}))
                self.totals(1, 25)
            self.query("rollback")
            self.totals(0, 0)


if __name__ == "__main__":
    unittest.main()
