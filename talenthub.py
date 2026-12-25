import logging
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any

import discord
import aiosqlite

import database as db

logger = logging.getLogger("gobig.talenthub")

TALENTHUB_GUILD_ID = 1556737624956211280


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
        role = discord.utils.get(
            interaction.guild.roles, name=application_type.role_name
        )
        if role is None:
            await interaction.response.send_message(
                f"Create the **{application_type.role_name}** role first, then approve this application.",
                ephemeral=True,
            )
            return
        member = interaction.guild.get_member(application["applicant_id"])
        if member is None:
            try:
                member = await interaction.guild.fetch_member(application["applicant_id"])
            except discord.NotFound:
                await interaction.response.send_message(
                    "The applicant is no longer in this server.", ephemeral=True
                )
                return
        try:
            if role not in member.roles:
                await member.add_roles(role, reason="TalentHub application approved")
        except discord.Forbidden:
            await interaction.response.send_message(
                "Could not assign the role. Check the bot's Manage Roles permission and role hierarchy.",
                ephemeral=True,
            )
            return
        result = await db.review_talent_application(
            application["application_id"], interaction.user.id, approved=True
        )
        if not result:
            await interaction.response.send_message(
                "This application was reviewed by someone else.", ephemeral=True
            )
            return
        await interaction.response.edit_message(
            content=(
                f"✅ Approved by {interaction.user.mention}; "
                f"{member.mention} received {role.mention}."
            ),
            view=None,
        )
        if isinstance(interaction.channel, discord.TextChannel):
            await interaction.channel.send(
                f"🎉 {member.mention}, your **{application_type.title}** was approved "
                f"and you received {role.mention}."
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
