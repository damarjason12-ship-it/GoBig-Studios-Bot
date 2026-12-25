"""SQLite persistence for GoBig Studios Bot's setup state."""
import aiosqlite

DB_PATH = "gobig_studios.db"


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS guild_setup (
                guild_id INTEGER PRIMARY KEY,
                category_id INTEGER,
                trial_role_id INTEGER,
                game_access_role_id INTEGER,
                trainer_role_id INTEGER,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()


async def save_guild_setup(
    guild_id: int,
    category_id: int,
    trial_role_id: int,
    game_access_role_id: int,
    trainer_role_id: int,
) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO guild_setup (
                guild_id, category_id, trial_role_id,
                game_access_role_id, trainer_role_id, updated_at
            )
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(guild_id) DO UPDATE SET
                category_id = excluded.category_id,
                trial_role_id = excluded.trial_role_id,
                game_access_role_id = excluded.game_access_role_id,
                trainer_role_id = excluded.trainer_role_id,
                updated_at = CURRENT_TIMESTAMP
        """, (
            guild_id, category_id, trial_role_id,
            game_access_role_id, trainer_role_id,
        ))
        await db.commit()
