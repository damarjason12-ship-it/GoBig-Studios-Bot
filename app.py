"""GoBig Studios Bot - initial foundation."""
import asyncio
import os
import logging

import discord
from discord.ext import commands
from dotenv import load_dotenv

import database
from setup_manager import setup_guild

load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("gobig")

TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
GUILD_ID_RAW = os.getenv("GUILD_ID", "").strip()

intents = discord.Intents.default()
intents.guilds = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)
_setup_lock = asyncio.Lock()
_setup_complete: set[int] = set()


@bot.event
async def on_ready():
    if bot.user is None:
        return

    log.info("Logged in as %s (ID: %s)", bot.user, bot.user.id)

    async with _setup_lock:
        await database.init_db()

        target_guild_id = int(GUILD_ID_RAW) if GUILD_ID_RAW else None
        guilds = [
            guild for guild in bot.guilds
            if target_guild_id is None or guild.id == target_guild_id
        ]

        for guild in guilds:
            if guild.id in _setup_complete:
                continue
            try:
                result = await setup_guild(guild)
                roles = result["roles"]
                channels = result["channels"]

                from database import save_guild_setup
                await save_guild_setup(
                    guild.id,
                    result["category"].id,
                    roles["Trial"].id,
                    roles["Game Bot Access"].id,
                    roles["Trainer"].id,
                )

                _setup_complete.add(guild.id)
                log.info(
                    "Server setup complete for %s (%s). Roles: %s. Channels: %s",
                    guild.name,
                    guild.id,
                    ", ".join(f"{name}={role.id}" for name, role in roles.items()),
                    ", ".join(f"{name}={channel.id}" for name, channel in channels.items()),
                )
            except discord.Forbidden:
                log.exception(
                    "Missing permissions in %s. Give the bot Manage Roles and "
                    "Manage Channels, and move its highest role above the roles "
                    "it must manage.",
                    guild.name,
                )
            except Exception:
                log.exception("Setup failed for server %s (%s)", guild.name, guild.id)


@bot.command(name="ping")
async def ping(ctx: commands.Context):
    await ctx.reply(f"Pong! `{round(bot.latency * 1000)} ms`")


if __name__ == "__main__":
    if not TOKEN or TOKEN == "PASTE_YOUR_BOT_TOKEN_HERE":
        raise RuntimeError(
            "DISCORD_TOKEN is missing. Add it to .env or your hosting environment."
        )
    bot.run(TOKEN)
