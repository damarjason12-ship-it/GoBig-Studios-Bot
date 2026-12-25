import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import aiosqlite

import database as db


class DatabaseMigrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.old_path = db.DB_PATH
        db.DB_PATH = str(Path(self.temp_dir.name) / "rosearch.db")

    async def asyncTearDown(self) -> None:
        db.DB_PATH = self.old_path
        self.temp_dir.cleanup()

    async def test_migration_preserves_existing_rows_and_adds_columns(self) -> None:
        async with aiosqlite.connect(db.DB_PATH) as conn:
            await conn.execute(
                "CREATE TABLE guild_config (guild_id INTEGER PRIMARY KEY, staff_reports_channel_id INTEGER)"
            )
            await conn.execute(
                "INSERT INTO guild_config VALUES (123, 456)"
            )
            await conn.execute(
                "CREATE TABLE games (universe_id INTEGER PRIMARY KEY, name TEXT)"
            )
            await conn.execute(
                "INSERT INTO games VALUES (789, 'Existing game')"
            )
            await conn.execute(
                """
                CREATE TABLE claims (
                    claim_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER, universe_id INTEGER, scout_id INTEGER,
                    thread_id INTEGER, status TEXT, claimed_ts INTEGER, expires_ts INTEGER
                )
                """
            )
            await conn.commit()

        await db.init_db()

        async with aiosqlite.connect(db.DB_PATH) as conn:
            conn.row_factory = aiosqlite.Row
            config = await (await conn.execute(
                "SELECT * FROM guild_config WHERE guild_id = 123"
            )).fetchone()
            game = await (await conn.execute(
                "SELECT * FROM games WHERE universe_id = 789"
            )).fetchone()
            columns = {
                row[1] for row in await (
                    await conn.execute("PRAGMA table_info(claims)")
                ).fetchall()
            }
            scout_columns = {
                row[1] for row in await (
                    await conn.execute("PRAGMA table_info(scouts)")
                ).fetchall()
            }
            tables = {
                row[0] for row in await (
                    await conn.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                ).fetchall()
            }
        self.assertEqual(config["staff_reports_channel_id"], 456)
        self.assertEqual(game["name"], "Existing game")
        self.assertIn("review_type", columns)
        self.assertIn("gc_submitted_ts", columns)
        self.assertIn("rejected_count", scout_columns)
        self.assertIn("ticket_panel_message_id", {
            row[1] for row in await self._columns("guild_config")
        })
        config_columns = {
            row[1] for row in await self._columns("guild_config")
        }
        self.assertIn("open_positions_message_id", config_columns)
        self.assertIn("eternal_role_panel_message_id", config_columns)
        self.assertTrue({"scout_events", "exam_attempts", "tickets"} <= tables)

    async def test_existing_rosearch_database_is_preferred_and_preserved(self) -> None:
        original_dir = os.getcwd()
        with tempfile.TemporaryDirectory() as temp_dir:
            try:
                os.chdir(temp_dir)
                Path("gobig.db").touch()
                Path("rosearch.db").touch()
                with patch.dict(os.environ, {"GOBIG_DB_PATH": "", "DB_PATH": ""}):
                    self.assertEqual(db._database_path(), "rosearch.db")
            finally:
                os.chdir(original_dir)

    async def test_talent_application_answers_and_review_are_persistent(self) -> None:
        await db.init_db()
        answers = {"skills": "Scripting", "portfolio": "https://example.test"}
        application_id = await db.create_talent_application(
            1556737624956211280,
            42,
            "developer",
            answers,
            700,
        )
        application = await db.get_talent_application(application_id)
        self.assertEqual(application["answers"], answers)
        self.assertEqual(application["status"], "pending")
        self.assertEqual(await db.get_approved_talent_applications(42), [])
        reviewed = await db.review_talent_application(
            application_id, 99, approved=True
        )
        self.assertEqual(reviewed["status"], "approved")
        approved = await db.get_approved_talent_applications(42)
        self.assertEqual(
            approved,
            [{"application_type": "developer", "answers": answers}],
        )
        self.assertIsNone(
            await db.review_talent_application(application_id, 99, approved=False)
        )

    async def test_claim_lock_and_review_award_are_atomic(self) -> None:
        await db.init_db()
        await db.upsert_game({
            "universe_id": 9001,
            "name": "Test Experience",
            "score": 88,
            "sp_reward": 16,
        })
        self.assertTrue(await db.set_game_priority(9001, 1))
        self.assertEqual((await db.get_game(9001))["is_priority"], 1)
        claim_id = await db.create_claim(1, 9001, 42, 500)
        self.assertIsNotNone(claim_id)
        self.assertIsNone(await db.create_claim(1, 9001, 43, 501))
        self.assertTrue(
            await db.submit_claim_proof(
                claim_id, 42, "Contacted the owner", "https://example.test/proof"
            )
        )
        self.assertIsNone(await db.get_scout_stats(1, 42))

        reviewed = await db.review_claim(claim_id, 99, approve=True)
        self.assertEqual(reviewed["sp_awarded"], 16)
        self.assertEqual(reviewed["status"], "verified")
        self.assertIsNone(await db.review_claim(claim_id, 99, approve=True))
        scout = await db.get_scout_stats(1, 42)
        self.assertEqual(scout["sp"], 16)
        self.assertEqual(scout["verified_count"], 1)

    async def test_exam_limit_review_and_ticket_storage(self) -> None:
        await db.init_db()
        first = await db.create_exam_attempt(1, 42, 7, 10, passed=False)
        second = await db.create_exam_attempt(1, 42, 9, 10, passed=True)
        self.assertEqual(first["attempt_number"], 1)
        self.assertEqual(second["attempt_number"], 2)
        self.assertEqual(
            (await db.get_latest_exam_attempt(1, 42))["attempt_id"],
            second["attempt_id"],
        )
        self.assertIsNone(await db.create_exam_attempt(1, 42, 10, 10, passed=True))
        approved = await db.review_exam_attempt(
            second["attempt_id"], 99, approve=True
        )
        self.assertEqual(approved["status"], "approved")
        self.assertIsNone(
            await db.review_exam_attempt(second["attempt_id"], 99, approve=False)
        )

        ticket_id = await db.create_ticket(
            1,
            700,
            42,
            "game_stats",
            game_link="https://www.roblox.com/games/1",
            universe_id=2,
            ccu=500,
            visits=200000,
            revenue="$1,000",
            asking_price="$10,000",
        )
        ticket = await db.get_ticket_by_channel(700)
        self.assertEqual(ticket["ticket_id"], ticket_id)
        self.assertEqual(ticket["asking_price"], "$10,000")
        await db.update_ticket(ticket_id, status="closed", transcript_path="ticket.txt")
        self.assertEqual((await db.get_ticket_by_channel(700))["status"], "closed")

    async def test_group_chat_awards_only_after_review_and_expiry_is_counted(self) -> None:
        await db.init_db()
        await db.upsert_game({
            "universe_id": 9010,
            "name": "Another Experience",
            "score": 90,
            "sp_reward": 20,
        })
        claim_id = await db.create_claim(1, 9010, 42, 600)
        self.assertTrue(
            await db.submit_claim_group_chat(
                claim_id, 42, "EXPERIENCE x GOBIG", "https://example.test/invite"
            )
        )
        self.assertTrue(await db.record_interested_owner(claim_id))
        self.assertFalse(await db.record_interested_owner(claim_id))
        scout = await db.get_scout_stats(1, 42)
        self.assertEqual(scout["sp"], 0)
        self.assertEqual(scout["interested_count"], 1)
        await db.review_claim(claim_id, 99, approve=True)
        self.assertEqual((await db.get_scout_stats(1, 42))["sp"], 20)

        expired_claim = await db.create_claim(1, 9011, 43, 601)
        await db.update_claim(expired_claim, expires_ts=0)
        expired = await db.expire_overdue_claims()
        self.assertEqual(len(expired), 1)
        self.assertEqual((await db.get_scout_stats(1, 43))["expired_count"], 1)
        report = await db.get_daily_scout_report(1, 0)
        self.assertEqual(report["sp_awarded"], 20)
        self.assertEqual(report["verified_count"], 1)
        self.assertEqual(report["expired_count"], 1)
        self.assertEqual(report["interested_count"], 1)

    async def test_rejected_proof_does_not_award_points_and_counts_in_reliability(self) -> None:
        await db.init_db()
        await db.upsert_game({"universe_id": 9012, "name": "Rejected Experience"})
        claim_id = await db.create_claim(1, 9012, 44, 602)
        self.assertTrue(
            await db.submit_claim_proof(claim_id, 44, "Proof", "https://example.test")
        )
        result = await db.review_claim(claim_id, 99, approve=False)
        self.assertEqual(result["status"], "rejected")
        scout = await db.get_scout_stats(1, 44)
        self.assertEqual(scout["sp"], 0)
        self.assertEqual(scout["rejected_count"], 1)

    async def test_discovery_report_counts_only_the_three_feed_channels(self) -> None:
        await db.init_db()
        await db.upsert_game({"universe_id": 10, "name": "Posted Experience"})
        await db.upsert_game({"universe_id": 20, "name": "Scanned Experience"})
        await db.record_channel_post(1, 10, "games", 100, 1000)
        await db.record_channel_post(1, 10, "new-games", 101, 1001)
        await db.record_channel_post(1, 10, "rising-games", 102, 1002)
        await db.record_channel_post(1, 11, "staff-reports", 103, 1003)
        summary = await db.get_discovery_report(1)
        self.assertEqual(summary["unique_games"], 2)
        self.assertEqual(summary["games_placements"], 1)
        self.assertEqual(summary["new_games_placements"], 1)
        self.assertEqual(summary["rising_games_placements"], 1)

    async def _columns(self, table: str):
        async with aiosqlite.connect(db.DB_PATH) as conn:
            return await (
                await conn.execute(f"PRAGMA table_info({table})")
            ).fetchall()


if __name__ == "__main__":
    unittest.main()
