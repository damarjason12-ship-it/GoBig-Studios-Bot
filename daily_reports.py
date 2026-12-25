import time
import logging

import discord

import database as db
from embeds import get_scout_rank

logger = logging.getLogger("gobig.reports")


async def post_daily_reports(guild: discord.Guild) -> None:
    cfg = await db.get_guild_config(guild.id) or {}
    channel = guild.get_channel(cfg.get("staff_reports_channel_id") or 0)
    if not isinstance(channel, discord.TextChannel):
        logger.error("Staff report channel missing in guild %s", guild.id)
        return

    since = int(time.time()) - 86400
    stats = await db.get_daily_scout_report(guild.id, since)
    top_lines = []
    for index, scout in enumerate(stats["top_scouts"], start=1):
        attempts = (
            scout["verified_count"]
            + scout["expired_count"]
            + scout["rejected_count"]
        )
        reliability = (
            f"{scout['verified_count'] / attempts * 100.0:.1f}%"
            if attempts
            else "N/A"
        )
        average_score = (
            scout["total_score_sum"] / scout["verified_count"]
            if scout["verified_count"]
            else 0.0
        )
        top_lines.append(
            f"**{index}.** <@{scout['user_id']}> — {scout['sp']:,} SP "
            f"(**{get_scout_rank(scout['sp'])}**); avg score {average_score:.1f}; "
            f"80+: {scout['score_80_plus']}, 90+: {scout['score_90_plus']}; "
            f"reliability {reliability}; streak {scout['streak_weeks']}w"
        )

    performance = discord.Embed(
        title="📊 Scout Performance Report — Last 24 Hours",
        description="\n".join(top_lines) if top_lines else "No scout activity recorded.",
        color=discord.Color.blurple(),
        timestamp=discord.utils.utcnow(),
    )
    performance.add_field(
        name="Activity",
        value=(
            f"SP awarded: **{stats['sp_awarded']:,}**\n"
            f"Verified outreaches: **{stats['verified_count']}**\n"
            f"Expired claims: **{stats['expired_count']}**\n"
            f"Interested owners / group chats: **{stats['interested_count']}**"
        ),
        inline=False,
    )
    performance.set_footer(text="Top 10 scouts are ranked by lifetime SP.")

    recent = await db.get_discovery_report(guild.id, since)
    overall = await db.get_discovery_report(guild.id)
    summary = discord.Embed(
        title="🔎 Bot Discovery Summary — Last 24 Hours & Overall",
        color=discord.Color.brand_green(),
        timestamp=discord.utils.utcnow(),
    )
    summary.add_field(
        name="Last 24 Hours",
        value=(
            f"Unique games found: **{recent['unique_games']}**\n"
            f"#games placements: **{recent['games_placements']}**\n"
            f"#new-games placements: **{recent['new_games_placements']}**\n"
            f"#rising-games placements: **{recent['rising_games_placements']}**"
        ),
        inline=True,
    )
    summary.add_field(
        name="Overall",
        value=(
            f"Unique games found: **{overall['unique_games']}**\n"
            f"#games placements: **{overall['games_placements']}**\n"
            f"#new-games placements: **{overall['new_games_placements']}**\n"
            f"#rising-games placements: **{overall['rising_games_placements']}**"
        ),
        inline=True,
    )
    await channel.send(embeds=[performance, summary])
