import datetime
import json
import discord
from urllib.parse import quote
from typing import Dict, Any


def get_scout_rank(sp: int) -> str:
    if sp >= 1000:
        return "Elite"
    if sp >= 400:
        return "Gold"
    if sp >= 150:
        return "Silver"
    return "Bronze"


def _fmt_date(iso_str: str, short: bool = False) -> str:
    if not iso_str:
        return "Unknown"
    try:
        dt = datetime.datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if short:
            return dt.strftime("%b %d, %Y")
        return dt.strftime("%B %d, %Y")
    except Exception:
        return iso_str[:10]


def build_discovery_embed(
    game: Dict[str, Any],
    ccu_stats: Dict[str, Any],
    channel_type: str = "games",
) -> discord.Embed:
    uid = game["universe_id"]
    place_id = game.get("root_place_id") or uid
    name = game.get("name", "Unknown Game")
    score = game.get("score", 50)
    sp = game.get("sp_reward", 10)
    playing = int(game.get("playing", 0))
    visits = int(game.get("visits", 0))
    upvotes = int(game.get("upvotes", 0))
    downvotes = int(game.get("downvotes", 0))
    total_votes = upvotes + downvotes
    like_ratio = (upvotes / total_votes * 100.0) if total_votes > 0 else None
    like_ratio_text = f"{like_ratio:.1f}%" if like_ratio is not None else "N/A"
    favorites = int(game.get("favorites", 0))
    peak_ccu = max(int(game.get("peak_ccu", 0)), playing)
    avg_7d = ccu_stats.get("avg_7d", float(playing))
    sampled_days = ccu_stats.get("sampled_days", 1)
    first_ccu = int(game.get("first_ccu") or playing)
    prob_1k = game.get("prob_1k", 15)

    created_long = _fmt_date(game.get("created_at", ""), short=False)
    updated_short = _fmt_date(game.get("updated_at", ""), short=True)

    roblox_url = f"https://www.roblox.com/games/{place_id}"
    romonitor_url = f"https://romonitorstats.com/experience/{place_id}/"
    discord_link = game.get("discord_url") or "Not linked"
    discord_display = f"[Join Discord]({discord_link})" if game.get("discord_url") else "Not linked"

    meets_ccu_threshold = playing >= 500
    meets_visit_threshold = visits < 250_000
    is_sweet_spot = meets_visit_threshold and meets_ccu_threshold
    if game.get("is_priority"):
        tag_line = "⭐ **PRIORITY ACQUISITION LEAD!**"
        color = discord.Color.gold()
    elif channel_type == "rising-games" or is_sweet_spot:
        tag_line = "📈 **Rising Discovery!**"
        color = discord.Color.brand_green()
    elif channel_type == "new-games":
        tag_line = "🎮 **New Just Released Discovery!**"
        color = discord.Color.blurple()
    else:
        tag_line = "🎮 **Game Discovery!**"
        color = discord.Color.dark_teal()

    if is_sweet_spot:
        surge_title = f"🔮 GoBig Target reached {playing:,} players (<250K visits)"
    elif playing >= 300:
        surge_title = f"🔮 Surge pick reached {playing:,} players"
    else:
        surge_title = f"🔮 Early signal detected at {playing:,} players"

    surge_desc = (
        f"Tracked from ~{first_ccu:,} players with an estimated **{prob_1k}% chance** to pass 1K CCU. "
        f"GoBig prioritizes games under 250K visits with 500+ active players."
    )

    header_block = (
        f"{tag_line}\n"
        f"**Score:** {score}/100 · **Verified Outreach Reward:** {sp} SP\n"
        f"📅 **Created:** {created_long}\n"
        f"🎯 **Universe ID:** `{uid}`\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"**{surge_title}**\n"
        f"{surge_desc}"
    )

    embed = discord.Embed(
        title=name,
        url=roblox_url,
        description=header_block,
        color=color,
        timestamp=datetime.datetime.now(datetime.timezone.utc),
    )

    embed.add_field(
        name="📊 Current Stats",
        value=(
            f"👥 **Players Online:** {playing:,}\n"
            f"👀 **Total Visits:** {visits:,}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━"
        ),
        inline=False,
    )

    embed.add_field(
        name="👍 Ratings",
        value=(
            f"Upvotes: **{upvotes:,}** | Downvotes: **{downvotes:,}**\n"
            f"Like Ratio: **{like_ratio_text}**\n"
            f"━━━━━━━━━━━━━━━━━━━━━━"
        ),
        inline=False,
    )

    embed.add_field(
        name="🔗 Links",
        value=(
            f"**Roblox:** [Open Experience]({roblox_url})\n"
            f"**Discord:** {discord_display}\n"
            f"**RoMonitor:** [View Stats]({romonitor_url})"
        ),
        inline=False,
    )

    embed.add_field(
        name="Game Signals",
        value=(
            f"500+ CCU threshold: **{'Yes' if meets_ccu_threshold else 'No'}**\n"
            f"Under 250K visits: **{'Yes' if meets_visit_threshold else 'No'}**\n"
            f"Combined target fit: **{'Yes' if is_sweet_spot else 'No'}**\n"
            f"1K CCU growth prediction: **{prob_1k}%**\n"
            f"7-day CCU trend: **{ccu_stats.get('trend_pct', 0.0):+.1f}%**\n"
            f"All-time peak CCU (tracked): **{peak_ccu:,}**\n"
            f"Avg CCU (7d, {sampled_days} sampled days): **{avg_7d}**"
        ),
        inline=True,
    )

    embed.add_field(
        name="Engagement",
        value=(
            f"Favorites: **{favorites:,}**\n"
            f"Rating: **{like_ratio_text}**\n"
            f"Likes: **{upvotes:,}** | Dislikes: **{downvotes:,}**"
        ),
        inline=True,
    )

    embed.add_field(
        name="Metadata",
        value=(
            f"Genre: **{game.get('genre', 'All')}**\n"
            f"Creator: **{game.get('creator_name', 'Unknown')}**\n"
            f"Updated: **{updated_short}**"
        ),
        inline=False,
    )

    if game.get("thumbnail_url"):
        embed.set_thumbnail(url=game["thumbnail_url"])

    history = ccu_stats.get("history") or []
    labels = [
        datetime.datetime.fromtimestamp(item["ts"], datetime.timezone.utc).strftime("%m/%d")
        for item in history
    ]
    values = [int(item["ccu"]) for item in history]
    if not values:
        labels = ["Now"]
        values = [playing]
    chart = {
        "type": "line",
        "data": {
            "labels": labels,
            "datasets": [{
                "label": "Concurrent Players",
                "data": values,
                "borderColor": "#5865F2",
                "backgroundColor": "rgba(88, 101, 242, 0.18)",
                "fill": True,
                "pointRadius": 2,
                "tension": 0.3,
            }],
        },
        "options": {
            "plugins": {"legend": {"display": False}},
            "scales": {"y": {"beginAtZero": True}},
        },
    }
    chart_url = (
        "https://quickchart.io/chart?width=900&height=300&backgroundColor=white&c="
        + quote(json.dumps(chart, separators=(",", ":")))
    )
    embed.set_image(url=chart_url)

    embed.set_footer(
        text=f"GoBig Studios Game Finder • {channel_type} • Discover Amazing Games"
    )
    return embed
