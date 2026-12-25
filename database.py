import aiosqlite
import time
from typing import Optional, List, Dict, Any

DB_PATH = "gobig.db"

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
                thread_maker_channel_id INTEGER
            )
        """)

        try:
            await db.execute("ALTER TABLE guild_config ADD COLUMN thread_maker_channel_id INTEGER")
        except Exception:
            pass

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

        await db.execute("CREATE INDEX IF NOT EXISTS idx_ccu_universe_ts ON ccu_history(universe_id, ts)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_claims_status ON claims(guild_id, universe_id, status)")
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
            "SELECT ccu, ts FROM ccu_history WHERE universe_id = ? AND ts >= ? ORDER BY ts ASC",
            (universe_id, seven_days_ago),
        ) as cur:
            rows = await cur.fetchall()

    if not rows:
        return {"avg_7d": 0.0, "sampled_days": 1, "trend_pct": 0.0}

    ccus = [r[0] for r in rows]
    days = {time.strftime("%Y-%m-%d", time.gmtime(r[1])) for r in rows}
    avg_7d = sum(ccus) / len(ccus)
    first_val = ccus[0] if ccus[0] > 0 else 1
    trend_pct = ((ccus[-1] - ccus[0]) / first_val) * 100.0
    return {
        "avg_7d": round(avg_7d, 1),
        "sampled_days": max(1, len(days)),
        "trend_pct": round(trend_pct, 1),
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

async def create_claim(guild_id: int, universe_id: int, scout_id: int, thread_id: int) -> int:
    now = int(time.time())
    expires = now + 7200
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            INSERT INTO claims (guild_id, universe_id, scout_id, thread_id, status, claimed_ts, expires_ts)
            VALUES (?, ?, ?, ?, 'active', ?, ?)
            """,
            (guild_id, universe_id, scout_id, thread_id, now, expires),
        )
        await db.commit()
        return cur.lastrowid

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
        await db.commit()
        return expired

async def award_verified_outreach(guild_id: int, user_id: int, sp: int, game_score: int) -> None:
    week_key = time.strftime("%Y-W%W", time.gmtime())
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("INSERT OR IGNORE INTO scouts (guild_id, user_id) VALUES (?, ?)", (guild_id, user_id))
        async with db.execute("SELECT * FROM scouts WHERE guild_id = ? AND user_id = ?", (guild_id, user_id)) as cur:
            scout = dict(await cur.fetchone())

        streak = scout["streak_weeks"]
        if scout["last_verified_week"] != week_key:
            streak = streak + 1
        best_streak = max(scout["best_streak_weeks"], streak)

        await db.execute(
            """
            UPDATE scouts SET
                sp = sp + ?,
                verified_count = verified_count + 1,
                total_score_sum = total_score_sum + ?,
                score_80_plus = score_80_plus + ?,
                score_90_plus = score_90_plus + ?,
                streak_weeks = ?,
                best_streak_weeks = ?,
                last_verified_week = ?
            WHERE guild_id = ? AND user_id = ?
            """,
            (
                sp,
                game_score,
                1 if game_score >= 80 else 0,
                1 if game_score >= 90 else 0,
                streak,
                best_streak,
                week_key,
                guild_id,
                user_id,
            ),
        )
        await db.commit()

async def increment_interested_count(guild_id: int, user_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT OR IGNORE INTO scouts (guild_id, user_id) VALUES (?, ?)", (guild_id, user_id))
        await db.execute(
            "UPDATE scouts SET interested_count = interested_count + 1 WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        )
        await db.commit()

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
