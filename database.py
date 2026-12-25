import aiosqlite
import os
import time
from pathlib import Path
from typing import Optional, List, Dict, Any


def _database_path() -> str:
    configured = os.getenv("GOBIG_DB_PATH") or os.getenv("DB_PATH")
    if configured:
        return configured
    for candidate in ("rosearch.db", "gobig.db"):
        if Path(candidate).is_file():
            return candidate
    return "rosearch.db"


DB_PATH = _database_path()


async def _ensure_columns(
    db: aiosqlite.Connection, table: str, definitions: Dict[str, str]
) -> None:
    async with db.execute(f"PRAGMA table_info({table})") as cursor:
        existing = {row[1] for row in await cursor.fetchall()}
    for name, definition in definitions.items():
        if name not in existing:
            await db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")

async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS guild_config (
                guild_id INTEGER PRIMARY KEY,
                trial_role_id INTEGER,
                access_role_id INTEGER,
                trainer_role_id INTEGER,
                category_id INTEGER,
                games_channel_id INTEGER,
                new_games_channel_id INTEGER,
                rising_games_channel_id INTEGER,
                staff_reports_channel_id INTEGER,
                tickets_channel_id INTEGER,
                message_prompt_channel_id INTEGER,
                guide_channel_id INTEGER,
                thread_maker_channel_id INTEGER,
                welcome_channel_id INTEGER,
                apply_channel_id INTEGER,
                apply_panel_message_id INTEGER,
                open_positions_message_id INTEGER,
                eternal_role_panel_message_id INTEGER,
                eternal_role_channel_id INTEGER
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS games (
                universe_id INTEGER PRIMARY KEY,
                root_place_id INTEGER,
                name TEXT,
                description TEXT,
                creator_name TEXT,
                creator_type TEXT,
                creator_id INTEGER,
                genre TEXT,
                created_at TEXT,
                updated_at TEXT,
                visits INTEGER DEFAULT 0,
                playing INTEGER DEFAULT 0,
                favorites INTEGER DEFAULT 0,
                upvotes INTEGER DEFAULT 0,
                downvotes INTEGER DEFAULT 0,
                peak_ccu INTEGER DEFAULT 0,
                first_seen_ts INTEGER,
                last_seen_ts INTEGER,
                first_ccu INTEGER DEFAULT 0,
                score INTEGER DEFAULT 0,
                sp_reward INTEGER DEFAULT 10,
                is_priority INTEGER DEFAULT 0,
                discord_url TEXT,
                thumbnail_url TEXT,
                posted_channels TEXT DEFAULT ''
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS ccu_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                universe_id INTEGER,
                ccu INTEGER,
                visits INTEGER,
                ts INTEGER
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS channel_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                universe_id INTEGER,
                channel_type TEXT,
                channel_id INTEGER,
                message_id INTEGER,
                posted_ts INTEGER,
                UNIQUE(guild_id, universe_id, channel_type)
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS claims (
                claim_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                universe_id INTEGER,
                scout_id INTEGER,
                thread_id INTEGER,
                status TEXT DEFAULT 'active',
                claimed_ts INTEGER,
                expires_ts INTEGER,
                proof_text TEXT,
                proof_url TEXT,
                gc_name TEXT,
                gc_invite TEXT,
                sp_awarded INTEGER DEFAULT 0,
                reviewed_by INTEGER,
                reviewed_ts INTEGER
            )
        """)

        await db.execute("""
            CREATE TABLE IF NOT EXISTS scouts (
                guild_id INTEGER,
                user_id INTEGER,
                sp INTEGER DEFAULT 0,
                verified_count INTEGER DEFAULT 0,
                expired_count INTEGER DEFAULT 0,
                rejected_count INTEGER DEFAULT 0,
                interested_count INTEGER DEFAULT 0,
                total_score_sum INTEGER DEFAULT 0,
                score_80_plus INTEGER DEFAULT 0,
                score_90_plus INTEGER DEFAULT 0,
                streak_weeks INTEGER DEFAULT 0,
                best_streak_weeks INTEGER DEFAULT 0,
                last_verified_week TEXT,
                PRIMARY KEY (guild_id, user_id)
            )
        """)

        migrations = {
            "guild_config": {
                "guild_id": "INTEGER",
                "trial_role_id": "INTEGER",
                "access_role_id": "INTEGER",
                "trainer_role_id": "INTEGER",
                "category_id": "INTEGER",
                "games_channel_id": "INTEGER",
                "new_games_channel_id": "INTEGER",
                "rising_games_channel_id": "INTEGER",
                "staff_reports_channel_id": "INTEGER",
                "tickets_channel_id": "INTEGER",
                "message_prompt_channel_id": "INTEGER",
                "guide_channel_id": "INTEGER",
                "thread_maker_channel_id": "INTEGER",
                "ticket_panel_message_id": "INTEGER",
                "welcome_channel_id": "INTEGER",
                "apply_channel_id": "INTEGER",
                "apply_panel_message_id": "INTEGER",
                "open_positions_message_id": "INTEGER",
                "eternal_role_panel_message_id": "INTEGER",
                "eternal_role_channel_id": "INTEGER",
            },
            "games": {
                "universe_id": "INTEGER",
                "root_place_id": "INTEGER",
                "name": "TEXT",
                "description": "TEXT",
                "creator_name": "TEXT",
                "creator_type": "TEXT",
                "creator_id": "INTEGER",
                "genre": "TEXT",
                "created_at": "TEXT",
                "updated_at": "TEXT",
                "visits": "INTEGER DEFAULT 0",
                "playing": "INTEGER DEFAULT 0",
                "favorites": "INTEGER DEFAULT 0",
                "upvotes": "INTEGER DEFAULT 0",
                "downvotes": "INTEGER DEFAULT 0",
                "peak_ccu": "INTEGER DEFAULT 0",
                "first_seen_ts": "INTEGER",
                "last_seen_ts": "INTEGER",
                "first_ccu": "INTEGER DEFAULT 0",
                "score": "INTEGER DEFAULT 0",
                "sp_reward": "INTEGER DEFAULT 10",
                "is_priority": "INTEGER DEFAULT 0",
                "discord_url": "TEXT",
                "thumbnail_url": "TEXT",
                "posted_channels": "TEXT DEFAULT ''",
            },
            "ccu_history": {
                "id": "INTEGER",
                "universe_id": "INTEGER",
                "ccu": "INTEGER DEFAULT 0",
                "visits": "INTEGER DEFAULT 0",
                "ts": "INTEGER",
            },
            "channel_posts": {
                "id": "INTEGER",
                "guild_id": "INTEGER",
                "universe_id": "INTEGER",
                "channel_type": "TEXT",
                "channel_id": "INTEGER",
                "message_id": "INTEGER",
                "posted_ts": "INTEGER",
            },
            "claims": {
                "claim_id": "INTEGER",
                "guild_id": "INTEGER",
                "universe_id": "INTEGER",
                "scout_id": "INTEGER",
                "thread_id": "INTEGER",
                "status": "TEXT DEFAULT 'active'",
                "claimed_ts": "INTEGER",
                "expires_ts": "INTEGER",
                "proof_text": "TEXT",
                "proof_url": "TEXT",
                "gc_name": "TEXT",
                "gc_invite": "TEXT",
                "gc_submitted_ts": "INTEGER",
                "review_type": "TEXT DEFAULT 'proof'",
                "sp_awarded": "INTEGER DEFAULT 0",
                "reviewed_by": "INTEGER",
                "reviewed_ts": "INTEGER",
            },
            "scouts": {
                "guild_id": "INTEGER",
                "user_id": "INTEGER",
                "sp": "INTEGER DEFAULT 0",
                "verified_count": "INTEGER DEFAULT 0",
                "expired_count": "INTEGER DEFAULT 0",
                "rejected_count": "INTEGER DEFAULT 0",
                "interested_count": "INTEGER DEFAULT 0",
                "total_score_sum": "INTEGER DEFAULT 0",
                "score_80_plus": "INTEGER DEFAULT 0",
                "score_90_plus": "INTEGER DEFAULT 0",
                "streak_weeks": "INTEGER DEFAULT 0",
                "best_streak_weeks": "INTEGER DEFAULT 0",
                "last_verified_week": "TEXT",
            },
            "scout_events": {
                "event_id": "INTEGER",
                "guild_id": "INTEGER",
                "user_id": "INTEGER",
                "event_type": "TEXT",
                "claim_id": "INTEGER",
                "amount": "INTEGER DEFAULT 0",
                "game_score": "INTEGER DEFAULT 0",
                "created_ts": "INTEGER",
            },
            "exam_attempts": {
                "attempt_id": "INTEGER",
                "guild_id": "INTEGER",
                "user_id": "INTEGER",
                "attempt_number": "INTEGER DEFAULT 1",
                "score": "INTEGER DEFAULT 0",
                "total_questions": "INTEGER DEFAULT 10",
                "status": "TEXT DEFAULT 'pending_approval'",
                "created_ts": "INTEGER",
                "reviewed_by": "INTEGER",
                "reviewed_ts": "INTEGER",
            },
            "tickets": {
                "ticket_id": "INTEGER",
                "guild_id": "INTEGER",
                "channel_id": "INTEGER",
                "opener_id": "INTEGER",
                "ticket_type": "TEXT DEFAULT 'support'",
                "status": "TEXT DEFAULT 'open'",
                "claimed_by": "INTEGER",
                "created_ts": "INTEGER",
                "closed_ts": "INTEGER",
                "transcript_path": "TEXT",
                "game_link": "TEXT",
                "universe_id": "INTEGER",
                "ccu": "INTEGER",
                "visits": "INTEGER",
                "revenue": "TEXT",
                "asking_price": "TEXT",
            },
        }
        await db.execute("""
            CREATE TABLE IF NOT EXISTS scout_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                event_type TEXT NOT NULL,
                claim_id INTEGER,
                amount INTEGER DEFAULT 0,
                game_score INTEGER DEFAULT 0,
                created_ts INTEGER NOT NULL,
                UNIQUE(event_type, claim_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS exam_attempts (
                attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                attempt_number INTEGER NOT NULL,
                score INTEGER NOT NULL,
                total_questions INTEGER NOT NULL,
                status TEXT NOT NULL,
                created_ts INTEGER NOT NULL,
                reviewed_by INTEGER,
                reviewed_ts INTEGER,
                UNIQUE(guild_id, user_id, attempt_number)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS tickets (
                ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER UNIQUE,
                opener_id INTEGER NOT NULL,
                ticket_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                claimed_by INTEGER,
                created_ts INTEGER NOT NULL,
                closed_ts INTEGER,
                transcript_path TEXT,
                game_link TEXT,
                universe_id INTEGER,
                ccu INTEGER,
                visits INTEGER,
                revenue TEXT,
                asking_price TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS talent_applications (
                application_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                applicant_id INTEGER NOT NULL,
                application_type TEXT NOT NULL,
                answers_json TEXT NOT NULL,
                channel_id INTEGER UNIQUE,
                status TEXT NOT NULL DEFAULT 'pending',
                created_ts INTEGER NOT NULL,
                reviewed_by INTEGER,
                reviewed_ts INTEGER
            )
        """)

        for table, definitions in migrations.items():
            await _ensure_columns(db, table, definitions)

        await db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_guild_config_guild ON guild_config(guild_id)"
        )
        await db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_games_universe ON games(universe_id)"
        )
        await db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_channel_posts_game_type ON channel_posts(guild_id, universe_id, channel_type)"
        )
        await db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_claims_claim_id ON claims(claim_id)"
        )
        await db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_scouts_guild_user ON scouts(guild_id, user_id)"
        )
        await db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_exam_attempt_id ON exam_attempts(attempt_id)"
        )
        await db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_exam_attempt_user_number ON exam_attempts(guild_id, user_id, attempt_number)"
        )
        await db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_tickets_ticket_id ON tickets(ticket_id)"
        )
        await db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_tickets_channel ON tickets(channel_id)"
        )
        await db.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_talent_application_id ON talent_applications(application_id)"
        )

        await db.execute("CREATE INDEX IF NOT EXISTS idx_ccu_universe_ts ON ccu_history(universe_id, ts)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_claims_status ON claims(guild_id, universe_id, status)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_scout_events_guild_ts ON scout_events(guild_id, created_ts)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_tickets_guild_status ON tickets(guild_id, status)")
        await db.commit()

async def upsert_guild_config(guild_id: int, **kwargs: Any) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT OR IGNORE INTO guild_config (guild_id) VALUES (?)", (guild_id,))
        for key, val in kwargs.items():
            if val is not None:
                await db.execute(f"UPDATE guild_config SET {key} = ? WHERE guild_id = ?", (val, guild_id))
        await db.commit()

async def get_guild_config(guild_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM guild_config WHERE guild_id = ?", (guild_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

async def get_game(universe_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM games WHERE universe_id = ?", (universe_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

async def set_game_priority(universe_id: int, is_priority: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE games SET is_priority = ? WHERE universe_id = ?",
            (is_priority, universe_id),
        )
        await db.commit()
        return cur.rowcount > 0

async def get_priority_games() -> List[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM games WHERE is_priority = 1 ORDER BY score DESC, playing DESC LIMIT 25"
        ) as cur:
            rows = await cur.fetchall()
            return [dict(r) for r in rows]

async def upsert_game(game: Dict[str, Any]) -> Dict[str, Any]:
    now = int(time.time())
    existing = await get_game(game["universe_id"])
    playing = int(game.get("playing", 0))
    visits = int(game.get("visits", 0))

    if existing:
        peak_ccu = max(int(existing.get("peak_ccu", 0)), playing)
        first_seen_ts = existing.get("first_seen_ts") or now
        first_ccu = existing.get("first_ccu") or playing
        is_priority = existing.get("is_priority", 0)
        posted_channels = existing.get("posted_channels", "")
    else:
        peak_ccu = playing
        first_seen_ts = now
        first_ccu = playing
        is_priority = 0
        posted_channels = ""

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO games (
                universe_id, root_place_id, name, description, creator_name, creator_type,
                creator_id, genre, created_at, updated_at, visits, playing, favorites,
                upvotes, downvotes, peak_ccu, first_seen_ts, last_seen_ts, first_ccu,
                score, sp_reward, is_priority, discord_url, thumbnail_url, posted_channels
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(universe_id) DO UPDATE SET
                root_place_id=excluded.root_place_id,
                name=excluded.name,
                description=excluded.description,
                creator_name=excluded.creator_name,
                creator_type=excluded.creator_type,
                creator_id=excluded.creator_id,
                genre=excluded.genre,
                created_at=excluded.created_at,
                updated_at=excluded.updated_at,
                visits=excluded.visits,
                playing=excluded.playing,
                favorites=excluded.favorites,
                upvotes=excluded.upvotes,
                downvotes=excluded.downvotes,
                peak_ccu=excluded.peak_ccu,
                last_seen_ts=excluded.last_seen_ts,
                score=excluded.score,
                sp_reward=excluded.sp_reward,
                discord_url=COALESCE(excluded.discord_url, games.discord_url),
                thumbnail_url=COALESCE(excluded.thumbnail_url, games.thumbnail_url)
        """, (
            game["universe_id"],
            game.get("root_place_id", 0),
            game.get("name", "Unknown Game"),
            game.get("description", ""),
            game.get("creator_name", "Unknown"),
            game.get("creator_type", "User"),
            game.get("creator_id", 0),
            game.get("genre", "All"),
            game.get("created_at", ""),
            game.get("updated_at", ""),
            visits,
            playing,
            int(game.get("favorites", 0)),
            int(game.get("upvotes", 0)),
            int(game.get("downvotes", 0)),
            peak_ccu,
            first_seen_ts,
            now,
            first_ccu,
            int(game.get("score", 0)),
            int(game.get("sp_reward", 10)),
            is_priority,
            game.get("discord_url"),
            game.get("thumbnail_url"),
            posted_channels,
        ))

        await db.execute(
            "INSERT INTO ccu_history (universe_id, ccu, visits, ts) VALUES (?, ?, ?, ?)",
            (game["universe_id"], playing, visits, now),
        )
        await db.commit()

    return await get_game(game["universe_id"])
async def get_ccu_stats(universe_id: int) -> Dict[str, Any]:
    seven_days_ago = int(time.time()) - (7 * 86400)
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            """
            SELECT ccu, ts FROM ccu_history
            WHERE universe_id = ? AND ts >= ? AND ts IS NOT NULL AND ccu IS NOT NULL
            ORDER BY ts ASC
            """,
            (universe_id, seven_days_ago),
        ) as cur:
            rows = await cur.fetchall()

    if not rows:
        return {"avg_7d": 0.0, "sampled_days": 1, "trend_pct": 0.0, "history": []}

    ccus = [r[0] for r in rows]
    days = {time.strftime("%Y-%m-%d", time.gmtime(r[1])) for r in rows}
    avg_7d = sum(ccus) / len(ccus)
    first_val = ccus[0] if ccus[0] > 0 else 1
    trend_pct = ((ccus[-1] - ccus[0]) / first_val) * 100.0
    return {
        "avg_7d": round(avg_7d, 1),
        "sampled_days": max(1, len(days)),
        "trend_pct": round(trend_pct, 1),
        "history": [
            {"ts": int(row[1]), "ccu": int(row[0])}
            for row in rows[-48:]
        ],
    }

async def has_posted_in_channel(guild_id: int, universe_id: int, channel_type: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT 1 FROM channel_posts WHERE guild_id = ? AND universe_id = ? AND channel_type = ?",
            (guild_id, universe_id, channel_type),
        ) as cur:
            return (await cur.fetchone()) is not None

async def record_channel_post(
    guild_id: int, universe_id: int, channel_type: str, channel_id: int, message_id: int
) -> None:
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT OR REPLACE INTO channel_posts
            (guild_id, universe_id, channel_type, channel_id, message_id, posted_ts)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (guild_id, universe_id, channel_type, channel_id, message_id, now))
        await db.commit()

async def get_active_or_verified_claim(guild_id: int, universe_id: int) -> Optional[Dict[str, Any]]:
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT * FROM claims
            WHERE guild_id = ? AND universe_id = ?
              AND (status IN ('pending_review', 'verified') OR (status = 'active' AND expires_ts > ?))
            ORDER BY claim_id DESC LIMIT 1
            """,
            (guild_id, universe_id, now),
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

async def create_claim(
    guild_id: int, universe_id: int, scout_id: int, thread_id: int
) -> Optional[int]:
    now = int(time.time())
    expires = now + 7200
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            """
            SELECT 1 FROM claims
            WHERE guild_id = ? AND universe_id = ?
              AND (status IN ('pending_review', 'verified')
                   OR (status = 'active' AND expires_ts > ?))
            LIMIT 1
            """,
            (guild_id, universe_id, now),
        ) as cur:
            if await cur.fetchone():
                await db.rollback()
                return None
        async with db.execute(
            "SELECT COALESCE(MAX(claim_id), 0) + 1 FROM claims"
        ) as cur:
            claim_id = int((await cur.fetchone())[0])
        await db.execute(
            """
            INSERT INTO claims (
                claim_id, guild_id, universe_id, scout_id, thread_id,
                status, claimed_ts, expires_ts
            ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?)
            """,
            (claim_id, guild_id, universe_id, scout_id, thread_id, now, expires),
        )
        await db.commit()
        return claim_id

async def get_claim(claim_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM claims WHERE claim_id = ?", (claim_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

async def get_claim_by_thread(thread_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM claims WHERE thread_id = ? ORDER BY claim_id DESC LIMIT 1", (thread_id,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None

async def update_claim(claim_id: int, **kwargs: Any) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        for k, v in kwargs.items():
            await db.execute(f"UPDATE claims SET {k} = ? WHERE claim_id = ?", (v, claim_id))
        await db.commit()

async def expire_overdue_claims() -> List[Dict[str, Any]]:
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM claims WHERE status = 'active' AND expires_ts <= ?", (now,)
        ) as cur:
            expired = [dict(r) for r in await cur.fetchall()]

        for c in expired:
            await db.execute("UPDATE claims SET status = 'expired' WHERE claim_id = ?", (c["claim_id"],))
            await db.execute(
                "INSERT OR IGNORE INTO scouts (guild_id, user_id) VALUES (?, ?)",
                (c["guild_id"], c["scout_id"]),
            )
            await db.execute(
                "UPDATE scouts SET expired_count = expired_count + 1 WHERE guild_id = ? AND user_id = ?",
                (c["guild_id"], c["scout_id"]),
            )
            await db.execute(
                """
                INSERT OR IGNORE INTO scout_events
                    (guild_id, user_id, event_type, claim_id, created_ts)
                VALUES (?, ?, 'expired_claim', ?, ?)
                """,
                (c["guild_id"], c["scout_id"], c["claim_id"], now),
            )
        await db.commit()
        return expired

async def get_leaderboard(guild_id: int, limit: int = 10) -> List[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM scouts WHERE guild_id = ? ORDER BY sp DESC, verified_count DESC LIMIT ?",
            (guild_id, limit),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]

async def get_scout_stats(guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM scouts WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def submit_claim_proof(
    claim_id: int, scout_id: int, proof_text: str, proof_url: str
) -> bool:
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        cur = await db.execute(
            """
            UPDATE claims
            SET status = 'pending_review', review_type = 'proof',
                proof_text = ?, proof_url = ?
            WHERE claim_id = ? AND scout_id = ? AND status = 'active'
              AND expires_ts > ?
            """,
            (proof_text, proof_url, claim_id, scout_id, now),
        )
        await db.commit()
        return cur.rowcount == 1


async def submit_claim_group_chat(
    claim_id: int, scout_id: int, gc_name: str, gc_invite: str
) -> bool:
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        cur = await db.execute(
            """
            UPDATE claims
            SET status = 'pending_review', review_type = 'group_chat',
                gc_name = ?, gc_invite = ?, gc_submitted_ts = ?
            WHERE claim_id = ? AND scout_id = ? AND status = 'active'
              AND expires_ts > ?
            """,
            (gc_name, gc_invite, now, claim_id, scout_id, now),
        )
        await db.commit()
        return cur.rowcount == 1


async def record_interested_owner(claim_id: int) -> bool:
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT guild_id, scout_id FROM claims WHERE claim_id = ?",
            (claim_id,),
        ) as cur:
            claim = await cur.fetchone()
        if not claim:
            await db.rollback()
            return False
        await db.execute(
            "INSERT OR IGNORE INTO scouts (guild_id, user_id) VALUES (?, ?)",
            (claim["guild_id"], claim["scout_id"]),
        )
        cur = await db.execute(
            """
            INSERT OR IGNORE INTO scout_events
                (guild_id, user_id, event_type, claim_id, created_ts)
            VALUES (?, ?, 'interested_owner', ?, ?)
            """,
            (claim["guild_id"], claim["scout_id"], claim_id, now),
        )
        if cur.rowcount == 1:
            await db.execute(
                """
                UPDATE scouts SET interested_count = interested_count + 1
                WHERE guild_id = ? AND user_id = ?
                """,
                (claim["guild_id"], claim["scout_id"]),
            )
        await db.commit()
        return cur.rowcount == 1


async def review_claim(
    claim_id: int, reviewer_id: int, approve: bool
) -> Optional[Dict[str, Any]]:
    now = int(time.time())
    week_key = time.strftime("%G-W%V", time.gmtime(now))
    previous_week_key = time.strftime("%G-W%V", time.gmtime(now - 7 * 86400))
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT * FROM claims WHERE claim_id = ?", (claim_id,)
        ) as cur:
            raw_claim = await cur.fetchone()
        if not raw_claim or raw_claim["status"] != "pending_review":
            await db.rollback()
            return None

        claim = dict(raw_claim)
        sp = 0
        game_score = 0
        if approve:
            async with db.execute(
                "SELECT sp_reward, score FROM games WHERE universe_id = ?",
                (claim["universe_id"],),
            ) as cur:
                game = await cur.fetchone()
            sp = int(game["sp_reward"] if game else 10)
            game_score = int(game["score"] if game else 60)
            claim["status"] = "verified"
            claim["sp_awarded"] = sp
            await db.execute(
                """
                INSERT OR IGNORE INTO scouts (guild_id, user_id)
                VALUES (?, ?)
                """,
                (claim["guild_id"], claim["scout_id"]),
            )
            async with db.execute(
                "SELECT * FROM scouts WHERE guild_id = ? AND user_id = ?",
                (claim["guild_id"], claim["scout_id"]),
            ) as cur:
                scout = dict(await cur.fetchone())
            if scout["last_verified_week"] == week_key:
                streak = int(scout["streak_weeks"])
            elif scout["last_verified_week"] == previous_week_key:
                streak = int(scout["streak_weeks"]) + 1
            else:
                streak = 1
            await db.execute(
                """
                UPDATE scouts SET
                    sp = sp + ?,
                    verified_count = verified_count + 1,
                    total_score_sum = total_score_sum + ?,
                    score_80_plus = score_80_plus + ?,
                    score_90_plus = score_90_plus + ?,
                    streak_weeks = ?,
                    best_streak_weeks = MAX(best_streak_weeks, ?),
                    last_verified_week = ?
                WHERE guild_id = ? AND user_id = ?
                """,
                (
                    sp,
                    game_score,
                    int(game_score >= 80),
                    int(game_score >= 90),
                    streak,
                    streak,
                    week_key,
                    claim["guild_id"],
                    claim["scout_id"],
                ),
            )
            await db.execute(
                """
                INSERT OR IGNORE INTO scout_events
                    (guild_id, user_id, event_type, claim_id, amount, game_score, created_ts)
                VALUES (?, ?, 'verified_outreach', ?, ?, ?, ?)
                """,
                (
                    claim["guild_id"],
                    claim["scout_id"],
                    claim_id,
                    sp,
                    game_score,
                    now,
                ),
            )
        else:
            claim["status"] = "rejected"
            await db.execute(
                "INSERT OR IGNORE INTO scouts (guild_id, user_id) VALUES (?, ?)",
                (claim["guild_id"], claim["scout_id"]),
            )
            await db.execute(
                """
                UPDATE scouts SET rejected_count = rejected_count + 1
                WHERE guild_id = ? AND user_id = ?
                """,
                (claim["guild_id"], claim["scout_id"]),
            )

        claim["reviewed_by"] = reviewer_id
        claim["reviewed_ts"] = now
        claim["sp_awarded"] = sp
        cur = await db.execute(
            """
            UPDATE claims
            SET status = ?, sp_awarded = ?, reviewed_by = ?, reviewed_ts = ?
            WHERE claim_id = ? AND status = 'pending_review'
            """,
            (claim["status"], sp, reviewer_id, now, claim_id),
        )
        if cur.rowcount != 1:
            await db.rollback()
            return None
        await db.commit()
        claim["game_score"] = game_score
        return claim


async def get_exam_attempt_count(guild_id: int, user_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM exam_attempts WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ) as cur:
            row = await cur.fetchone()
            return int(row[0])


async def get_latest_exam_attempt(
    guild_id: int, user_id: int
) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT * FROM exam_attempts
            WHERE guild_id = ? AND user_id = ?
            ORDER BY attempt_number DESC
            LIMIT 1
            """,
            (guild_id, user_id),
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def create_exam_attempt(
    guild_id: int, user_id: int, score: int, total_questions: int, passed: bool
) -> Optional[Dict[str, Any]]:
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT COUNT(*) FROM exam_attempts WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ) as cur:
            attempt_number = int((await cur.fetchone())[0]) + 1
        if attempt_number > 2:
            await db.rollback()
            return None
        async with db.execute(
            "SELECT COALESCE(MAX(attempt_id), 0) + 1 FROM exam_attempts"
        ) as cur:
            attempt_id = int((await cur.fetchone())[0])
        await db.execute(
            """
            INSERT INTO exam_attempts
                (attempt_id, guild_id, user_id, attempt_number, score, total_questions, status, created_ts)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                attempt_id,
                guild_id,
                user_id,
                attempt_number,
                score,
                total_questions,
                "pending_approval" if passed else "failed",
                now,
            ),
        )
        await db.commit()
        return {
            "attempt_id": attempt_id,
            "attempt_number": attempt_number,
            "score": score,
            "total_questions": total_questions,
            "status": "pending_approval" if passed else "failed",
        }


async def get_exam_attempt(attempt_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM exam_attempts WHERE attempt_id = ?", (attempt_id,)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def review_exam_attempt(
    attempt_id: int, reviewer_id: int, approve: bool
) -> Optional[Dict[str, Any]]:
    now = int(time.time())
    status = "approved" if approve else "denied"
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT * FROM exam_attempts WHERE attempt_id = ?", (attempt_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row or row["status"] != "pending_approval":
            await db.rollback()
            return None
        cur = await db.execute(
            """
            UPDATE exam_attempts SET status = ?, reviewed_by = ?, reviewed_ts = ?
            WHERE attempt_id = ? AND status = 'pending_approval'
            """,
            (status, reviewer_id, now, attempt_id),
        )
        if cur.rowcount != 1:
            await db.rollback()
            return None
        await db.commit()
        result = dict(row)
        result.update(status=status, reviewed_by=reviewer_id, reviewed_ts=now)
        return result


async def reset_exam_approval(attempt_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE exam_attempts
            SET status = 'pending_approval', reviewed_by = NULL, reviewed_ts = NULL
            WHERE attempt_id = ? AND status = 'approved'
            """,
            (attempt_id,),
        )
        await db.commit()


async def create_ticket(
    guild_id: int,
    channel_id: int,
    opener_id: int,
    ticket_type: str,
    **details: Any,
) -> int:
    now = int(time.time())
    allowed = {
        "game_link", "universe_id", "ccu", "visits", "revenue", "asking_price"
    }
    values = {key: details.get(key) for key in allowed}
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT COALESCE(MAX(ticket_id), 0) + 1 FROM tickets"
        ) as cur:
            ticket_id = int((await cur.fetchone())[0])
        await db.execute(
            """
            INSERT INTO tickets (
                ticket_id, guild_id, channel_id, opener_id, ticket_type, created_ts,
                game_link, universe_id, ccu, visits, revenue, asking_price
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ticket_id, guild_id, channel_id, opener_id, ticket_type, now,
                values["game_link"], values["universe_id"], values["ccu"],
                values["visits"], values["revenue"], values["asking_price"],
            ),
        )
        await db.commit()
        return ticket_id


async def get_ticket_by_channel(channel_id: int) -> Optional[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM tickets WHERE channel_id = ?", (channel_id,)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def update_ticket(ticket_id: int, **kwargs: Any) -> None:
    allowed = {
        "status", "claimed_by", "closed_ts", "transcript_path",
        "asking_price", "revenue", "ccu", "visits", "game_link", "universe_id",
    }
    updates = [(key, value) for key, value in kwargs.items() if key in allowed]
    if not updates:
        return
    assignments = ", ".join(f"{key} = ?" for key, _ in updates)
    values = [value for _, value in updates]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            f"UPDATE tickets SET {assignments} WHERE ticket_id = ?",
            (*values, ticket_id),
        )
        await db.commit()


async def get_ticket_panel_message_id(guild_id: int) -> Optional[int]:
    cfg = await get_guild_config(guild_id)
    return cfg.get("ticket_panel_message_id") if cfg else None


async def set_ticket_panel_message_id(guild_id: int, message_id: int) -> None:
    await upsert_guild_config(guild_id, ticket_panel_message_id=message_id)


async def get_daily_scout_report(guild_id: int, since_ts: int) -> Dict[str, Any]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT
                COALESCE(SUM(sp_awarded), 0) AS sp_awarded,
                COUNT(*) AS verified_count
            FROM claims
            WHERE guild_id = ? AND status = 'verified' AND reviewed_ts >= ?
            """,
            (guild_id, since_ts),
        ) as cur:
            verified = dict(await cur.fetchone())
        async with db.execute(
            """
            SELECT COUNT(*) FROM claims
            WHERE guild_id = ? AND status = 'expired' AND expires_ts >= ?
            """,
            (guild_id, since_ts),
        ) as cur:
            expired_count = int((await cur.fetchone())[0])
        async with db.execute(
            """
            SELECT COUNT(*) FROM claims
            WHERE guild_id = ? AND gc_submitted_ts >= ?
            """,
            (guild_id, since_ts),
        ) as cur:
            interested_count = int((await cur.fetchone())[0])
        async with db.execute(
            """
            SELECT * FROM scouts WHERE guild_id = ?
            ORDER BY sp DESC, verified_count DESC LIMIT 10
            """,
            (guild_id,),
        ) as cur:
            top_scouts = [dict(row) for row in await cur.fetchall()]
    return {
        "sp_awarded": int(verified["sp_awarded"]),
        "verified_count": int(verified["verified_count"]),
        "expired_count": expired_count,
        "interested_count": interested_count,
        "top_scouts": top_scouts,
    }


async def get_discovery_report(
    guild_id: int, since_ts: Optional[int] = None
) -> Dict[str, int]:
    where = "guild_id = ? AND channel_type IN ('games', 'new-games', 'rising-games')"
    params: List[Any] = [guild_id]
    if since_ts is not None:
        where += " AND posted_ts >= ?"
        params.append(since_ts)
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            f"""
            SELECT
                SUM(CASE WHEN channel_type = 'games' THEN 1 ELSE 0 END),
                SUM(CASE WHEN channel_type = 'new-games' THEN 1 ELSE 0 END),
                SUM(CASE WHEN channel_type = 'rising-games' THEN 1 ELSE 0 END)
            FROM channel_posts WHERE {where}
            """,
            params,
        ) as cur:
            placements = await cur.fetchone()
        if since_ts is None:
            async with db.execute("SELECT COUNT(DISTINCT universe_id) FROM games") as cur:
                unique_games = int((await cur.fetchone())[0] or 0)
        else:
            async with db.execute(
                "SELECT COUNT(DISTINCT universe_id) FROM games WHERE first_seen_ts >= ?",
                (since_ts,),
            ) as cur:
                unique_games = int((await cur.fetchone())[0] or 0)
    return {
        "unique_games": unique_games,
        "games_placements": int(placements[0] or 0),
        "new_games_placements": int(placements[1] or 0),
        "rising_games_placements": int(placements[2] or 0),
    }


async def get_channel_posts(
    universe_id: int, guild_id: Optional[int] = None
) -> List[Dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if guild_id is None:
            query = "SELECT * FROM channel_posts WHERE universe_id = ?"
            params = (universe_id,)
        else:
            query = "SELECT * FROM channel_posts WHERE universe_id = ? AND guild_id = ?"
            params = (universe_id, guild_id)
        async with db.execute(query, params) as cur:
            return [dict(row) for row in await cur.fetchall()]


async def set_talent_panels(
    guild_id: int,
    welcome_channel_id: int,
    apply_channel_id: int,
    apply_panel_message_id: int,
) -> None:
    await upsert_guild_config(
        guild_id,
        welcome_channel_id=welcome_channel_id,
        apply_channel_id=apply_channel_id,
        apply_panel_message_id=apply_panel_message_id,
    )


async def create_talent_application(
    guild_id: int,
    applicant_id: int,
    application_type: str,
    answers: Dict[str, str],
    channel_id: int,
) -> int:
    import json

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT COALESCE(MAX(application_id), 0) + 1 FROM talent_applications"
        ) as cur:
            application_id = int((await cur.fetchone())[0])
        await db.execute(
            """
            INSERT INTO talent_applications
                (application_id, guild_id, applicant_id, application_type,
                 answers_json, channel_id, created_ts)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                application_id,
                guild_id,
                applicant_id,
                application_type,
                json.dumps(answers, ensure_ascii=False),
                channel_id,
                int(time.time()),
            ),
        )
        await db.commit()
        return application_id


async def get_talent_application(application_id: int) -> Optional[Dict[str, Any]]:
    import json

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM talent_applications WHERE application_id = ?",
            (application_id,),
        ) as cur:
            row = await cur.fetchone()
            if not row:
                return None
            result = dict(row)
            result["answers"] = json.loads(result.pop("answers_json"))
            return result


async def get_approved_talent_applications(
    applicant_id: int,
) -> List[Dict[str, Any]]:
    import json

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """
            SELECT application_type, answers_json
            FROM talent_applications
            WHERE applicant_id = ? AND status = 'approved'
            ORDER BY reviewed_ts, application_id
            """,
            (applicant_id,),
        ) as cur:
            rows = await cur.fetchall()
    return [
        {
            "application_type": row["application_type"],
            "answers": json.loads(row["answers_json"]),
        }
        for row in rows
    ]


async def review_talent_application(
    application_id: int, reviewer_id: int, approved: bool
) -> Optional[Dict[str, Any]]:
    status = "approved" if approved else "denied"
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
            "SELECT * FROM talent_applications WHERE application_id = ?",
            (application_id,),
        ) as cur:
            row = await cur.fetchone()
        if not row or row["status"] != "pending":
            await db.rollback()
            return None
        cur = await db.execute(
            """
            UPDATE talent_applications
            SET status = ?, reviewed_by = ?, reviewed_ts = ?
            WHERE application_id = ? AND status = 'pending'
            """,
            (status, reviewer_id, now, application_id),
        )
        if cur.rowcount != 1:
            await db.rollback()
            return None
        await db.commit()
        result = dict(row)
        import json
        result["answers"] = json.loads(result.pop("answers_json"))
        result.update(status=status, reviewed_by=reviewer_id, reviewed_ts=now)
        return result


async def delete_unsubmitted_talent_application(application_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM talent_applications WHERE application_id = ? AND status = 'pending'",
            (application_id,),
        )
        await db.commit()


async def set_talenthub_server_panels(
    guild_id: int,
    open_positions_message_id: Optional[int] = None,
    eternal_role_channel_id: Optional[int] = None,
    eternal_role_panel_message_id: Optional[int] = None,
) -> None:
    updates = {}
    if open_positions_message_id is not None:
        updates["open_positions_message_id"] = open_positions_message_id
    if eternal_role_channel_id is not None:
        updates["eternal_role_channel_id"] = eternal_role_channel_id
    if eternal_role_panel_message_id is not None:
        updates["eternal_role_panel_message_id"] = eternal_role_panel_message_id
    if updates:
        await upsert_guild_config(guild_id, **updates)
