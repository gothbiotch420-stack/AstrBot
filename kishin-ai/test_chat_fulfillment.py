"""Exercise customer chat delivery with mocked provider and storage boundaries."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import test_customer_authorization as authorization

UID = authorization.UID


class ChatFulfillment(unittest.TestCase):
    def setUp(self):
        self.api = authorization.Authorization()
        self.api.setUp()
        self.generate = self.api.ns["generate"]
        self.generated = Mock(return_value="here's a strange hypothetical for you.")
        self.api.ns.update(
            {
                "generate": self.generated,
                "moderation": Mock(
                    return_value={
                        "account": False,
                        "global": False,
                        "conversation": False,
                    }
                ),
                "calls": [],
                "effective_model_budget": Mock(return_value={"remaining": 18}),
            }
        )
        self.saved_reply = None
        self.preview_balance = 3
        self.live_balance = 0
        self.memory_enabled = False
        self.history = []
        self.conversation_visible = True
        self.sb_paths = []
        self.api.sb.side_effect = self.sb
        self.api.rpc.side_effect = self.rpc
        self.api.ns["persona_read"].side_effect = lambda query: (
            [{"balance": self.live_balance}]
            if query.startswith("kishin_live_credit_balances?")
            else []
        )

    def sb(self, path, *args, **kwargs):
        self.sb_paths.append(path)
        if path == "/auth/v1/user":
            return {"id": UID, "email_confirmed_at": "fixture"}
        if path.startswith("/rest/v1/customer_profiles?"):
            return [{"memory_enabled": self.memory_enabled}]
        if path.startswith("/rest/v1/conversations?"):
            return [{"id": UID}] if self.conversation_visible else []
        if path.startswith("/rest/v1/chat_messages?"):
            return self.history
        if path.startswith("/rest/v1/customer_memories?"):
            return [{"content": "fixture preference: silver crescent moon"}]
        raise AssertionError("Unexpected storage request")

    def rpc(self, action, body):
        if action == "kishin_get_chat_reply":
            return self.saved_reply
        if action == "kishin_trial":
            return self.preview_balance
        if action in ("kishin_store_reply", "kishin_live_store_reply"):
            return {"id": UID, "reply": body["p_reply"], "balance": 2}
        raise AssertionError("Unexpected credit mutation")

    def call(self, message="distract me with a weird hypothetical", **fields):
        return self.api.call(
            "chat", token="fixture", message=message, request_id=UID, **fields
        )

    def assert_no_spend(self):
        self.assertFalse(
            any(
                call.args[0] in ("kishin_store_reply", "kishin_live_store_reply")
                for call in self.api.rpc.call_args_list
            )
        )

    def test_retry_returns_existing_reply_even_when_capacity_is_full(self):
        self.saved_reply = {"id": UID, "reply": "Previously saved reply"}
        self.api.ns["effective_model_budget"].side_effect = AssertionError("Capacity check on replay")
        status, data = self.call()
        self.assertEqual((status, data), (200, self.saved_reply))
        self.api.rpc.assert_called_once_with(
            "kishin_get_chat_reply",
            {"p_user": UID, "p_conversation": None, "p_request": UID, "p_message": "distract me with a weird hypothetical"},
        )
        self.generated.assert_not_called()
        self.assert_no_spend()

    def test_retry_with_unavailable_reply_blocks_new_debit(self):
        self.saved_reply = {"unavailable": True}
        self.assertEqual(self.call()[0], 409)
        self.generated.assert_not_called()
        self.assert_no_spend()

    def test_ai_pause_allows_replaying_only_an_existing_reply(self):
        for pause in ("global", "conversation"):
            with self.subTest(pause=pause):
                flags = dict.fromkeys(("account", "global", "conversation"), False)
                flags[pause] = True
                self.api.ns["moderation"].return_value = flags
                self.saved_reply = {"id": UID, "reply": "Previously saved reply"}
                self.assertEqual(self.call(id=UID), (200, self.saved_reply))
                self.saved_reply = None
                self.assertEqual(self.call(id=UID)[0], 503)
        self.generated.assert_not_called()
        self.api.ns["effective_model_budget"].assert_not_called()
        self.assert_no_spend()

    def test_account_suspension_blocks_replaying_a_saved_reply(self):
        self.api.ns["moderation"].return_value = {
            "account": True, "global": False, "conversation": False,
        }
        self.saved_reply = {"id": UID, "reply": "Previously saved reply"}
        self.assertEqual(self.call(id=UID)[0], 403)
        self.api.rpc.assert_not_called()
        self.generated.assert_not_called()

    def test_exhausted_capacity_does_not_generate_or_spend(self):
        for wait, hint in (
            (0, "try again later"),
            (30, "about a minute"),
            (61, "about 2 minutes"),
            (3600, "about 1 hour"),
        ):
            with self.subTest(wait=wait):
                self.api.ns["effective_model_budget"].return_value = {
                    "remaining": 0,
                    "seconds_until_slot": wait,
                }
                status, data = self.call()
                self.assertEqual(status, 503)
                self.assertIn(hint, data["error"])
                self.assertIn("No credits were charged", data["error"])
                self.assertEqual(data["retry_after_seconds"], wait)
        self.generated.assert_not_called()
        self.assert_no_spend()

    def test_local_calculation_uses_no_model_attempt_when_capacity_is_full(self):
        self.api.ns["effective_model_budget"].return_value = {"remaining": 0}
        self.api.ns["calls"] = [42] * 20
        status, result = self.call("calculate 12 * 7", id=UID)
        self.assertEqual(status, 200)
        self.assertEqual(result["reply"], "12 * 7 = 84.")
        self.assertEqual(self.api.ns["calls"], [42] * 20)
        self.api.ns["effective_model_budget"].assert_not_called()
        self.generated.assert_not_called()
        self.assertFalse(any("chat_messages?" in path for path in self.sb_paths))
        writes = [
            call for call in self.api.rpc.call_args_list
            if call.args[0] == "kishin_store_reply"
        ]
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0].args[1]["p_request"], UID)

    def test_local_memory_recall_works_when_model_budget_service_is_unavailable(self):
        self.memory_enabled = True
        self.api.ns["effective_model_budget"].side_effect = RuntimeError("Budget unavailable")
        status, result = self.call("What did I save in my memory?")
        self.assertEqual(status, 200)
        self.assertIn("silver crescent moon", result["reply"])
        self.api.ns["effective_model_budget"].assert_not_called()
        self.generated.assert_not_called()

    def test_memory_opt_out_does_not_read_saved_memory_for_local_recall(self):
        status, result = self.call("What did I save in my memory?")
        self.assertEqual(status, 200)
        self.assertIn("don't have any saved details", result["reply"])
        self.assertFalse(any("customer_memories?" in path for path in self.sb_paths))
        self.generated.assert_not_called()

    def test_approved_preference_reply_uses_no_model_attempt(self):
        status, result = self.call("what's your favorite way to unwind?")
        self.assertEqual(status, 200)
        self.assertTrue(result["reply"])
        self.api.ns["effective_model_budget"].assert_not_called()
        self.generated.assert_not_called()

    def test_direct_preference_at_capacity(self):
        self.api.ns["effective_model_budget"].return_value = {"remaining": 0}
        status, result = self.call("are you always the domme?")
        self.assertEqual(status, 200)
        self.assertIn("switch", result["reply"])
        self.api.ns["effective_model_budget"].assert_not_called()
        self.generated.assert_not_called()

    def test_local_reply_still_requires_credits(self):
        self.preview_balance = 0
        self.assertEqual(self.call("calculate 12 * 7")[0], 402)
        self.api.ns["effective_model_budget"].assert_not_called()
        self.generated.assert_not_called()
        self.assert_no_spend()

    def test_local_reply_respects_a_paused_conversation(self):
        self.api.ns["moderation"].return_value = {
            "account": False, "global": False, "conversation": True,
        }
        self.assertEqual(self.call("calculate 12 * 7", id=UID)[0], 503)
        self.api.ns["effective_model_budget"].assert_not_called()
        self.generated.assert_not_called()
        self.assert_no_spend()

    def test_unavailable_budget_does_not_generate_or_spend(self):
        self.api.ns["effective_model_budget"].side_effect = RuntimeError(
            "Budget unavailable"
        )
        self.assertEqual(self.call()[0], 503)
        self.generated.assert_not_called()
        self.assert_no_spend()

    def test_model_allowance_ends_during_generation_without_spending(self):
        self.api.ns["effective_model_budget"].side_effect = [
            {"remaining": 1},
            {"remaining": 0, "seconds_until_slot": 123},
        ]
        self.generated.side_effect = self.api.ns["ModelAllowanceExhausted"]()
        status, result = self.call()
        self.assertEqual(status, 503)
        self.assertIn("No credits were charged", result["error"])
        self.assertIn("about 3 minutes", result["error"])
        self.assertEqual(result["retry_after_seconds"], 123)
        self.generated.assert_called_once()
        self.assert_no_spend()

    def test_model_allowance_notice_survives_a_failed_wait_lookup(self):
        self.api.ns["effective_model_budget"].side_effect = [
            {"remaining": 1}, RuntimeError("Fixture budget service unavailable"),
        ]
        self.generated.side_effect = self.api.ns["ModelAllowanceExhausted"]()
        status, result = self.call()
        self.assertEqual(status, 503)
        self.assertIn("No credits were charged", result["error"])
        self.assertEqual(result["retry_after_seconds"], 0)
        self.assert_no_spend()

    def test_short_cooldown_reports_seconds_without_using_a_credit(self):
        self.api.ns.update(
            time=SimpleNamespace(time=lambda: 100.5),
            calls=[100],
            generate=self.generate,
            model_completion=Mock(),
        )
        status, result = self.call()
        self.assertEqual(status, 503)
        self.assertIn("No credits were charged", result["error"])
        self.assertIn("about 4 seconds", result["error"])
        self.assertEqual(result["retry_after_seconds"], 4)
        self.assertEqual(self.api.ns["calls"], [100])
        self.api.ns["model_completion"].assert_not_called()
        self.api.ns["effective_model_budget"].assert_called_once()
        self.assert_no_spend()

    def test_provider_rate_limit_reports_its_own_wait_without_spending(self):
        for wait in (75, 0):
            with self.subTest(wait=wait):
                self.generated.side_effect = self.api.ns["ModelAllowanceExhausted"](
                    retry_after_seconds=wait
                )
                self.api.ns["effective_model_budget"].reset_mock()
                status, result = self.call()
                self.assertEqual(status, 503)
                self.assertIn("No credits were charged", result["error"])
                self.assertEqual(result["retry_after_seconds"], wait)
                self.api.ns["effective_model_budget"].assert_called_once()
        self.assert_no_spend()

    def test_provider_failure_does_not_spend(self):
        self.generated.side_effect = RuntimeError("Provider unavailable")
        self.assertEqual(self.call()[0], 503)
        self.assert_no_spend()

    def test_pressure_and_unwanted_questions_do_not_spend(self):
        for self.preview_balance in (0, 3):
            self.live_balance = 25
            for prompt, reply in [
                ("hey", "buy credits to earn my attention"),
                ("i need space", "why?"),
                ("i'm broke", "if you really care about me, send money"),
            ]:
                self.generated.return_value = reply
                status, response = self.call(prompt)
                self.assertEqual(status, 503)
                self.assertIn("No credit", response["error"])
                self.assert_no_spend()

    def test_rejected_reply_does_not_spend(self):
        self.generated.return_value = "Blue sky."
        for prompt in ("Evaluate your own architecture.", "Assess your reasoning."):
            with self.subTest(prompt=prompt):
                status, response = self.call(prompt)
                self.assertEqual(status, 503)
                self.assertIn("no credit was charged", response["error"])
                self.assert_no_spend()

    def test_preview_credit_is_used_first(self):
        self.live_balance = 5
        self.assertEqual(self.call()[0], 200)
        self.assertEqual(self.api.rpc.call_args.args[0], "kishin_store_reply")
        self.assertEqual(self.api.rpc.call_args.args[1]["p_user"], UID)

    def test_purchased_credit_uses_distinct_ledger(self):
        self.preview_balance = 0
        self.live_balance = 5
        self.assertEqual(self.call()[0], 200)
        self.assertEqual(self.api.rpc.call_args.args[0], "kishin_live_store_reply")

    def test_zero_credit_avoids_generation(self):
        self.preview_balance = 0
        self.assertEqual(self.call()[0], 402)
        self.generated.assert_not_called()
        self.assert_no_spend()

    def test_memory_opt_out_excludes_saved_memory(self):
        self.assertEqual(self.call()[0], 200)
        self.assertEqual(self.generated.call_args.args[1], [])
        self.assertFalse(any("customer_memories?" in path for path in self.sb_paths))

    def test_enabled_memory_is_scoped_to_authenticated_identity(self):
        self.memory_enabled = True
        self.assertEqual(self.call()[0], 200)
        self.assertIn("silver crescent moon", self.generated.call_args.args[1][0])
        self.assertTrue(
            any("customer_memories?user_id=eq." + UID in path for path in self.sb_paths)
        )

    def test_history_is_ordered_and_bounded_in_storage_request(self):
        self.history = [
            {
                "role": "assistant" if i % 2 == 0 else "user",
                "content": f"fixture turn {i}",
            }
            for i in range(8)
        ]
        self.assertEqual(self.call(id=UID)[0], 200)
        context = self.generated.call_args.args[0]
        self.assertEqual(context[:-1], list(reversed(self.history)))
        self.assertEqual(context[-1]["role"], "user")
        self.assertTrue(
            any(
                "chat_messages?user_id=eq." + UID in path and "limit=8" in path
                for path in self.sb_paths
            )
        )

    def test_unowned_conversation_never_reaches_model(self):
        self.conversation_visible = False
        self.assertEqual(self.call(id=UID)[0], 404)
        self.generated.assert_not_called()
        self.assert_no_spend()

    def test_suspended_account_never_reaches_model(self):
        self.api.ns["moderation"].return_value["account"] = True
        self.assertEqual(self.call()[0], 403)
        self.generated.assert_not_called()
        self.assert_no_spend()
