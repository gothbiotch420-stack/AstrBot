"""Exercise concurrent ledger operations in a private disposable PostgreSQL 17.

No remote URL, existing database, provider credential or model call is accepted.
"""

import argparse
import json
import os
import shlex
import subprocess
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--pg-bin", required=True, type=Path)
parser.add_argument(
    "--legacy-refunds-only",
    action="store_true",
    help="Run only the two new legacy/current refund races",
)
ARGS = parser.parse_args()


class LedgerFixture(unittest.TestCase):
    apply_candidate_migrations = True

    @classmethod
    def setUpClass(cls):
        cls.bin = ARGS.pg_bin.resolve()
        for name in ("initdb", "pg_ctl", "psql"):
            if not (cls.bin / name).is_file():
                raise RuntimeError(f"Missing PostgreSQL executable: {name}")
        cls.temp = tempfile.TemporaryDirectory(prefix="kishin-pg-", dir="/tmp")
        cls.directory = Path(cls.temp.name)
        cls.data = cls.directory / "data"
        cls.socket = cls.directory / "socket"
        cls.socket.mkdir(mode=0o700)
        cls.env = {"PATH": os.environ.get("PATH", ""), "LC_ALL": "C"}
        cls.started = False
        cls.addClassCleanup(cls.cleanup)
        initialized = subprocess.run(
            [
                str(cls.bin / "initdb"),
                "-D",
                str(cls.data),
                "--username=kishin_fixture",
                "--auth-local=trust",
                "--auth-host=reject",
                "--encoding=UTF8",
                "--locale=C",
            ],
            check=False,
            capture_output=True,
            env=cls.env,
            timeout=30,
        )
        if initialized.returncode:
            raise RuntimeError(
                "PostgreSQL initialization failed:\n"
                + initialized.stderr.decode(errors="replace")
            )
        options = shlex.join(
            [
                "-h",
                "",
                "-k",
                str(cls.socket),
                "-p",
                "55439",
                "-c",
                "max_connections=20",
                "-c",
                "shared_buffers=16MB",
            ]
        )
        started = subprocess.run(
            [
                str(cls.bin / "pg_ctl"),
                "-D",
                str(cls.data),
                "-l",
                str(cls.directory / "server.log"),
                "-o",
                options,
                "-w",
                "-t",
                "20",
                "start",
            ],
            check=False,
            capture_output=True,
            env=cls.env,
            timeout=30,
        )
        if started.returncode:
            log = cls.directory / "server.log"
            detail = (
                log.read_text(errors="replace")
                if log.exists()
                else started.stderr.decode(errors="replace")
            )
            raise RuntimeError("PostgreSQL startup failed:\n" + detail)
        cls.started = True
        if not 170000 <= int(cls.sql("show server_version_num;")) < 180000:
            raise RuntimeError(
                "Use PostgreSQL 17 to match the production major version"
            )
        if cls.sql("show listen_addresses;"):
            raise RuntimeError("The fixture server must not listen on TCP")
        cls.sql((ROOT / "base-schema.sql").read_text())
        for filename in json.loads((ROOT / "schema-files.json").read_text()):
            if not cls.apply_candidate_migrations and filename.startswith(
                "../supabase/migrations/"
            ):
                break
            cls.sql((ROOT.parent / filename).read_text())

    @classmethod
    def cleanup(cls):
        """Stop the fixture server before removing its private temporary files.

        Raises:
            CalledProcessError: The server could not be stopped cleanly.
        """
        if cls.started:
            subprocess.run(
                [
                    str(cls.bin / "pg_ctl"),
                    "-D",
                    str(cls.data),
                    "-m",
                    "fast",
                    "-w",
                    "-t",
                    "20",
                    "stop",
                ],
                check=True,
                capture_output=True,
                env=cls.env,
                timeout=30,
            )
        cls.temp.cleanup()

    @classmethod
    def sql(cls, statement, database="postgres"):
        """Run SQL only against the fixture's private Unix socket.

        Args:
            statement: Synthetic fixture SQL with no production identities.
            database: Name of a database in the disposable cluster.

        Returns:
            Unaligned SQL output.

        Raises:
            CalledProcessError: The fixture SQL was rejected.
        """
        result = subprocess.run(
            [
                str(cls.bin / "psql"),
                "-X",
                "-qAt",
                "-v",
                "ON_ERROR_STOP=1",
                "-h",
                str(cls.socket),
                "-p",
                "55439",
                "-U",
                "kishin_fixture",
                "-d",
                database,
            ],
            input="set statement_timeout='10s'; set lock_timeout='5s';\n" + statement,
            text=True,
            capture_output=True,
            env=cls.env,
            timeout=20,
        )
        if result.returncode:
            raise subprocess.CalledProcessError(
                result.returncode, "fixture psql", result.stdout, result.stderr
            )
        return result.stdout.strip()


class ConcurrentLedger(LedgerFixture):
    provider = "square"

    def setUp(self):
        self.user, self.order = str(uuid4()), str(uuid4())
        self.payment = "FIXTURE_" + self.order.replace("-", "")
        self.provider_order = self.payment
        self.sql(
            f"insert into auth.users(id,email) values('{self.user}','native@example.invalid');"
        )
        if self.provider == "paypal":
            self.payment = "C" + self.order.replace("-", "").upper()
            self.provider_order = "O" + self.order.replace("-", "").upper()
            self.sql(
                f"set role service_role; select public.kishin_paypal_reserve_order('{self.user}','{self.order}',25,'2026-12-11-final-sale','MERCHANT123','paypal');"
                f"select public.kishin_live_bind_order('{self.user}','{self.order}','{self.provider_order}');"
            )
        else:
            self.sql(
                f"set role service_role; select public.kishin_square_reserve_order('{self.user}','{self.order}',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');"
            )

    def parallel(self, statements):
        """Start eight independent database clients together.

        Args:
            statements: Eight synthetic operations for separate connections.

        Returns:
            Successful output or rejected SQL error for each operation.
        """
        barrier = threading.Barrier(len(statements))

        def execute(statement):
            barrier.wait(timeout=10)
            try:
                # Keep acquired locks briefly so overlap is observed, not assumed.
                return True, self.sql(
                    "begin; set role service_role; "
                    + statement
                    + " select pg_sleep(0.2); commit;"
                )
            except subprocess.CalledProcessError as error:
                return False, error.stderr

        with ThreadPoolExecutor(max_workers=len(statements)) as pool:
            futures = [pool.submit(execute, statement) for statement in statements]
            observed_waiters = 0
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and not all(f.done() for f in futures):
                observed_waiters = int(
                    self.sql(
                        "select count(*) from pg_stat_activity where datname=current_database() and wait_event_type='Lock';"
                    )
                )
                if observed_waiters:
                    break
                time.sleep(0.025)
            results = [f.result() for f in futures]
            self.assertGreater(
                observed_waiters, 0, "No overlapping transaction lock wait was observed"
            )
            return results

    def settle(self):
        """Prepare a purchased balance for spend/refund races."""
        self.sql(
            f"set role service_role; select public.kishin_live_bind_order('{self.user}','{self.order}','{self.provider_order}'); select public.kishin_live_settle('{self.order}','{self.provider_order}','{self.payment}',499,25);"
        )

    def refund(self, receipts):
        """Build a synthetic refund snapshot for the reserved order.

        Args:
            receipts: JSON-serializable provider receipt fixtures.

        Returns:
            SQL invoking the atomic refund batch.
        """
        encoded = json.dumps(receipts)
        if self.provider == "paypal":
            return f"select public.kishin_paypal_reconcile_refunds('{self.order}','{self.provider_order}','{self.payment}','{encoded}');"
        return f"select public.kishin_square_reconcile_refunds('{self.order}','{self.payment}','{encoded}');"

    def spend(self):
        """Build an independent synthetic message-spend request.

        Returns:
            SQL storing a fixture reply without any model call.
        """
        return f"select public.kishin_live_store_reply('{self.user}',null,'{uuid4()}','fictional concurrency test','synthetic fixture reply');"

    def test_duplicate_settlement_credits_once(self):
        self.sql(
            f"set role service_role; select public.kishin_live_bind_order('{self.user}','{self.order}','{self.provider_order}');"
        )
        results = self.parallel(
            [
                f"select public.kishin_live_settle('{self.order}','{self.provider_order}','{self.payment}',499,25);"
            ]
            * 8
        )
        self.assertTrue(all(ok and value == "25" for ok, value in results), results)
        self.assertEqual(
            self.sql(
                f"select count(*) from public.kishin_live_credit_events where order_id='{self.order}' and kind='purchase';"
            ),
            "1",
        )

    def test_one_credit_cannot_be_spent_twice(self):
        self.settle()
        self.sql(
            f"update public.kishin_live_credit_balances set balance=1 where user_id='{self.user}';"
        )
        results = self.parallel([self.spend() for _ in range(8)])
        self.assertEqual(sum(ok for ok, _ in results), 1, results)
        self.assertTrue(
            all(ok or "No live credits remaining" in value for ok, value in results),
            results,
        )
        self.assertEqual(
            self.sql(
                f"select balance from public.kishin_live_credit_balances where user_id='{self.user}';"
            ),
            "0",
        )
        self.assertEqual(
            self.sql(
                f"select count(*) from public.kishin_live_chat_spends where user_id='{self.user}';"
            ),
            "1",
        )

    def test_chat_retry_cannot_charge_both_ledgers(self):
        self.settle()
        request = uuid4()
        self.sql(f"set role service_role; select public.kishin_trial('{self.user}');")
        calls = [
            f"select public.{name}('{self.user}',null,'{request}','synthetic draft','synthetic reply');"
            for name in ("kishin_store_reply", "kishin_live_store_reply")
        ]
        results = self.parallel(calls * 4)
        self.assertEqual(sum(ok for ok, _ in results), 1, results)
        self.assertTrue(
            all(ok or "Duplicate chat request" in value for ok, value in results),
            results,
        )
        balances = self.sql(
            f"select (select balance from public.credit_balances where user_id='{self.user}') + "
            f"(select balance from public.kishin_live_credit_balances where user_id='{self.user}');"
        )
        self.assertEqual(balances, "29")
        saved = json.loads(self.sql(
            f"set role service_role; select public.kishin_get_chat_reply("
            f"'{self.user}',null,'{request}','synthetic draft');"
        ))
        self.assertEqual(saved["reply"], "synthetic reply")

    def test_duplicate_early_refund_is_atomic(self):
        statement = self.refund(
            [{"refund_id": self.payment + "_R", "amount_cents": 499}]
        )
        results = self.parallel([statement] * 8)
        self.assertTrue(
            all(ok and json.loads(value)["live_balance"] == 0 for ok, value in results),
            results,
        )
        self.assertEqual(
            self.sql(
                f"select count(*) from public.kishin_{self.provider}_refund_receipts where order_id='{self.order}';"
            ),
            "1",
        )
        self.assertEqual(
            self.sql(
                f"select sum(delta) from public.kishin_live_credit_events where order_id='{self.order}';"
            ),
            "0",
        )

    def test_competing_partial_refunds_deduct_exactly_the_package(self):
        first = self.refund([{"refund_id": self.payment + "_R1", "amount_cents": 100}])
        second = self.refund([{"refund_id": self.payment + "_R2", "amount_cents": 399}])
        results = self.parallel([first, second] * 4)
        self.assertTrue(all(ok for ok, _ in results), results)
        self.assertEqual(
            self.sql(
                f"select balance from public.kishin_live_credit_balances where user_id='{self.user}';"
            ),
            "0",
        )
        self.assertEqual(
            self.sql(
                f"select amount_cents||','||credits_revoked||','||credit_shortfall from public.kishin_live_refunds where order_id='{self.order}';"
            ),
            "499,25,0",
        )
        self.assertEqual(
            self.sql(
                f"select count(*) from public.kishin_{self.provider}_refund_receipts where order_id='{self.order}';"
            ),
            "2",
        )

    def test_refund_and_spend_race_never_goes_negative(self):
        self.settle()
        self.sql(
            f"update public.kishin_live_credit_balances set balance=1 where user_id='{self.user}';"
        )
        refund = self.refund([{"refund_id": self.payment + "_R", "amount_cents": 499}])
        results = self.parallel([refund] * 4 + [self.spend() for _ in range(4)])
        self.assertTrue(all(ok for ok, _ in results[:4]), results)
        spent = sum(ok for ok, _ in results[4:])
        self.assertLessEqual(spent, 1, results)
        self.assertTrue(
            all(
                ok or "No live credits remaining" in value for ok, value in results[4:]
            ),
            results,
        )
        self.assertEqual(
            self.sql(
                f"select balance from public.kishin_live_credit_balances where user_id='{self.user}';"
            ),
            "0",
        )
        self.assertEqual(
            self.sql(
                f"select credits_revoked||','||credit_shortfall from public.kishin_live_refunds where order_id='{self.order}';"
            ),
            f"{1 - spent},{24 + spent}",
        )

    def test_closure_and_new_checkout_cannot_both_succeed(self):
        self.sql(
            f"delete from public.kishin_live_checkout_orders where id='{self.order}';"
        )
        result = self.sql(
            f"set role service_role; select public.kishin_request_deletion('{self.user}');"
        )
        request = json.loads(result)["id"]
        close = f"select public.kishin_prepare_account_closure('{request}');"
        if self.provider == "paypal":
            reserve = f"select public.kishin_paypal_reserve_order('{self.user}','{self.order}',25,'2026-12-11-final-sale','MERCHANT123','paypal');"
        else:
            reserve = f"select public.kishin_square_reserve_order('{self.user}','{self.order}',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');"
        results = self.parallel([close] * 4 + [reserve] * 4)
        closed = sum(ok for ok, _ in results[:4])
        reserved = sum(ok for ok, _ in results[4:])
        self.assertTrue(
            (closed == 4 and reserved == 0) or (reserved == 4 and closed == 0), results
        )
        self.assertTrue(
            all(
                ok or "Resolve outstanding paid credits or payments" in value
                for ok, value in results[:4]
            ),
            results,
        )
        self.assertTrue(
            all(
                ok or "Account closure in progress or completed" in value
                for ok, value in results[4:]
            ),
            results,
        )
        self.assertEqual(
            self.sql(
                f"select count(*) from public.kishin_live_checkout_orders where user_id='{self.user}';"
            ),
            "1" if reserved else "0",
        )

    def test_closure_and_new_memory_leave_no_content_after_completion(self):
        self.sql(
            f"delete from public.kishin_live_checkout_orders where id='{self.order}';"
        )
        result = self.sql(
            f"set role service_role; select public.kishin_request_deletion('{self.user}');"
        )
        request = json.loads(result)["id"]
        close = f"select public.kishin_prepare_account_closure('{request}');"
        write = f"insert into public.customer_memories(user_id,content) values('{self.user}','synthetic closure race');"
        results = self.parallel([close] * 4 + [write] * 4)
        self.assertTrue(all(ok for ok, _ in results[:4]), results)
        self.assertTrue(
            all(
                ok or "Account closure in progress or completed" in value
                for ok, value in results[4:]
            ),
            results,
        )
        with self.assertRaises(subprocess.CalledProcessError):
            self.sql("set role service_role; " + write)
        # Emulate Auth only inside this disposable fixture, then finish cleanup.
        self.sql(f"update auth.users set deleted_at=now() where id='{self.user}';")
        self.sql(
            f"set role service_role; select public.kishin_finish_account_closure('{request}');"
        )
        self.assertEqual(
            self.sql(
                f"select count(*) from public.customer_memories where user_id='{self.user}';"
            ),
            "0",
        )

    def test_legacy_and_receipt_refunds_do_not_deduct_twice(self):
        self.settle()
        ident = self.payment + "R"
        legacy = f"select public.kishin_live_record_refund('{self.order}','{self.payment}','{ident}',499);"
        current = self.refund([{"refund_id": ident, "amount_cents": 499}])
        results = self.parallel([legacy] * 4 + [current] * 4)
        self.assertTrue(all(ok for ok, _ in results), results)
        self.assertEqual(
            self.sql(
                f"select balance from public.kishin_live_credit_balances where user_id='{self.user}';"
            ),
            "0",
        )
        self.assertEqual(
            self.sql(
                f"select count(*)||','||sum(delta) from public.kishin_live_credit_events where order_id='{self.order}';"
            ),
            "2,0",
        )
        self.assertEqual(
            self.sql(
                f"select count(*) from public.kishin_{self.provider}_refund_receipts where order_id='{self.order}';"
            ),
            "1",
        )

    def test_terminal_evidence_and_settlement_cannot_both_succeed(self):
        self.sql(
            f"set role service_role; select public.kishin_live_bind_order('{self.user}','{self.order}','{self.provider_order}');"
        )
        terminal = "paypal_voided" if self.provider == "paypal" else "square_failed"
        close = f"select public.kishin_close_unpaid_order('{self.order}','{self.provider_order}','{terminal}');"
        settle = f"select public.kishin_live_settle('{self.order}','{self.provider_order}','{self.payment}',499,25);"
        results = self.parallel([close] * 4 + [settle] * 4)
        closed = sum(ok for ok, _ in results[:4])
        settled = sum(ok for ok, _ in results[4:])
        self.assertTrue(
            (closed == 4 and settled == 0) or (settled == 4 and closed == 0), results
        )
        self.assertTrue(
            all(
                ok or "Unpaid terminal evidence mismatch" in value
                for ok, value in results[:4]
            ),
            results,
        )
        self.assertTrue(
            all(
                ok or "kishin_unpaid_terminal_consistent" in value
                for ok, value in results[4:]
            ),
            results,
        )
        self.assertEqual(
            self.sql(
                f"select coalesce((select balance from public.kishin_live_credit_balances where user_id='{self.user}'),0);"
            ),
            "25" if settled else "0",
        )
        self.assertEqual(
            self.sql(
                f"select count(*) from public.kishin_live_credit_events where order_id='{self.order}';"
            ),
            "1" if settled else "0",
        )

    def test_competing_creation_attempts_have_one_winner(self):
        self.sql(
            f"delete from public.kishin_live_checkout_orders where id='{self.order}';"
        )
        if self.provider == "paypal":
            reserve = f"select public.kishin_paypal_reserve_order('{self.user}','{self.order}',25,'2026-12-11-final-sale','MERCHANT123','paypal');"
        else:
            reserve = f"select public.kishin_square_reserve_order('{self.user}','{self.order}',25,'2026-12-11-final-sale','LOCATION123','MERCHANT123');"
        self.sql("set role service_role; " + reserve)
        claim = f"select public.kishin_{self.provider}_claim_creation('{self.user}','{self.order}');"
        results = self.parallel([claim] * 8)
        self.assertTrue(all(ok for ok, _ in results), results)
        self.assertEqual(sum(value == "t" for _, value in results), 1, results)
        self.assertEqual(sum(value == "f" for _, value in results), 7, results)
        self.assertEqual(
            self.sql(
                f"select count(*) from public.kishin_live_credit_events where order_id='{self.order}';"
            ),
            "0",
        )


class ConcurrentPayPalLedger(ConcurrentLedger):
    provider = "paypal"


class RecoveryArchive(LedgerFixture):
    apply_candidate_migrations = False

    def test_restore_preserves_pre_release_data_and_permissions(self):
        """Restore an archive of the old schema into a separate fixture database."""
        self.sql((ROOT / "release-upgrade-fixture.sql").read_text() + "\ncommit;")
        self.sql("create database kishin_recovery template template0;")
        archive = self.directory / "kishin-recovery.dump"
        connection = ["-h", str(self.socket), "-p", "55439", "-U", "kishin_fixture"]
        for program, options in (
            ("pg_dump", ["--format=custom", "--file", str(archive), "--dbname=postgres"]),
            (
                "pg_restore",
                [
                    "--exit-on-error",
                    "--single-transaction",
                    "--dbname=kishin_recovery",
                    str(archive),
                ],
            ),
        ):
            result = subprocess.run(
                [str(self.bin / program), *connection, *options],
                capture_output=True,
                text=True,
                env=self.env,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

        for table in (
            "auth.users",
            "public.customer_profiles",
            "public.customer_memories",
            "public.conversations",
            "public.chat_messages",
            "public.credit_balances",
            "public.credit_ledger",
            "public.kishin_live_checkout_orders",
            "public.kishin_live_credit_balances",
            "public.kishin_live_credit_events",
            "public.kishin_live_refunds",
        ):
            with self.subTest(table=table):
                query = f"select to_jsonb(t)::text from {table} t order by 1;"
                source_rows = self.sql(query)
                self.assertTrue(source_rows, f"Empty recovery fixture for {table}")
                self.assertEqual(self.sql(query, "kishin_recovery"), source_rows)

        self.assertEqual(
            self.sql(
                "select relrowsecurity from pg_class where oid='public.chat_messages'::regclass;"
                "select has_function_privilege(role_name,"
                "'public.kishin_live_record_refund(uuid,text,text,integer)','execute') "
                "from unnest(array['anon','authenticated','service_role']) with ordinality as roles(role_name, position) order by position;",
                "kishin_recovery",
            ),
            "t\nf\nf\nt",
        )


if __name__ == "__main__":
    selected = ["native-postgres"]
    if ARGS.legacy_refunds_only:
        selected += [
            "ConcurrentLedger.test_legacy_and_receipt_refunds_do_not_deduct_twice",
            "ConcurrentPayPalLedger.test_legacy_and_receipt_refunds_do_not_deduct_twice",
        ]
    unittest.main(argv=selected, verbosity=2)
