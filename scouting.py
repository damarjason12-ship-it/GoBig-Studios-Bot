import re
import time
import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional

import database as db
from embeds import get_scout_rank

ROBLOX_URL_RE = re.compile(r"roblox\.com/games/(\d+)", re.IGNORECASE)


def has_scout_access(member: discord.Member, cfg: dict) -> bool:
    if member.guild_permissions.administrator:
        return True
    access_role_id = cfg.get("access_role_id")
    if access_role_id and any(r.id == access_role_id for r in member.roles):
        return True
    return False


async def resolve_place_to_game(session: aiohttp.ClientSession, place_id: int) -> Optional[dict]:
    try:
        async with session.get(
            f"https://apis.roblox.com/universes/v1/places/{place_id}/universe",
            timeout=aiohttp.ClientTimeout(total=12),
        ) as resp:
            if resp.status != 200:
                return None
            data = await resp.json()
            uid = data.get("universeId")
            if not uid:
                return None
    except Exception:
        return None

    from roblox_scanner import RobloxScanner
    scanner = RobloxScanner()
    games = await scanner.fetch_universe_details(session, [uid])
    if not games:
        return None
    return await db.upsert_game(games[0])


def build_thread_welcome(game: dict, scout: discord.Member, expires_ts: int) -> list[discord.Embed]:
    place_id = game.get("root_place_id") or game["universe_id"]
    roblox_url = f"https://www.roblox.com/games/{place_id}"
    clean_name = game.get("name", "GAME NAME").upper()

    info_embed = discord.Embed(
        title=f"🦍 Scouting Thread: {game.get('name')}",
        url=roblox_url,
        description=(
            f"**Claimed by:** {scout.mention}\n"
            f"**Expires:** <t:{expires_ts}:R> (2-hour window)\n"
            f"**Potential Reward:** **{game.get('sp_reward', 10)} SP** (awarded after Admin proof approval)\n"
            f"**Creator:** `{game.get('creator_name')}` ({game.get('creator_type')})\n"
            f"**Live CCU:** `{game.get('playing', 0):,}` | **Visits:** `{game.get('visits', 0):,}`\n"
            f"**Discord Link:** {game.get('discord_url') or 'Check game description / group'}"
        ),
        color=discord.Color.blurple(),
    )

    prompts_embed = discord.Embed(
        title="💬 GoBig Studios Outreach Templates",
        description=(
            "**1️⃣ Initial Message (Copy & Send):**\n"
            f"```Hey, hope you're doing well!\n\nI'm reaching out from GoBig Studios with a business inquiry regarding your game.\n\n{roblox_url}\n\nLet me know when you're free to chat!\n\n— GoBig Studios```"
            "**2️⃣ When Owner Responds:**\n"
            "```Would you be open to talking about a potential deal?\n\nWe could:\n• Buy a percentage of the game\n• Fully buy out the game\n• Partner with you and manage LiveOps for a percentage\n\nIf you're open to hearing an offer, add me back and we can make a group chat. We'd just need to look at some of the stats first.```"
            "**3️⃣ Follow-Up (After 1–3 Days):**\n"
            "```Hey! Just following up. Would you be open to discussing a potential deal regarding your game?```"
            f"**Group Chat Name Format:** `{clean_name} x GOBIG`"
        ),
        color=discord.Color.dark_teal(),
    )
    return [info_embed, prompts_embed]


class ProofModal(discord.ui.Modal, title="Submit Outreach Proof"):
    proof_note = discord.ui.TextInput(
        label="How did you contact the owner?",
        placeholder="e.g., Messaged owner @Username on Discord / Roblox messages",
        required=True,
        max_length=300,
    )
    proof_link = discord.ui.TextInput(
        label="Screenshot / Image URL (or paste message)",
        placeholder="https://cdn.discordapp.com/... or screenshot link",
        required=True,
        max_length=500,
    )

    def __init__(self, claim_id: int) -> None:
        super().__init__()
        self.claim_id = claim_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        claim = await db.get_claim(self.claim_id)
        if not claim:
            await interaction.response.send_message("❌ Claim record not found.", ephemeral=True)
            return
        if claim["scout_id"] != interaction.user.id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Only the scout who claimed this game can submit proof.", ephemeral=True)
            return

        await db.update_claim(
            self.claim_id,
            status="pending_review",
            proof_text=str(self.proof_note.value),
            proof_url=str(self.proof_link.value),
        )

        game = await db.get_game(claim["universe_id"])
        cfg = await db.get_guild_config(interaction.guild_id) or {}
        staff_ch_id = cfg.get("staff_reports_channel_id")
        staff_ch = interaction.guild.get_channel(staff_ch_id) if staff_ch_id else None

        await interaction.response.send_message(
            "✅ **Outreach proof submitted!** An admin will review it shortly to award your Scout Points.",
        )

        if isinstance(staff_ch, discord.TextChannel) and game:
            review_embed = discord.Embed(
                title="📩 New Outreach Proof Pending Review",
                description=(
                    f"**Claim ID:** `claim_id={self.claim_id}`\n"
                    f"**Scout:** <@{claim['scout_id']}>\n"
                    f"**Game:** {game.get('name')} (`{game['universe_id']}`)\n"
                    f"**Score:** {game.get('score')}/100 · **Reward:** **{game.get('sp_reward')} SP**\n"
                    f"**Method:** {self.proof_note.value}\n"
                    f"**Proof:** {self.proof_link.value}\n"
                    f"**Thread:** <#{claim['thread_id']}>"
                ),
                color=discord.Color.orange(),
            )
            await staff_ch.send(embed=review_embed, view=AdminProofReviewView(self.claim_id))


class GroupChatModal(discord.ui.Modal, title="Submit Interested Group Chat"):
    gc_name = discord.ui.TextInput(
        label="Group Chat Name (GAME NAME x GOBIG)",
        placeholder="e.g., INFINITY HATCHERS x GOBIG",
        required=True,
        max_length=120,
    )
    gc_invite = discord.ui.TextInput(
        label="Group Chat Invite / Owner Contact Info",
        placeholder="Paste invite link or group chat details",
        required=True,
        max_length=400,
    )

    def __init__(self, claim_id: int) -> None:
        super().__init__()
        self.claim_id = claim_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        claim = await db.get_claim(self.claim_id)
        if not claim:
            await interaction.response.send_message("❌ Claim record not found.", ephemeral=True)
            return

        await db.update_claim(
            self.claim_id,
            gc_name=str(self.gc_name.value),
            gc_invite=str(self.gc_invite.value),
        )
        await db.increment_interested_count(interaction.guild_id, claim["scout_id"])

        game = await db.get_game(claim["universe_id"])
        cfg = await db.get_guild_config(interaction.guild_id) or {}
        staff_ch_id = cfg.get("staff_reports_channel_id")
        staff_ch = interaction.guild.get_channel(staff_ch_id) if staff_ch_id else None

        await interaction.response.send_message(
            f"🤝 **Group Chat logged!** (`{self.gc_name.value}`) — Acquisition team has been alerted.",
        )

        if isinstance(staff_ch, discord.TextChannel) and game:
            gc_embed = discord.Embed(
                title="🤝 Interested Owner — Group Chat Created!",
                description=(
                    f"**Scout:** <@{claim['scout_id']}>\n"
                    f"**Game:** {game.get('name')} (`{game['universe_id']}`)\n"
                    f"**GC Name:** `{self.gc_name.value}`\n"
                    f"**Invite / Details:** {self.gc_invite.value}\n"
                    f"**Thread:** <#{claim['thread_id']}>"
                ),
                color=discord.Color.brand_green(),
            )
            await staff_ch.send(embed=gc_embed)


class AdminProofReviewView(discord.ui.View):
    def __init__(self, claim_id: int = 0) -> None:
        super().__init__(timeout=None)
        self.claim_id = claim_id

    def _extract_claim_id(self, interaction: discord.Interaction) -> int:
        if self.claim_id:
            return self.claim_id
        if interaction.message and interaction.message.embeds:
            desc = interaction.message.embeds[0].description or ""
            m = re.search(r"claim_id=(\d+)", desc)
            if m:
                return int(m.group(1))
        return 0

    @discord.ui.button(label="Approve (+SP)", style=discord.ButtonStyle.success, custom_id="gobig_approve_proof")
    async def approve_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return

        cid = self._extract_claim_id(interaction)
        claim = await db.get_claim(cid)
        if not claim or claim["status"] == "verified":
            await interaction.response.send_message("⚠️ Already reviewed or invalid claim.", ephemeral=True)
            return

        game = await db.get_game(claim["universe_id"])
        sp = int(game.get("sp_reward", 10)) if game else 10
        g_score = int(game.get("score", 60)) if game else 60

        await db.update_claim(
            cid,
            status="verified",
            sp_awarded=sp,
            reviewed_by=interaction.user.id,
            reviewed_ts=int(time.time()),
        )
        await db.award_verified_outreach(interaction.guild_id, claim["scout_id"], sp, g_score)
await interaction.response.edit_message(
content=f"✅ Approved by {interaction.user.mention} — Awarded +{sp} SP to <@{claim['scout_id']}>!",
view=None,
)
thread = interaction.guild.get_thread(claim["thread_id"])
if isinstance(thread, discord.Thread):
await thread.send(f"🎉 Outreach Verified by {interaction.user.mention}! You earned +{sp} SP.")
@discord.ui.button(label="Reject (0 SP)", style=discord.ButtonStyle.danger, custom_id="gobig_reject_proof")
async def reject_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
if not interaction.user.guild_permissions.administrator:
await interaction.response.send_message("❌ Admins only.", ephemeral=True)
return
cid = self._extract_claim_id(interaction)
claim = await db.get_claim(cid)
if not claim:
await interaction.response.send_message("⚠️ Claim not found.", ephemeral=True)
return
await db.update_claim(
cid,
status="rejected",
sp_awarded=0,
reviewed_by=interaction.user.id,
reviewed_ts=int(time.time()),
)
await interaction.response.edit_message(
content=f"❌ Rejected by {interaction.user.mention} — 0 SP awarded to <@{claim['scout_id']}>.",
view=None,
)
class ThreadActionsView(discord.ui.View):
def init(self) -> None:
super().init(timeout=None)
@discord.ui.button(label="Submit Outreach Proof", style=discord.ButtonStyle.primary, emoji="📩", custom_id="gobig_submit_proof")
async def submit_proof_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
claim = await db.get_claim_by_thread(interaction.channel_id)
if not claim:
await interaction.response.send_message("❌ No active claim found for this thread.", ephemeral=True)
return
await interaction.response.send_modal(ProofModal(claim["claim_id"]))
@discord.ui.button(label="Submit Group Chat", style=discord.ButtonStyle.success, emoji="🤝", custom_id="gobig_submit_gc")
async def submit_gc_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
claim = await db.get_claim_by_thread(interaction.channel_id)
if not claim:
await interaction.response.send_message("❌ No active claim found for this thread.", ephemeral=True)
return
await interaction.response.send_modal(GroupChatModal(claim["claim_id"]))
@discord.ui.button(label="No Contact / Close", style=discord.ButtonStyle.secondary, emoji="🔒", custom_id="gobig_close_claim")
async def close_claim_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
claim = await db.get_claim_by_thread(interaction.channel_id)
if not claim:
await interaction.response.send_message("❌ Claim not found.", ephemeral=True)
return
if claim["scout_id"] != interaction.user.id and not interaction.user.guild_permissions.administrator:
await interaction.response.send_message("❌ Only the claim owner or an admin can close this.", ephemeral=True)
return
if claim["status"] == "active":
await db.update_claim(claim["claim_id"], status="closed")
await interaction.response.send_message("🔒 Claim closed. Archiving thread...")
if isinstance(interaction.channel, discord.Thread):
await interaction.channel.edit(archived=True, locked=True)
class ClaimButtonView(discord.ui.View):
def init(self) -> None:
super().init(timeout=None)
@discord.ui.button(label="Claim Game (2h)", style=discord.ButtonStyle.success, emoji="🎯", custom_id="gobig_claim_game")
async def claim_game_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
if not interaction.guild or not isinstance(interaction.user, discord.Member):
return
cfg = await db.get_guild_config(interaction.guild.id) or {}
if not has_scout_access(interaction.user, cfg):
await interaction.response.send_message(
"❌ You need the @Game Bot Access role to claim games. Complete /exam first!",
ephemeral=True,
)
return
if not interaction.message or not interaction.message.embeds:
await interaction.response.send_message("❌ Could not read game embed.", ephemeral=True)
return
desc = interaction.message.embeds[0].description or ""
m = re.search(r"Universe ID:**\s*(\d+)", desc)
if not m:
await interaction.response.send_message("❌ Could not find Universe ID on this post.", ephemeral=True)
return
universe_id = int(m.group(1))
existing_claim = await db.get_active_or_verified_claim(interaction.guild.id, universe_id)
if existing_claim:
await interaction.response.send_message(
f"⚠️ This game is already claimed or verified by <@{existing_claim['scout_id']}>.",
ephemeral=True,
)
return
game = await db.get_game(universe_id)
if not game:
await interaction.response.send_message("❌ Game data not found in database.", ephemeral=True)
return
if not isinstance(interaction.channel, discord.TextChannel):
await interaction.response.send_message("❌ Claims must be clicked inside a text channel.", ephemeral=True)
return
await interaction.response.defer(ephemeral=True)
thread_name = f"claim-{game['name'][:45]}-{interaction.user.name[:15]}"
thread = await interaction.channel.create_thread(
name=thread_name,
type=discord.ChannelType.private_thread,
invitable=False,
reason=f"GoBig claim by {interaction.user}",
)
await thread.add_user(interaction.user)
for member in interaction.guild.members:
if not member.bot and member.guild_permissions.administrator and member.id != interaction.user.id:
try:
await thread.add_user(member)
except Exception:
pass
claim_id = await db.create_claim(interaction.guild.id, universe_id, interaction.user.id, thread.id)
claim = await db.get_claim(claim_id)
embeds = build_thread_welcome(game, interaction.user, claim["expires_ts"])
await thread.send(content=f"{interaction.user.mention} — Your private scouting thread is ready!", embeds=embeds, view=ThreadActionsView())
await interaction.followup.send(
f"✅ Claimed! Open your private scouting thread here: {thread.mention}",
ephemeral=True,
)
class ScoutingCog(commands.Cog):
def init(self, bot: commands.Bot) -> None:
self.bot = bot
@app_commands.command(name="manualfind", description="Submit a Roblox game link manually to start a private scouting thread")
@app_commands.describe(game_link="Full Roblox game URL (e.g. roblox.com...)")
async def manualfind_cmd(self, interaction: discord.Interaction, game_link: str) -> None:
if not interaction.guild or not isinstance(interaction.user, discord.Member):
return
cfg = await db.get_guild_config(interaction.guild.id) or {}
if not has_scout_access(interaction.user, cfg):
await interaction.response.send_message("❌ You need @Game Bot Access to use /manualfind.", ephemeral=True)
return
m = ROBLOX_URL_RE.search(game_link)
if not m:
await interaction.response.send_message("❌ Please provide a valid Roblox game link (https://roblox.com...).", ephemeral=True)
return
await interaction.response.defer(ephemeral=True)
place_id = int(m.group(1))
game = await resolve_place_to_game(self.bot.http_session, place_id)
if not game:
await interaction.followup.send("❌ Could not fetch that Roblox experience.", ephemeral=True)
return
existing_claim = await db.get_active_or_verified_claim(interaction.guild.id, game["universe_id"])
if existing_claim:
await interaction.followup.send(
f"⚠️ That game is already claimed/verified by <@{existing_claim['scout_id']}>.",
ephemeral=True,
)
return
parent_ch = interaction.channel if isinstance(interaction.channel, discord.TextChannel) else None
if not parent_ch:
parent_ch = interaction.guild.get_channel(cfg.get("games_channel_id") or 0)
if not isinstance(parent_ch, discord.TextChannel):
await interaction.followup.send("❌ Could not find a valid channel for the thread.", ephemeral=True)
return
thread = await parent_ch.create_thread(
name=f"manual-{game['name'][:45]}-{interaction.user.name[:15]}",
type=discord.ChannelType.private_thread,
invitable=False,
)
await thread.add_user(interaction.user)
for member in interaction.guild.members:
if not member.bot and member.guild_permissions.administrator and member.id != interaction.user.id:
try:
await thread.add_user(member)
except Exception:
pass
claim_id = await db.create_claim(interaction.guild.id, game["universe_id"], interaction.user.id, thread.id)
claim = await db.get_claim(claim_id)
embeds = build_thread_welcome(game, interaction.user, claim["expires_ts"])
await thread.send(content=f"{interaction.user.mention} — Manual scouting thread created!", embeds=embeds, view=ThreadActionsView())
await interaction.followup.send(f"✅ Private scouting thread created: {thread.mention}", ephemeral=True)
@app_commands.command(name="leaderboard", description="View the top GoBig Studios scouts by Scout Points (SP)")
async def leaderboard_cmd(self, interaction: discord.Interaction) -> None:
if not interaction.guild:
return
rows = await db.get_leaderboard(interaction.guild.id, limit=10)
if not rows:
await interaction.response.send_message("📊 No verified scout points recorded yet!", ephemeral=True)
return
lines = []
for idx, r in enumerate(rows, start=1):
rank_name = get_scout_rank(r["sp"])
total_attempts = r["verified_count"] + r["expired_count"]
rel = (r["verified_count"] / total_attempts * 100.0) if total_attempts > 0 else 100.0
avg_score = (r["total_score_sum"] / r["verified_count"]) if r["verified_count"] > 0 else 0.0
lines.append(
f"{idx}. <@{r['user_id']}> — {r['sp']:,} SP | Rank: {rank_name}\n"
f"Verified: {r['verified_count']} · Avg Score: {avg_score:.1f} · Reliability: {rel:.1f}% · Streak: {r['streak_weeks']}w"
)
embed = discord.Embed(
title="🏆 GoBig Studios — Scout Leaderboard",
description="\n\n".join(lines),
color=discord.Color.gold(),
)
embed.set_footer(text="SP is awarded only after Admin outreach verification.")
await interaction.response.send_message(embed=embed)
@app_commands.command(name="stats", description="View scouting stats for yourself or another scout")
@app_commands.describe(member="Optional scout to inspect")
async def stats_cmd(self, interaction: discord.Interaction, member: Optional[discord.Member] = None) -> None:
if not interaction.guild:
return
target = member or interaction.user
r = await db.get_scout_stats(interaction.guild.id, target.id)
if not r:
await interaction.response.send_message(f"📊 {target.mention} has 0 SP and no verified outreaches yet.", ephemeral=True)
return
rank_name = get_scout_rank(r["sp"])
total_attempts = r["verified_count"] + r["expired_count"]
rel = (r["verified_count"] / total_attempts * 100.0) if total_attempts > 0 else 100.0
avg_score = (r["total_score_sum"] / r["verified_count"]) if r["verified_count"] > 0 else 0.0
embed = discord.Embed(
title=f"🦍 Scout Profile — {target.display_name}",
description=(
f"Scout Points: {r['sp']:,} SP ({rank_name})\n"
f"Verified Outreaches: {r['verified_count']}\n"
f"Interested Owners / GCs: {r['interested_count']}\n"
f"Expired Claims: {r['expired_count']}\n"
f"Average Discovery Score: {avg_score:.1f} (80+: {r['score_80_plus']} | 90+: {r['score_90_plus']})\n"
f"Reliability: {rel:.1f}%\n"
f"Weekly Streak: {r['streak_weeks']} weeks (Best: {r['best_streak_weeks']})"
),
color=discord.Color.blurple(),
)
await interaction.response.send_message(embed=embed, ephemeral=True)
@commands.Cog.listener()
async def on_message(self, message: discord.Message) -> None:
if message.author.bot or not message.guild or not isinstance(message.author, discord.Member):
return
cfg = await db.get_guild_config(message.guild.id) or {}
tm_id = cfg.get("thread_maker_channel_id")
if not tm_id or message.channel.id != tm_id:
return
m = ROBLOX_URL_RE.search(message.content or "")
if not m:
return
if not has_scout_access(message.author, cfg):
await message.reply("❌ You need @Game Bot Access to create scouting threads here.", delete_after=10)
return
place_id = int(m.group(1))
game = await resolve_place_to_game(self.bot.http_session, place_id)
if not game:
await message.reply("❌ Could not look up that Roblox game link.", delete_after=10)
return
existing_claim = await db.get_active_or_verified_claim(message.guild.id, game["universe_id"])
if existing_claim:
await message.reply(f"⚠️ Already claimed/verified by <@{existing_claim['scout_id']}>.", delete_after=10)
return
assert isinstance(message.channel, discord.TextChannel)
thread = await message.channel.create_thread(
name=f"scout-{game['name'][:45]}-{message.author.name[:15]}",
type=discord.ChannelType.private_thread,
invitable=False,
)
await thread.add_user(message.author)
for member in message.guild.members:
if not member.bot and member.guild_permissions.administrator and member.id != message.author.id:
try:
await thread.add_user(member)
except Exception:
pass
claim_id = await db.create_claim(message.guild.id, game["universe_id"], message.author.id, thread.id)
claim = await db.get_claim(claim_id)
embeds = build_thread_welcome(game, message.author, claim["expires_ts"])
await thread.send(content=f"{message.author.mention} — Scouting thread created from #thread-maker!", embeds=embeds, view=ThreadActionsView())
