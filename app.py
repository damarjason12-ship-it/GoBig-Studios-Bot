import asyncio
import datetime
import logging
import os
import aiohttp
import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv

load_dotenv()

import database as db
from daily_reports import post_daily_reports
from embeds import build_discovery_embed
from roblox_scanner import RobloxScanner, classify_channels
from scouting import (
    AdminProofReviewView,
    ClaimButtonView,
    ScoutingCog,
    ThreadActionsView,
)
from admin_commands import AdminCommandsCog
from tickets import TicketCog, TicketControlsView, TicketPanelView
from talenthub import (
    ApplicationReviewView,
    ApplicationSelectView,
    EternalRoleSelectView,
    ETERNAL_GUILD_ID,
    ETERNAL_TEAM_ROLE,
    MAIN_GUILD_ID,
    TALENTHUB_GUILD_ID,
    TalentHubManager,
    ensure_application_roles,
)
from trial_exam import ExamApprovalView, TrialExamCog

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("gobig")

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
if not DISCORD_TOKEN:
    raise RuntimeError("DISCORD_TOKEN is missing. Add it to .env or your hosting environment.")

ROLE_TRIAL = "Trial"
ROLE_ACCESS = "Game Bot Access"
ROLE_TRAINER = "Trainer"
ROLE_COMMUNITY = "Community Member"

CATEGORY_NAME = "--- Gamebot ---"
CHANNEL_SPECS = [
    ("games_channel_id", "games", ["games"]),
    ("new_games_channel_id", "new-games", ["new-games"]),
    ("rising_games_channel_id", "rising-games", ["rising-games"]),
    ("staff_reports_channel_id", "staff-reports", ["staff-reports"]),
    ("tickets_channel_id", "tickets", ["ticket"]),
    ("message_prompt_channel_id", "message-prompt", ["message-prompt", "message_prompt"]),
    ("guide_channel_id", "guide", ["guide"]),
    ("thread_maker_channel_id", "thread-maker", ["thread-maker", "thread_maker"]),
]


class GoBigBot(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.guilds = True
        intents.members = True
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)
        self.scanner = RobloxScanner()
        self.http_session: aiohttp.ClientSession | None = None
        self._scan_lock = asyncio.Lock()
        self.ticket_cog: TicketCog | None = None
        self.talenthub: TalentHubManager | None = None

    async def setup_hook(self) -> None:
        await db.init_db()
        self.http_session = aiohttp.ClientSession(
            headers={"User-Agent": "GoBigStudiosBot/3.0"}
        )

        self.add_view(ClaimButtonView())
        self.add_view(ThreadActionsView())
        self.add_view(AdminProofReviewView())
        self.add_view(ExamApprovalView())
        self.add_view(TicketControlsView())
        self.talenthub = TalentHubManager(self)
        self.add_view(ApplicationSelectView(self.talenthub))
        self.add_view(ApplicationReviewView(self.talenthub))
        self.add_view(EternalRoleSelectView())
        await self.talenthub.oauth.start()

        await self.add_cog(ScoutingCog(self))
        await self.add_cog(AdminCommandsCog(self))
        ticket_cog = TicketCog(self)
        self.ticket_cog = ticket_cog
        await self.add_cog(ticket_cog)
        self.add_view(TicketPanelView(ticket_cog))
        await self.add_cog(TrialExamCog(self))

        if not self.auto_scan_loop.is_running():
            self.auto_scan_loop.start()
        if not self.claim_expiry_loop.is_running():
            self.claim_expiry_loop.start()
        if not self.daily_staff_report_loop.is_running():
            self.daily_staff_report_loop.start()

    async def close(self) -> None:
        if self.talenthub:
            await self.talenthub.oauth.close()
        if self.http_session and not self.http_session.closed:
            await self.http_session.close()
        await super().close()

    async def ensure_guild_setup(self, guild: discord.Guild) -> None:
        if guild.id != MAIN_GUILD_ID:
            logger.warning(
                "Skipping Game Bot channel setup for non-main guild %s (%s)",
                guild.name,
                guild.id,
            )
            return
        cfg = await db.get_guild_config(guild.id) or {}

        async def get_or_create_role(role_id_key: str, role_name: str) -> discord.Role:
            saved_id = cfg.get(role_id_key)
            role = guild.get_role(saved_id) if saved_id else None
            if role is None:
                role = discord.utils.get(guild.roles, name=role_name)
            if role is None:
                role = await guild.create_role(name=role_name, reason="GoBig Studios automatic setup")
            return role

        trial_role = await get_or_create_role("trial_role_id", ROLE_TRIAL)
        access_role = await get_or_create_role("access_role_id", ROLE_ACCESS)
        trainer_role = await get_or_create_role("trainer_role_id", ROLE_TRAINER)
        community_role = discord.utils.get(guild.roles, name=ROLE_COMMUNITY)
        if community_role is None:
            community_role = await guild.create_role(
                name=ROLE_COMMUNITY,
                reason="GoBig Studios automatic server setup",
            )
        await ensure_application_roles(guild)

        category = guild.get_channel(cfg.get("category_id") or 0)
        if not isinstance(category, discord.CategoryChannel):
            category = discord.utils.find(
                lambda c: isinstance(c, discord.CategoryChannel) and "gamebot" in c.name.lower(),
                guild.channels,
            )
        if category is None:
            category = await guild.create_category(CATEGORY_NAME, reason="GoBig Studios automatic setup")

        channel_updates = {
            "trial_role_id": trial_role.id,
            "access_role_id": access_role.id,
            "trainer_role_id": trainer_role.id,
            "category_id": category.id,
        }

        for key, create_name, match_terms in CHANNEL_SPECS:
            ch = guild.get_channel(cfg.get(key) or 0)
            if not isinstance(ch, discord.TextChannel):
                for c in guild.text_channels:
                    cname = c.name.lower()
                    if key == "games_channel_id" and ("new-games" in cname or "rising-games" in cname):
                        continue
                    if key == "tickets_channel_id" and cname.startswith("ticket-"):
                        continue
                    if any(term in cname for term in match_terms):
                        ch = c
                        break
            if ch is None:
                ch = await guild.create_text_channel(
                    create_name, category=category, reason="GoBig Studios automatic setup"
                )
            channel_updates[key] = ch.id

        await db.upsert_guild_config(guild.id, **channel_updates)
        logger.info("Verified server setup for %s (%s)", guild.name, guild.id)

    async def on_member_join(self, member: discord.Member) -> None:
        try:
            if member.guild.id == ETERNAL_GUILD_ID:
                team_role = discord.utils.get(
                    member.guild.roles,
                    name=ETERNAL_TEAM_ROLE,
                )
                if team_role is None:
                    team_role = await member.guild.create_role(
                        name=ETERNAL_TEAM_ROLE,
                        hoist=True,
                        mentionable=False,
                        reason="GoBig Eternal automatic member role",
                    )
                if team_role and team_role not in member.roles:
                    await member.add_roles(
                        team_role,
                        reason="Automatic GoBig Eternal team role",
                    )

            if member.guild.id == MAIN_GUILD_ID:
                cfg = await db.get_guild_config(member.guild.id) or {}
                trial_role = member.guild.get_role(cfg.get("trial_role_id") or 0)
                community_role = discord.utils.get(
                    member.guild.roles,
                    name=ROLE_COMMUNITY,
                )
                roles = [
                    role
                    for role in (trial_role, community_role)
                    if role is not None and role not in member.roles
                ]
                if roles:
                    await member.add_roles(
                        *roles,
                        reason="Automatic new-member roles",
                    )
            if self.talenthub and member.guild.id in {
                MAIN_GUILD_ID,
                TALENTHUB_GUILD_ID,
                ETERNAL_GUILD_ID,
            }:
                await self.talenthub.assign_approved_roles(member)
            if self.talenthub and member.guild.id == TALENTHUB_GUILD_ID:
                await self.talenthub.welcome_member(member)
        except discord.Forbidden:
            logger.exception(
                "Could not assign new-member roles to %s in %s; check Manage Roles and role hierarchy",
                member.id,
                member.guild.id,
            )
        except discord.HTTPException:
            logger.exception(
                "Discord API error while assigning new-member roles to %s in %s",
                member.id,
                member.guild.id,
            )

    async def run_discovery_cycle(self) -> dict:
        if self.http_session is None:
            return {"scanned": 0, "posted": 0}

        async with self._scan_lock:
            universe_ids = await self.scanner.discover_universe_ids(self.http_session)
            games = await self.scanner.fetch_universe_details(self.http_session, universe_ids)

            posted_count = 0
            for raw_game in games:
                saved = await db.upsert_game(raw_game)
                ccu_stats = await db.get_ccu_stats(saved["universe_id"])
                saved["prob_1k"] = raw_game.get("prob_1k", 15)
                targets = classify_channels(
                    saved,
                    age_days=raw_game.get("age_days", 30),
                    trend_pct=ccu_stats.get("trend_pct", 0.0),
                )
                if not targets:
                    continue

                for guild in self.guilds:
                    if guild.id != MAIN_GUILD_ID:
                        continue
                    cfg = await db.get_guild_config(guild.id)
                    if not cfg:
                        continue

                    for ch_type in targets:
                        if await db.has_posted_in_channel(guild.id, saved["universe_id"], ch_type):
                            continue

                        col_map = {
                            "games": "games_channel_id",
                            "new-games": "new_games_channel_id",
                            "rising-games": "rising_games_channel_id",
                        }
                        ch_id = cfg.get(col_map[ch_type])
                        channel = guild.get_channel(ch_id) if ch_id else None
                        if not isinstance(channel, discord.TextChannel):
                            continue

                        embed = build_discovery_embed(saved, ccu_stats, channel_type=ch_type)
                        try:
                            msg = await channel.send(embed=embed, view=ClaimButtonView())
                            await db.record_channel_post(
                                guild.id, saved["universe_id"], ch_type, channel.id, msg.id
                            )
                            posted_count += 1
                            await asyncio.sleep(1.0)
                        except Exception as exc:
                            logger.warning("Failed posting to %s in %s: %s", ch_type, guild.name, exc)

            return {"scanned": len(games), "posted": posted_count}

    @tasks.loop(minutes=5)
    async def auto_scan_loop(self) -> None:
        logger.info("Running scheduled 5-minute Roblox discovery scan...")
        stats = await self.run_discovery_cycle()
        logger.info("Scan finished: scanned=%s, new_posts=%s", stats["scanned"], stats["posted"])

    @auto_scan_loop.before_loop
    async def before_auto_scan(self) -> None:
        await self.wait_until_ready()
        await asyncio.sleep(5)

    @tasks.loop(minutes=2)
    async def claim_expiry_loop(self) -> None:
        expired_claims = await db.expire_overdue_claims()
        for c in expired_claims:
            guild = self.get_guild(c["guild_id"])
            if not guild:
                continue
            thread = guild.get_thread(c["thread_id"])
            if isinstance(thread, discord.Thread):
                try:
                    await thread.send(
                        f"⏰ **2-hour claim expired** for <@{c['scout_id']}>. This game is now available for other scouts to claim."
                    )
                    await thread.edit(archived=True, locked=True)
                except discord.HTTPException:
                    logger.exception(
                        "Could not notify or lock expired scouting thread %s",
                        c["thread_id"],
                    )

    @claim_expiry_loop.before_loop
    async def before_claim_expiry(self) -> None:
        await self.wait_until_ready()

    @tasks.loop(time=datetime.time(hour=0, minute=5, tzinfo=datetime.timezone.utc))
    async def daily_staff_report_loop(self) -> None:
        for guild in self.guilds:
            if guild.id != MAIN_GUILD_ID:
                continue
            try:
                await post_daily_reports(guild)
            except Exception:
                logger.exception("Daily staff report failed for guild %s", guild.id)

    @daily_staff_report_loop.before_loop
    async def before_daily_staff_report(self) -> None:
        await self.wait_until_ready()


bot = GoBigBot()


@bot.event
async def on_ready() -> None:
    logger.info("Logged in as %s (ID: %s)", bot.user, bot.user.id)
    for guild in bot.guilds:
        try:
            if guild.id == MAIN_GUILD_ID:
                await bot.ensure_guild_setup(guild)
                if bot.ticket_cog:
                    await bot.ticket_cog.ensure_panel(guild)
            elif bot.talenthub and guild.id == TALENTHUB_GUILD_ID:
                await bot.talenthub.ensure_panels(guild)
            elif bot.talenthub and guild.id == ETERNAL_GUILD_ID:
                await bot.talenthub.ensure_eternal_setup(guild)
            else:
                continue
            bot.tree.copy_global_to(guild=guild)
            await bot.tree.sync(guild=guild)
            logger.info("Synced slash commands to %s", guild.name)
        except Exception as exc:
            logger.error("Setup/sync error in %s: %s", guild.name, exc)


@bot.event
async def on_guild_join(guild: discord.Guild) -> None:
    if guild.id == MAIN_GUILD_ID:
        await bot.ensure_guild_setup(guild)
        if bot.ticket_cog:
            await bot.ticket_cog.ensure_panel(guild)
    elif bot.talenthub and guild.id == TALENTHUB_GUILD_ID:
        await bot.talenthub.ensure_panels(guild)
    elif bot.talenthub and guild.id == ETERNAL_GUILD_ID:
        await bot.talenthub.ensure_eternal_setup(guild)
    else:
        return
    bot.tree.copy_global_to(guild=guild)
    await bot.tree.sync(guild=guild)


@bot.tree.command(name="ping", description="Check if GoBig Studios Bot is online and responsive")
async def ping_cmd(interaction: discord.Interaction) -> None:
    latency_ms = round(bot.latency * 1000)
    await interaction.response.send_message(
        f"🦍 **GoBig Studios Bot is online!** Latency: `{latency_ms}ms` • Auto-scan: every **5 minutes**.",
        ephemeral=True,
    )


@bot.tree.command(name="scan", description="Trigger an immediate Roblox discovery scan now")
async def scan_cmd(interaction: discord.Interaction) -> None:
    await interaction.response.defer(ephemeral=True)
    stats = await bot.run_discovery_cycle()
    await interaction.followup.send(
        f"✅ **Scan complete!** Checked **{stats['scanned']}** Roblox experiences and posted **{stats['posted']}** new discovery embeds.",
        ephemeral=True,
    )


if __name__ == "__main__":
    bot.run(DISCORD_TOKEN)
