import asyncio
import logging
import os
import re
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode, urlparse

import discord
import aiosqlite
import aiohttp
from aiohttp import web

import database as db

logger = logging.getLogger("gobig.talenthub")

TALENTHUB_GUILD_ID = 1556737624956211280
ETERNAL_GUILD_ID = 1586097007116943423
MAIN_GUILD_ID = 1585857401406623777

ETERNAL_TEAM_ROLE = "GoBig Team"
ETERNAL_PING_ROLES = (
    "Scripter",
    "Full Stack AI Developer",
    "GFX",
    "VFX",
    "Live Ops Producer",
)

APPLICATION_ROLE_COLORS = {
    "Scout": 0x3498DB,
    "Lead Scout": 0x9B59B6,
    "Developer": 0x2ECC71,
    "Producer": 0xE67E22,
    "Scripter": 0x1ABC9C,
    "Full Stack AI Developer": 0x5865F2,
    "GFX": 0xE84393,
    "VFX": 0xF1C40F,
    "Live Ops Producer": 0xD35400,
}

APPLICATION_GUILD_IDS = (
    MAIN_GUILD_ID,
    TALENTHUB_GUILD_ID,
    ETERNAL_GUILD_ID,
)

OPEN_POSITIONS = (
    (
        "🔎 Scout",
        "Find promising Roblox experiences, research their potential, and make "
        "professional first contact with creators. Scouts must communicate "
        "honestly, respect creators' boundaries, and never promise a deal on "
        "GoBig's behalf.",
    ),
    (
        "👑 Lead Scout",
        "Support and coach the scouting team, help maintain consistent outreach "
        "standards, and organize promising leads for review. Prior scouting or "
        "team leadership experience is helpful.",
    ),
    (
        "🛠️ Developer",
        "We welcome portfolio-based applications across scripting, full-stack "
        "development, GFX, VFX, and related game-development skills. Share your "
        "specific discipline and examples of your work.",
    ),
    (
        "📈 Live Ops Producer",
        "Coordinate live game updates, schedules, communication, and collaboration "
        "between creators and development teams. Share relevant production or "
        "live-operations experience.",
    ),
)


@dataclass(frozen=True)
class ApplicationType:
    key: str
    title: str
    description: str
    emoji: str
    role_name: str
    questions: tuple[tuple[str, str, str], ...]


APPLICATION_TYPES = (
    ApplicationType(
        "developer",
        "Developer Application",
        "Apply to join the development team.",
        "🔨",
        "Developer",
        (
            ("skills", "What skill are you applying for?", "e.g. modelling, scripting"),
            ("portfolio", "Portfolio", "Links to your portfolio or examples"),
            ("age", "How old are you?", "Your age"),
            ("experience", "How long have you done this for?", "Describe your experience"),
            ("projects", "What projects have you worked on?", "Share relevant projects"),
            ("strengths", "What are your strongest skills?", "Tell us what you do best"),
            ("availability", "How much time can you contribute weekly?", "Hours per week"),
            ("motivation", "Why do you want to join GoBig Studios?", "What interests you?"),
        ),
    ),
    ApplicationType(
        "scout",
        "Scout Application",
        "Apply to discover games and contact interested creators.",
        "🔴",
        "Scout",
        (
            ("roblox_user", "What is your Roblox username?", "Roblox username"),
            ("age", "How old are you?", "Your age"),
            ("experience", "Do you have scouting or outreach experience?", "Describe it"),
            ("availability", "How many hours can you scout weekly?", "Hours per week"),
            ("game_finding", "How would you find a promising game?", "Explain your approach"),
            ("outreach", "How would you introduce GoBig to an owner?", "Give an example"),
            ("followup", "How would you handle no response?", "Describe your follow-up"),
            ("motivation", "Why do you want to become a Scout?", "What interests you?"),
        ),
    ),
    ApplicationType(
        "lead_scout",
        "Lead Scout Application",
        "Apply to lead and support the scouting team.",
        "👑",
        "Lead Scout",
        (
            ("roblox_user", "What is your Roblox username?", "Roblox username"),
            ("age", "How old are you?", "Your age"),
            ("experience", "What scouting experience do you have?", "Include accomplishments"),
            ("leadership", "What teams have you led before?", "Describe your experience"),
            ("availability", "How much time can you lead weekly?", "Hours per week"),
            ("coaching", "How would you coach a new Scout?", "Describe your approach"),
            ("standards", "How would you ensure accurate outreach?", "Explain your standards"),
            ("motivation", "Why do you want to be a Lead Scout?", "What interests you?"),
        ),
    ),
    ApplicationType(
        "producer",
        "Producer Application",
        "Apply to coordinate projects, developers, and live operations.",
        "💼",
        "Producer",
        (
            ("roblox_user", "What is your Roblox username?", "Roblox username"),
            ("age", "How old are you?", "Your age"),
            ("portfolio", "Portfolio or project examples", "Links to relevant work"),
            ("experience", "What production experience do you have?", "Describe your work"),
            ("coordination", "How do you keep a project on schedule?", "Your process"),
            ("liveops", "What live-ops work have you coordinated?", "Relevant examples"),
            ("availability", "How much time can you contribute weekly?", "Hours per week"),
            ("motivation", "Why do you want to join as a Producer?", "What interests you?"),
        ),
    ),
)

APPLICATIONS_BY_KEY = {application.key: application for application in APPLICATION_TYPES}


def application_role_names(
    application_type: ApplicationType, answers: dict[str, str]
) -> list[str]:
    role_names = [application_type.role_name]
    if application_type.key == "producer":
        role_names.append("Live Ops Producer")
    elif application_type.key == "developer":
        skills = answers.get("skills", "").casefold()
        skill_roles = (
            ("Scripter", ("script", "scripter", "programmer", "coding")),
            ("Full Stack AI Developer", ("full stack", "full-stack", "ai developer")),
            ("GFX", ("gfx", "graphic", "thumbnail", "icon artist")),
            ("VFX", ("vfx", "visual effects", "visual effect")),
        )
        role_names.extend(
            role_name
            for role_name, keywords in skill_roles
            if any(keyword in skills for keyword in keywords)
        )
    return list(dict.fromkeys(role_names))


async def ensure_application_roles(guild: discord.Guild) -> dict[str, discord.Role]:
    roles: dict[str, discord.Role] = {}
    for role_name, color in APPLICATION_ROLE_COLORS.items():
        role = discord.utils.get(guild.roles, name=role_name)
        if role is None:
            role = await guild.create_role(
                name=role_name,
                colour=discord.Colour(color),
                mentionable=False,
                reason="GoBig Studios application role setup",
            )
        roles[role_name] = role
    return roles


class ApplicationPageModal(discord.ui.Modal):
    def __init__(
        self,
        manager: "TalentHubManager",
        applicant_id: int,
        application: ApplicationType,
        page: int,
        answers: dict[str, str] | None = None,
    ) -> None:
        title = application.title if page == 0 else f"{application.title} (2/2)"
        super().__init__(title=title[:45], timeout=600)
        self.manager = manager
        self.applicant_id = applicant_id
        self.application = application
        self.page = page
        self.answers = answers or {}
        self.question_page = application.questions[page * 4 : page * 4 + 4]
        for index, (key, label, placeholder) in enumerate(self.question_page):
            self.add_item(
                discord.ui.TextInput(
                    label=label[:45],
                    placeholder=placeholder[:100],
                    custom_id=f"{application.key}_{page}_{index}",
                    required=True,
                    max_length=1000,
                    style=(
                        discord.TextStyle.paragraph
                        if key in {"portfolio", "experience", "projects", "strengths",
                                   "motivation", "game_finding", "outreach", "followup",
                                   "leadership", "coaching", "standards", "coordination", "liveops"}
                        else discord.TextStyle.short
                    ),
                )
            )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if (
            not interaction.guild
            or interaction.guild.id != TALENTHUB_GUILD_ID
            or interaction.user.id != self.applicant_id
        ):
            await interaction.response.send_message(
                "This application form is no longer available in this server.",
                ephemeral=True,
            )
            return
        answers = dict(self.answers)
        for question, component in zip(self.question_page, self.children):
            answers[question[0]] = str(component.value).strip()
        if self.page == 0:
            now = int(time.time())
            self.manager.pending_forms = {
                nonce: state
                for nonce, state in self.manager.pending_forms.items()
                if now - state["created_ts"] <= 600
            }
            nonce = uuid.uuid4().hex
            self.manager.pending_forms[nonce] = {
                "user_id": self.applicant_id,
                "application_key": self.application.key,
                "answers": answers,
                "created_ts": now,
            }
            await interaction.response.send_message(
                "Page 1 saved. Continue to the second page to submit your application.",
                view=ContinueApplicationView(self.manager, nonce),
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        try:
            channel = await self.manager.create_review_ticket(
                interaction.guild,
                interaction.user,
                self.application,
                answers,
            )
        except discord.HTTPException:
            logger.exception(
                "Could not create TalentHub review ticket for user %s",
                interaction.user.id,
            )
            await interaction.followup.send(
                "❌ Could not create your private application ticket. Please notify a server admin.",
                ephemeral=True,
            )
            return
        except aiosqlite.Error:
            logger.exception(
                "Could not save TalentHub application for user %s",
                interaction.user.id,
            )
            await interaction.followup.send(
                "❌ Could not save your application. Please notify a server admin.",
                ephemeral=True,
            )
            return
        await interaction.followup.send(
            f"✅ Your {self.application.title.lower()} has been submitted for review: {channel.mention}",
            ephemeral=True,
        )


class ContinueApplicationView(discord.ui.View):
    def __init__(self, manager: "TalentHubManager", nonce: str) -> None:
        super().__init__(timeout=600)
        self.manager = manager
        self.nonce = nonce

    @discord.ui.button(
        label="Continue Application",
        style=discord.ButtonStyle.primary,
        custom_id="gobig_talent_continue",
    )
    async def continue_application(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        state = self.manager.pending_forms.get(self.nonce)
        if not state or state["created_ts"] < int(time.time()) - 600:
            self.manager.pending_forms.pop(self.nonce, None)
            await interaction.response.send_message(
                "This application form expired. Please start again in #apply.",
                ephemeral=True,
            )
            return
        if interaction.user.id != state["user_id"]:
            await interaction.response.send_message(
                "This application form belongs to another member.", ephemeral=True
            )
            return
        self.manager.pending_forms.pop(self.nonce, None)
        application = APPLICATIONS_BY_KEY[state["application_key"]]
        await interaction.response.send_modal(
            ApplicationPageModal(
                self.manager,
                interaction.user.id,
                application,
                page=1,
                answers=state["answers"],
            )
        )


class ApplicationSelectView(discord.ui.View):
    def __init__(self, manager: "TalentHubManager") -> None:
        super().__init__(timeout=None)
        self.manager = manager
        select = discord.ui.Select(
            placeholder="Choose an application",
            min_values=1,
            max_values=1,
            custom_id="gobig_talent_application_select",
            options=[
                discord.SelectOption(
                    label=application.title,
                    description=application.description,
                    value=application.key,
                    emoji=application.emoji,
                )
                for application in APPLICATION_TYPES
            ],
        )
        select.callback = self.select_application
        self.add_item(select)

    async def select_application(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or interaction.guild.id != TALENTHUB_GUILD_ID:
            await interaction.response.send_message(
                "Applications are only available in the TalentHub server.",
                ephemeral=True,
            )
            return
        application = APPLICATIONS_BY_KEY[interaction.data["values"][0]]
        await interaction.response.send_modal(
            ApplicationPageModal(
                self.manager,
                interaction.user.id,
                application,
                page=0,
            )
        )


class EternalRoleSelectView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.add_item(
            discord.ui.Select(
                placeholder="Choose roles to toggle on or off",
                min_values=1,
                max_values=len(ETERNAL_PING_ROLES),
                custom_id="gobig_eternal_ping_roles",
                options=[
                    discord.SelectOption(
                        label=role_name,
                        value=role_name,
                        description=f"Toggle the {role_name} ping role",
                    )
                    for role_name in ETERNAL_PING_ROLES
                ],
            )
        )
        self.children[0].callback = self.toggle_roles

    async def toggle_roles(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or interaction.guild.id != ETERNAL_GUILD_ID:
            await interaction.response.send_message(
                "This role menu is only available in GoBig Eternal.",
                ephemeral=True,
            )
            return
        selected = interaction.data.get("values", [])
        roles = [
            discord.utils.get(interaction.guild.roles, name=role_name)
            for role_name in selected
        ]
        missing = [
            role_name
            for role_name, role in zip(selected, roles)
            if role is None
        ]
        if missing:
            await interaction.response.send_message(
                f"These roles are not set up yet: {', '.join(missing)}.",
                ephemeral=True,
            )
            return
        current_roles = set(interaction.user.roles)
        add_roles = [role for role in roles if role not in current_roles]
        remove_roles = [role for role in roles if role in current_roles]
        try:
            if add_roles:
                await interaction.user.add_roles(
                    *add_roles,
                    reason="Member selected GoBig Eternal ping roles",
                )
            if remove_roles:
                await interaction.user.remove_roles(
                    *remove_roles,
                    reason="Member deselected GoBig Eternal ping roles",
                )
        except discord.Forbidden:
            await interaction.response.send_message(
                "I couldn't update your roles. Ask an admin to move the bot's role above the ping roles.",
                ephemeral=True,
            )
            return
        changes = []
        if add_roles:
            changes.append("added " + ", ".join(role.mention for role in add_roles))
        if remove_roles:
            changes.append("removed " + ", ".join(role.mention for role in remove_roles))
        await interaction.response.send_message(
            "✅ Updated your ping roles: " + "; ".join(changes) + ".",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


class OAuthJoinFlow:
    STATE_TTL_SECONDS = 1800

    def __init__(self, manager: "TalentHubManager") -> None:
        self.manager = manager
        self.client_id = os.getenv("DISCORD_CLIENT_ID", "").strip()
        self.client_secret = os.getenv("DISCORD_CLIENT_SECRET", "").strip()
        self.redirect_uri = os.getenv("DISCORD_REDIRECT_URI", "").strip()
        self.pending_states: dict[str, dict[str, int]] = {}
        self.runner: web.AppRunner | None = None

    @property
    def ready(self) -> bool:
        parsed = urlparse(self.redirect_uri)
        return bool(
            self.client_id
            and self.client_secret
            and parsed.scheme == "https"
            and parsed.hostname
            and parsed.path
        )

    def authorization_url(self, user_id: int, application_id: int) -> str:
        if not self.ready:
            raise RuntimeError("Discord OAuth settings are incomplete")
        now = int(time.time())
        self.pending_states = {
            key: value
            for key, value in self.pending_states.items()
            if now - value["created_ts"] <= self.STATE_TTL_SECONDS
        }
        state = secrets.token_urlsafe(32)
        self.pending_states[state] = {
            "user_id": user_id,
            "application_id": application_id,
            "created_ts": now,
        }
        query = urlencode(
            {
                "client_id": self.client_id,
                "redirect_uri": self.redirect_uri,
                "response_type": "code",
                "scope": "identify guilds.join",
                "state": state,
            }
        )
        return f"https://discord.com/oauth2/authorize?{query}"

    async def start(self) -> None:
        if not self.ready:
            logger.warning(
                "Developer cross-server joining is disabled: configure "
                "DISCORD_CLIENT_ID, DISCORD_CLIENT_SECRET, and DISCORD_REDIRECT_URI"
            )
            return
        callback_path = urlparse(self.redirect_uri).path
        application = web.Application()
        application.router.add_get(callback_path, self.handle_callback)
        self.runner = web.AppRunner(application)
        await self.runner.setup()
        site = web.TCPSite(
            self.runner,
            host=os.getenv("OAUTH_BIND_HOST", "0.0.0.0"),
            port=int(os.getenv("OAUTH_PORT", "8080")),
        )
        await site.start()
        logger.info("Discord OAuth callback listening on %s", callback_path)

    async def close(self) -> None:
        if self.runner:
            await self.runner.cleanup()
            self.runner = None

    async def handle_callback(self, request: web.Request) -> web.Response:
        if request.query.get("error"):
            return web.Response(
                text="Authorization was cancelled. You can close this page.",
                content_type="text/plain",
            )
        state = request.query.get("state", "")
        pending = self.pending_states.pop(state, None)
        if (
            not pending
            or int(time.time()) - pending["created_ts"] > self.STATE_TTL_SECONDS
        ):
            return web.Response(
                text="This authorization link expired. Contact TalentHub staff for a new one.",
                status=400,
                content_type="text/plain",
            )
        code = request.query.get("code")
        if not code:
            return web.Response(
                text="Discord did not return an authorization code.",
                status=400,
                content_type="text/plain",
            )

        bot = self.manager.bot
        session = getattr(bot, "http_session", None)
        if session is None or session.closed:
            return web.Response(
                text="The bot is restarting. Please ask TalentHub staff for a new authorization link.",
                status=503,
                content_type="text/plain",
            )
        try:
            async with session.post(
                "https://discord.com/api/v10/oauth2/token",
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self.redirect_uri,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            ) as response:
                token_data = await response.json()
                if response.status != 200:
                    logger.error("Discord OAuth token exchange failed: HTTP %s", response.status)
                    return web.Response(
                        text="Discord authorization could not be verified. Contact TalentHub staff.",
                        status=502,
                        content_type="text/plain",
                    )
            access_token = token_data.get("access_token")
            if not access_token:
                return web.Response(
                    text="Discord did not provide an access token.",
                    status=502,
                    content_type="text/plain",
                )
            async with session.get(
                "https://discord.com/api/v10/users/@me",
                headers={"Authorization": f"Bearer {access_token}"},
            ) as response:
                user_data = await response.json()
                if response.status != 200:
                    return web.Response(
                        text="Discord could not verify your account. Contact TalentHub staff.",
                        status=502,
                        content_type="text/plain",
                    )
            if str(user_data.get("id")) != str(pending["user_id"]):
                return web.Response(
                    text="Please authorize with the same Discord account that submitted the approved application.",
                    status=403,
                    content_type="text/plain",
                )
            application = await db.get_talent_application(
                pending["application_id"]
            )
            if (
                not application
                or application["status"] != "approved"
                or application["applicant_id"] != pending["user_id"]
            ):
                return web.Response(
                    text="This approval is no longer active. Contact TalentHub staff.",
                    status=403,
                    content_type="text/plain",
                )
            application_type = APPLICATIONS_BY_KEY[application["application_type"]]
            all_applications = await db.get_approved_talent_applications(
                pending["user_id"]
            )
            role_names = list(
                dict.fromkeys(
                    role_name
                    for approved_application in all_applications
                    for role_name in application_role_names(
                        APPLICATIONS_BY_KEY[approved_application["application_type"]],
                        approved_application["answers"],
                    )
                )
            )
            required_guild_ids = [MAIN_GUILD_ID]
            if application_type.key == "developer":
                required_guild_ids.append(ETERNAL_GUILD_ID)

            for guild_id in required_guild_ids:
                guild = bot.get_guild(guild_id)
                if guild is None:
                    return web.Response(
                        text="A GoBig server is unavailable. Contact TalentHub staff.",
                        status=503,
                        content_type="text/plain",
                    )
                configured_roles = await ensure_application_roles(guild)
                member = guild.get_member(pending["user_id"])
                if member is None:
                    try:
                        member = await guild.fetch_member(pending["user_id"])
                    except discord.NotFound:
                        member = None
                if member is not None:
                    roles_to_add = [
                        configured_roles[name]
                        for name in role_names
                        if name in configured_roles
                    ]
                    if guild_id == ETERNAL_GUILD_ID:
                        team_role = discord.utils.get(
                            guild.roles, name=ETERNAL_TEAM_ROLE
                        )
                        if team_role is None:
                            return web.Response(
                                text="The GoBig Eternal team role is not configured yet. Contact staff.",
                                status=503,
                                content_type="text/plain",
                            )
                        roles_to_add.append(team_role)
                    missing_roles = [
                        role for role in roles_to_add if role not in member.roles
                    ]
                    if missing_roles:
                        await member.add_roles(
                            *missing_roles,
                            reason="Approved TalentHub application",
                        )
                    continue

                bot_token = os.getenv("DISCORD_TOKEN", "").strip()
                if not bot_token:
                    return web.Response(
                        text="The bot's server authorization is not configured.",
                        status=503,
                        content_type="text/plain",
                    )
                role_ids = [
                    str(configured_roles[name].id)
                    for name in role_names
                    if name in configured_roles
                ]
                if guild_id == ETERNAL_GUILD_ID:
                    team_role = discord.utils.get(
                        guild.roles, name=ETERNAL_TEAM_ROLE
                    )
                    if team_role is None:
                        return web.Response(
                            text="The GoBig Eternal team role is not configured yet. Contact staff.",
                            status=503,
                            content_type="text/plain",
                        )
                    role_ids.append(str(team_role.id))
                async with session.put(
                    f"https://discord.com/api/v10/guilds/{guild_id}/members/{pending['user_id']}",
                    headers={"Authorization": f"Bot {bot_token}"},
                    json={
                        "access_token": access_token,
                        "roles": role_ids,
                    },
                ) as response:
                    if response.status not in (200, 201, 204):
                        body = await response.text()
                        logger.error(
                            "Discord guilds.join failed for user %s in guild %s: HTTP %s %s",
                            pending["user_id"],
                            guild_id,
                            response.status,
                            body[:500],
                        )
                        retry_url = self.authorization_url(
                            pending["user_id"],
                            pending["application_id"],
                        )
                        return web.Response(
                            text=(
                                "Discord could not add you to a GoBig server. "
                                f"After checking your server settings, authorize again: {retry_url}"
                            ),
                            status=502,
                            content_type="text/plain",
                        )

            for guild_id in APPLICATION_GUILD_IDS:
                guild = bot.get_guild(guild_id)
                if guild is None:
                    continue
                member = guild.get_member(pending["user_id"])
                if member is None:
                    try:
                        member = await guild.fetch_member(pending["user_id"])
                    except discord.NotFound:
                        continue
                configured_roles = await ensure_application_roles(guild)
                roles_to_add = [
                    configured_roles[name]
                    for name in role_names
                    if name in configured_roles
                ]
                if guild_id == ETERNAL_GUILD_ID and application_type.key == "developer":
                    team_role = discord.utils.get(
                        guild.roles, name=ETERNAL_TEAM_ROLE
                    )
                    if team_role:
                        roles_to_add.append(team_role)
                missing_roles = [
                    role for role in roles_to_add if role not in member.roles
                ]
                if missing_roles:
                    await member.add_roles(
                        *missing_roles,
                        reason="Approved TalentHub application",
                    )

            talenthub_guild = bot.get_guild(TALENTHUB_GUILD_ID)
            application_channel = (
                talenthub_guild.get_channel(application["channel_id"])
                if talenthub_guild
                else None
            )
            if isinstance(application_channel, discord.TextChannel):
                try:
                    await application_channel.send(
                        f"✅ <@{pending['user_id']}> authorized and joined the required GoBig server(s).",
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                except discord.HTTPException:
                    logger.exception(
                        "Could not post server join confirmation for application %s",
                        pending["application_id"],
                    )
        except (aiohttp.ClientError, discord.HTTPException, aiosqlite.Error, ValueError):
            logger.exception(
                "Discord OAuth join failed for approved applicant %s",
                pending["user_id"],
            )
            return web.Response(
                text=(
                    "The GoBig join could not be completed. Contact TalentHub staff "
                    "to check role permissions, then retry authorization: "
                    f"{self.authorization_url(pending['user_id'], pending['application_id'])}"
                ),
                status=502,
                content_type="text/plain",
            )

        return web.Response(
            text="Authorization complete! You have joined the required GoBig server(s) and received your approved roles. You may close this page.",
            content_type="text/plain",
        )


class ApplicationReviewView(discord.ui.View):
    def __init__(self, manager: "TalentHubManager") -> None:
        super().__init__(timeout=None)
        self.manager = manager

    def _application_id(self, interaction: discord.Interaction) -> int:
        if interaction.message and interaction.message.embeds:
            description = interaction.message.embeds[0].description or ""
            match = re.search(r"application_id=(\d+)", description)
            if match:
                return int(match.group(1))
        return 0

    @discord.ui.button(
        label="Approve",
        style=discord.ButtonStyle.success,
        custom_id="gobig_talent_approve",
    )
    async def approve(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if (
            not interaction.guild
            or interaction.guild.id != TALENTHUB_GUILD_ID
            or not interaction.user.guild_permissions.administrator
        ):
            await interaction.response.send_message("Admins only.", ephemeral=True)
            return
        application = await db.get_talent_application(self._application_id(interaction))
        if not application or application["status"] != "pending":
            await interaction.response.send_message(
                "This application has already been reviewed.", ephemeral=True
            )
            return
        application_type = APPLICATIONS_BY_KEY[application["application_type"]]
        member = interaction.guild.get_member(application["applicant_id"])
        if member is None:
            try:
                member = await interaction.guild.fetch_member(application["applicant_id"])
            except discord.NotFound:
                await interaction.response.send_message(
                    "The applicant is no longer in this server.", ephemeral=True
                )
                return

        await interaction.response.defer(ephemeral=True, thinking=True)
        required_guild_ids = [MAIN_GUILD_ID]
        if application_type.key == "developer":
            required_guild_ids.append(ETERNAL_GUILD_ID)
        missing_guild_ids = []
        for guild_id in required_guild_ids:
            guild = self.manager.bot.get_guild(guild_id)
            if guild is None:
                await interaction.followup.send(
                    f"Required GoBig server `{guild_id}` is unavailable to the bot.",
                    ephemeral=True,
                )
                return
            try:
                target_member = guild.get_member(member.id)
                if target_member is None:
                    target_member = await guild.fetch_member(member.id)
            except discord.NotFound:
                missing_guild_ids.append(guild_id)
            except discord.HTTPException:
                logger.exception(
                    "Could not check member %s in guild %s before application approval",
                    member.id,
                    guild_id,
                )
                await interaction.followup.send(
                    "I couldn't verify the applicant's membership in the required GoBig servers. Try again shortly.",
                    ephemeral=True,
                )
                return
        if missing_guild_ids and not self.manager.oauth_ready:
            await interaction.followup.send(
                "Discord OAuth consent is required to automatically add this applicant "
                "to the main server (and GoBig Eternal for Developers). Configure "
                "`DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET`, and "
                "`DISCORD_REDIRECT_URI` before approving.",
                ephemeral=True,
            )
            return

        result = await db.review_talent_application(
            application["application_id"], interaction.user.id, approved=True
        )
        if not result:
            await interaction.followup.send(
                "This application was reviewed by someone else.", ephemeral=True
            )
            return

        role_assignment_failed = False
        role_names = await self.manager.approved_role_names(member.id)
        for guild_id in APPLICATION_GUILD_IDS:
            guild = self.manager.bot.get_guild(guild_id)
            if guild is None:
                continue
            try:
                configured_roles = await ensure_application_roles(guild)
                target_member = guild.get_member(member.id)
                if target_member is None:
                    try:
                        target_member = await guild.fetch_member(member.id)
                    except discord.NotFound:
                        continue
                missing_roles = [
                    configured_roles[name]
                    for name in role_names
                    if name in configured_roles
                    and configured_roles[name] not in target_member.roles
                ]
                if guild_id == ETERNAL_GUILD_ID:
                    team_role = discord.utils.get(
                        guild.roles, name=ETERNAL_TEAM_ROLE
                    )
                    if team_role and team_role not in target_member.roles:
                        missing_roles.append(team_role)
                if missing_roles:
                    await target_member.add_roles(
                        *missing_roles,
                        reason="TalentHub application approved",
                    )
            except discord.HTTPException:
                role_assignment_failed = True
                logger.exception(
                    "Application %s approved but roles could not be assigned in guild %s",
                    application["application_id"],
                    guild_id,
                )

        if interaction.message:
            await interaction.message.edit(
                content=(
                    f"✅ Approved by {interaction.user.mention}; roles assigned "
                    f"to the applicant in servers they have joined."
                    + (
                        " Role assignment needs staff attention in one or more servers."
                        if role_assignment_failed
                        else ""
                    )
                ),
                view=None,
            )
        if isinstance(interaction.channel, discord.TextChannel):
            await interaction.channel.send(
                f"🎉 {member.mention}, your **{application_type.title}** was approved!"
            )
        if missing_guild_ids:
            authorization_url = self.manager.create_oauth_url(
                member.id,
                application["application_id"],
            )
            target_names = [
                self.manager.bot.get_guild(guild_id).name
                for guild_id in missing_guild_ids
                if self.manager.bot.get_guild(guild_id)
            ]
            server_list = " and ".join(target_names)
            try:
                await member.send(
                    f"Your {application_type.title} was approved! To automatically join "
                    f"**{server_list}** and receive your approved roles, authorize the "
                    "GoBig bot on Discord. Discord requires your consent for this step.\n"
                    f"{authorization_url}"
                )
            except discord.HTTPException:
                logger.exception(
                    "Could not DM approved applicant %s their server authorization link",
                    member.id,
                )
                if isinstance(interaction.channel, discord.TextChannel):
                    try:
                        await interaction.channel.send(
                            f"{member.mention}, I couldn't DM you. Use this private "
                            f"authorization link to join {server_list}:\n{authorization_url}",
                            allowed_mentions=discord.AllowedMentions(users=True),
                        )
                    except discord.HTTPException:
                        logger.exception(
                            "Could not send approved applicant %s their OAuth link",
                            member.id,
                        )
        await interaction.followup.send(
            "Application approved. Their approved roles were assigned in servers "
            "they already belong to."
            + (
                " I sent them the required Discord consent link to join the remaining server(s)."
                if missing_guild_ids
                else ""
            ),
            ephemeral=True,
        )

    @discord.ui.button(
        label="Deny",
        style=discord.ButtonStyle.danger,
        custom_id="gobig_talent_deny",
    )
    async def deny(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if (
            not interaction.guild
            or interaction.guild.id != TALENTHUB_GUILD_ID
            or not interaction.user.guild_permissions.administrator
        ):
            await interaction.response.send_message("Admins only.", ephemeral=True)
            return
        application = await db.review_talent_application(
            self._application_id(interaction), interaction.user.id, approved=False
        )
        if not application:
            await interaction.response.send_message(
                "This application has already been reviewed.", ephemeral=True
            )
            return
        await interaction.response.edit_message(
            content=f"❌ Application denied by {interaction.user.mention}.",
            view=None,
        )
        if isinstance(interaction.channel, discord.TextChannel):
            await interaction.channel.send(
                f"Your **{APPLICATIONS_BY_KEY[application['application_type']].title}** "
                "was not approved. You may contact a server administrator if you have questions."
            )


class TalentHubManager:
    def __init__(self, bot: discord.Client) -> None:
        self.bot = bot
        self.pending_forms: dict[str, dict[str, Any]] = {}
        self.oauth = OAuthJoinFlow(self)

    @property
    def oauth_ready(self) -> bool:
        return self.oauth.ready

    def create_oauth_url(self, user_id: int, application_id: int) -> str:
        return self.oauth.authorization_url(user_id, application_id)

    async def approved_role_names(self, user_id: int) -> list[str]:
        applications = await db.get_approved_talent_applications(user_id)
        return list(
            dict.fromkeys(
                role_name
                for application in applications
                for role_name in application_role_names(
                    APPLICATIONS_BY_KEY[application["application_type"]],
                    application["answers"],
                )
            )
        )

    async def assign_approved_roles(self, member: discord.Member) -> None:
        role_names = await self.approved_role_names(member.id)
        if not role_names:
            return
        roles = await ensure_application_roles(member.guild)
        missing_roles = [
            roles[name]
            for name in role_names
            if name in roles and roles[name] not in member.roles
        ]
        if member.guild.id == ETERNAL_GUILD_ID:
            team_role = discord.utils.get(member.guild.roles, name=ETERNAL_TEAM_ROLE)
            if team_role and team_role not in member.roles:
                missing_roles.append(team_role)
        if missing_roles:
            await member.add_roles(
                *missing_roles,
                reason="Apply approved TalentHub roles when member joins",
            )

    @staticmethod
    def _find_channel(guild: discord.Guild, term: str) -> discord.TextChannel | None:
        for channel in guild.text_channels:
            name = channel.name.lower()
            if term in name and not name.startswith("apply-"):
                return channel
        return None

    async def ensure_panels(self, guild: discord.Guild) -> None:
        if guild.id != TALENTHUB_GUILD_ID:
            return
        await ensure_application_roles(guild)
        welcome_channel = self._find_channel(guild, "welcome")
        apply_channel = self._find_channel(guild, "apply")
        if welcome_channel is None or apply_channel is None:
            logger.error(
                "TalentHub channels missing in guild %s (welcome=%s, apply=%s); create channels containing those names",
                guild.id,
                bool(welcome_channel),
                bool(apply_channel),
            )
            return

        cfg = await db.get_guild_config(guild.id) or {}
        message = None
        message_id = cfg.get("apply_panel_message_id")
        if message_id:
            try:
                message = await apply_channel.fetch_message(message_id)
            except discord.NotFound:
                message = None
        if message is None:
            embed = discord.Embed(
                title="GoBig Studios TalentHub Applications",
                description=(
                    "Thanks for your interest in joining our team! Choose an application "
                    "below and complete both pages. Applications are reviewed fairly; "
                    "please submit honest answers and relevant examples."
                ),
                color=discord.Color.gold(),
            )
            message = await apply_channel.send(
                embed=embed,
                view=ApplicationSelectView(self),
            )
        else:
            await message.edit(view=ApplicationSelectView(self))
        await db.set_talent_panels(
            guild.id,
            welcome_channel.id,
            apply_channel.id,
            message.id,
        )
        await self.ensure_open_positions(guild)

    async def ensure_open_positions(self, guild: discord.Guild) -> None:
        channel = self._find_channel(guild, "open-position")
        if channel is None:
            logger.error("TalentHub #open-position channel missing in guild %s", guild.id)
            return
        cfg = await db.get_guild_config(guild.id) or {}
        message = None
        message_id = cfg.get("open_positions_message_id")
        if message_id:
            try:
                message = await channel.fetch_message(message_id)
            except discord.NotFound:
                message = None
        embed = discord.Embed(
            title="GoBig Studios — Open Positions",
            description=(
                "We’re building a collaborative team around discovering, developing, "
                "and growing Roblox experiences. We’re currently welcoming applications "
                "for the roles below. Choose **#apply** to submit your application; "
                "include honest answers and examples of relevant work."
            ),
            color=discord.Color.gold(),
        )
        for title, details in OPEN_POSITIONS:
            embed.add_field(name=title, value=details, inline=False)
        embed.set_footer(
            text="All applications are reviewed by the GoBig Studios team. No deal or position is guaranteed."
        )
        if message is None:
            message = await channel.send(embed=embed)
        else:
            await message.edit(embed=embed)
        await db.set_talenthub_server_panels(
            guild.id,
            open_positions_message_id=message.id,
        )

    async def ensure_eternal_setup(self, guild: discord.Guild) -> None:
        if guild.id != ETERNAL_GUILD_ID:
            return
        await ensure_application_roles(guild)
        team_role = None
        for name in (ETERNAL_TEAM_ROLE, *ETERNAL_PING_ROLES):
            role = discord.utils.get(guild.roles, name=name)
            if role is None:
                role = await guild.create_role(
                    name=name,
                    hoist=name == ETERNAL_TEAM_ROLE,
                    mentionable=False,
                    reason="GoBig Eternal role setup",
                )
            elif name == ETERNAL_TEAM_ROLE and not role.hoist:
                await role.edit(
                    hoist=True,
                    reason="Display the GoBig Eternal team role separately",
                )
            if name == ETERNAL_TEAM_ROLE:
                team_role = role

        if team_role is None:
            raise RuntimeError("Failed to create or find the GoBig Team role")
        members = guild.members
        if guild.member_count and len(members) < guild.member_count:
            members = await guild.chunk(cache=True)
        missing_team_role = [
            member
            for member in members
            if not member.bot and team_role not in member.roles
        ]
        semaphore = asyncio.Semaphore(5)

        async def assign_team_role(member: discord.Member) -> None:
            async with semaphore:
                try:
                    await member.add_roles(
                        team_role,
                        reason="Ensure GoBig Eternal team role",
                    )
                except discord.HTTPException:
                    logger.exception(
                        "Could not assign GoBig Team to member %s in guild %s",
                        member.id,
                        guild.id,
                    )

        if missing_team_role:
            await asyncio.gather(
                *(assign_team_role(member) for member in missing_team_role)
            )
            logger.info(
                "Assigned GoBig Team to %s existing members in guild %s",
                len(missing_team_role),
                guild.id,
            )

        channel = self._find_channel(guild, "role-select")
        if channel is None:
            channel = self._find_channel(guild, "ping-roles")
        if channel is None:
            category = discord.utils.find(
                lambda item: isinstance(item, discord.CategoryChannel)
                and "development" in item.name.lower(),
                guild.categories,
            )
            channel = await guild.create_text_channel(
                "role-select",
                category=category,
                topic="Choose the GoBig team skill roles you want pings for.",
                reason="GoBig Eternal self-assignable role menu",
            )

        cfg = await db.get_guild_config(guild.id) or {}
        message = None
        message_id = cfg.get("eternal_role_panel_message_id")
        if message_id:
            try:
                message = await channel.fetch_message(message_id)
            except discord.NotFound:
                message = None
        embed = discord.Embed(
            title="GoBig Eternal — Team & Ping Roles",
            description=(
                f"Every member receives **{ETERNAL_TEAM_ROLE}** when they join. "
                "Use the menu below to add or remove the skill roles you want "
                "to be pinged for. Selecting a role toggles it."
            ),
            color=discord.Color.gold(),
        )
        embed.add_field(
            name="Available pings",
            value=", ".join(ETERNAL_PING_ROLES),
            inline=False,
        )
        if message is None:
            message = await channel.send(embed=embed, view=EternalRoleSelectView())
        else:
            await message.edit(embed=embed, view=EternalRoleSelectView())
        await db.set_talenthub_server_panels(
            guild.id,
            eternal_role_channel_id=channel.id,
            eternal_role_panel_message_id=message.id,
        )

    async def welcome_member(self, member: discord.Member) -> None:
        if member.guild.id != TALENTHUB_GUILD_ID:
            return
        cfg = await db.get_guild_config(member.guild.id) or {}
        channel = member.guild.get_channel(cfg.get("welcome_channel_id") or 0)
        if not isinstance(channel, discord.TextChannel):
            channel = self._find_channel(member.guild, "welcome")
        if not isinstance(channel, discord.TextChannel):
            logger.error("TalentHub welcome channel missing in guild %s", member.guild.id)
            return
        embed = discord.Embed(
            title=f"Welcome to GoBig Studios, {member.display_name}!",
            description=(
                f"Welcome {member.mention} to the GoBig Studios TalentHub!\n\n"
                "Please read **#information**, check **#open-position**, and visit "
                "**#apply** to apply for a role. We’re glad you’re here!"
            ),
            color=discord.Color.gold(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        await channel.send(
            content=member.mention,
            embed=embed,
            allowed_mentions=discord.AllowedMentions(users=True),
        )

    async def create_review_ticket(
        self,
        guild: discord.Guild | None,
        applicant: discord.abc.User,
        application_type: ApplicationType,
        answers: dict[str, str],
    ) -> discord.TextChannel:
        if guild is None or guild.id != TALENTHUB_GUILD_ID:
            raise RuntimeError("TalentHub applications can only be submitted in the configured server")
        category = discord.utils.find(
            lambda channel: isinstance(channel, discord.CategoryChannel)
            and "application" in channel.name.lower(),
            guild.categories,
        )
        if category is None:
            category = await guild.create_category(
                "Applications",
                reason="TalentHub application review",
            )
        overwrites: dict[Any, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False)
        }
        bot_member = guild.me
        if bot_member:
            overwrites[bot_member] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                manage_channels=True,
                attach_files=True,
            )
        member = guild.get_member(applicant.id)
        if member is None:
            member = await guild.fetch_member(applicant.id)
        overwrites[member] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            attach_files=True,
        )
        for role in guild.roles:
            if role.is_default():
                continue
            if role.permissions.administrator:
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                    manage_messages=True,
                )
            else:
                overwrites[role] = discord.PermissionOverwrite(view_channel=False)
        slug = re.sub(r"[^a-z0-9-]", "-", member.name.lower()).strip("-") or "applicant"
        channel = await guild.create_text_channel(
            name=f"apply-{application_type.key}-{slug[:30]}",
            category=category,
            overwrites=overwrites,
            topic=f"{application_type.title} for {member} ({member.id})",
            reason="TalentHub application submitted",
        )
        application_id = None
        try:
            application_id = await db.create_talent_application(
                guild.id,
                member.id,
                application_type.key,
                answers,
                channel.id,
            )
            header_embed = discord.Embed(
                title=application_type.title,
                description=(
                    f"application_id={application_id}\n"
                    f"**Applicant:** {member.mention}\n"
                    f"**Submitted:** <t:{int(time.time())}:F>"
                ),
                color=discord.Color.gold(),
            )
            answer_embeds = []
            for page in range(2):
                embed = discord.Embed(
                    title=f"{application_type.title} — Page {page + 1}/2",
                    color=discord.Color.gold(),
                )
                for question_key, label, _ in application_type.questions[
                    page * 4 : page * 4 + 4
                ]:
                    embed.add_field(
                        name=label[:256],
                        value=answers.get(question_key, "No answer provided")[:1024],
                        inline=False,
                    )
                answer_embeds.append(embed)
            await channel.send(
                content=member.mention,
                embeds=[header_embed, answer_embeds[0]],
                view=ApplicationReviewView(self),
                allowed_mentions=discord.AllowedMentions(users=True),
            )
            await channel.send(embed=answer_embeds[1])
        except (discord.HTTPException, aiosqlite.Error):
            if application_id is not None:
                await db.delete_unsubmitted_talent_application(application_id)
            try:
                await channel.delete(reason="Application submission could not be saved")
            except discord.HTTPException:
                logger.exception(
                    "Could not remove incomplete TalentHub application channel %s",
                    channel.id,
                )
            logger.exception(
                "Could not save/post TalentHub application for %s", member.id
            )
            raise
        return channel
