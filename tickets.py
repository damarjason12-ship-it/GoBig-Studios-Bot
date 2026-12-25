import logging
import re
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import discord
from discord import app_commands
from discord.ext import commands

import database as db

logger = logging.getLogger("gobig.tickets")


class GameStatsModal(discord.ui.Modal, title="Submit Game Stats"):
    game_link = discord.ui.TextInput(
        label="Game Link",
        placeholder="https://www.roblox.com/games/...",
        max_length=300,
    )
    universe_id = discord.ui.TextInput(
        label="Universe ID",
        placeholder="Numbers only",
        max_length=30,
    )
    ccu = discord.ui.TextInput(
        label="Current CCU",
        placeholder="Current concurrent players",
        max_length=20,
    )
    visits = discord.ui.TextInput(
        label="Visits",
        placeholder="Total visits",
        max_length=30,
    )
    revenue = discord.ui.TextInput(
        label="Revenue",
        placeholder="Estimated revenue and currency",
        max_length=100,
    )

    def __init__(self, cog: "TicketCog", guild_id: int, user_id: int) -> None:
        super().__init__()
        self.cog = cog
        self.guild_id = guild_id
        self.user_id = user_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or interaction.user.id != self.user_id:
            await interaction.response.send_message("This form is no longer available.", ephemeral=True)
            return
        parsed_link = urlparse(self.game_link.value.strip())
        if (
            parsed_link.scheme != "https"
            or parsed_link.hostname not in {"roblox.com", "www.roblox.com"}
            or not re.match(r"/games/\d+(?:/|$)", parsed_link.path)
        ):
            await interaction.response.send_message(
                "Enter a valid Roblox game link.", ephemeral=True
            )
            return
        if not self.universe_id.value.isdigit():
            await interaction.response.send_message(
                "Universe ID must contain digits only.", ephemeral=True
            )
            return
        try:
            current_ccu = int(self.ccu.value.replace(",", ""))
            total_visits = int(self.visits.value.replace(",", ""))
        except ValueError:
            await interaction.response.send_message(
                "CCU and Visits must be whole numbers.", ephemeral=True
            )
            return
        now = int(time.time())
        self.cog.pending_game_forms = {
            form_id: data
            for form_id, data in self.cog.pending_game_forms.items()
            if now - data["created_ts"] <= 600
        }
        form_id = uuid.uuid4().hex
        self.cog.pending_game_forms[form_id] = {
            "guild_id": self.guild_id,
            "user_id": self.user_id,
            "game_link": self.game_link.value.strip(),
            "universe_id": int(self.universe_id.value),
            "ccu": current_ccu,
            "visits": total_visits,
            "revenue": self.revenue.value.strip(),
            "created_ts": now,
        }
        await interaction.response.send_message(
            "Game details saved for this form. Click below to enter the asking price and create the ticket.",
            view=AskingPriceView(self.cog, form_id),
            ephemeral=True,
        )


class AskingPriceModal(discord.ui.Modal, title="Asking Price"):
    asking_price = discord.ui.TextInput(
        label="Asking Price",
        placeholder="Amount and currency, or 'Not provided'",
        max_length=100,
    )

    def __init__(self, cog: "TicketCog", form_id: str) -> None:
        super().__init__()
        self.cog = cog
        self.form_id = form_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        data = self.cog.pending_game_forms.pop(self.form_id, None)
        if (
            not data
            or not interaction.guild
            or interaction.user.id != data["user_id"]
            or interaction.guild.id != data["guild_id"]
        ):
            await interaction.response.send_message(
                "This game stats form expired. Please start again from the ticket panel.",
                ephemeral=True,
            )
            return
        data["asking_price"] = self.asking_price.value.strip()
        channel = await self.cog.open_ticket(
            interaction.guild,
            interaction.user,
            "game_stats",
            data,
        )
        await interaction.response.send_message(
            f"✅ Game stats ticket created: {channel.mention}",
            ephemeral=True,
        )


class AskingPriceView(discord.ui.View):
    def __init__(self, cog: "TicketCog", form_id: str) -> None:
        super().__init__(timeout=600)
        self.cog = cog
        self.form_id = form_id

    @discord.ui.button(
        label="Enter Asking Price",
        style=discord.ButtonStyle.primary,
        custom_id="gobig_ticket_asking_price",
    )
    async def enter_asking_price(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.send_modal(
            AskingPriceModal(self.cog, self.form_id)
        )


class TicketPanelView(discord.ui.View):
    def __init__(self, cog: "TicketCog") -> None:
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label="Submit Game Stats",
        style=discord.ButtonStyle.primary,
        emoji="📊",
        custom_id="gobig_ticket_game_stats",
    )
    async def game_stats(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not interaction.guild:
            await interaction.response.send_message("Use this in a server.", ephemeral=True)
            return
        await interaction.response.send_modal(
            GameStatsModal(self.cog, interaction.guild.id, interaction.user.id)
        )

    @discord.ui.button(
        label="Acquisition / Partnership",
        style=discord.ButtonStyle.success,
        emoji="🤝",
        custom_id="gobig_ticket_acquisition",
    )
    async def acquisition(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self._open_simple(interaction, "acquisition")

    @discord.ui.button(
        label="General Support",
        style=discord.ButtonStyle.secondary,
        emoji="💬",
        custom_id="gobig_ticket_support",
    )
    async def support(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self._open_simple(interaction, "support")

    async def _open_simple(
        self, interaction: discord.Interaction, ticket_type: str
    ) -> None:
        if not interaction.guild:
            await interaction.response.send_message("Use this in a server.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        channel = await self.cog.open_ticket(
            interaction.guild, interaction.user, ticket_type, {}
        )
        await interaction.followup.send(
            f"✅ Ticket created: {channel.mention}", ephemeral=True
        )


class TicketControlsView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    async def _ticket(
        self, interaction: discord.Interaction
    ) -> dict[str, Any] | None:
        ticket = await db.get_ticket_by_channel(interaction.channel_id)
        if not ticket:
            await interaction.response.send_message(
                "❌ Ticket record not found.", ephemeral=True
            )
            return None
        return ticket

    @discord.ui.button(
        label="Claim",
        style=discord.ButtonStyle.primary,
        custom_id="gobig_ticket_claim",
    )
    async def claim_ticket(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not interaction.guild or not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        ticket = await self._ticket(interaction)
        if not ticket:
            return
        if ticket["status"] != "open":
            await interaction.response.send_message(
                "This ticket is not open.", ephemeral=True
            )
            return
        await db.update_ticket(ticket["ticket_id"], claimed_by=interaction.user.id)
        await interaction.response.send_message(
            f"✅ Ticket claimed by {interaction.user.mention}.", ephemeral=False
        )

    @discord.ui.button(
        label="Close",
        style=discord.ButtonStyle.secondary,
        custom_id="gobig_ticket_close",
    )
    async def close_ticket(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        ticket = await self._ticket(interaction)
        if not ticket:
            return
        if (
            interaction.user.id != ticket["opener_id"]
            and not interaction.user.guild_permissions.administrator
        ):
            await interaction.response.send_message(
                "Only the ticket opener or an admin can close this ticket.",
                ephemeral=True,
            )
            return
        if ticket["status"] != "open":
            await interaction.response.send_message(
                "This ticket is already closed.", ephemeral=True
            )
            return
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message("Invalid ticket channel.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        await self._save_transcript(interaction, ticket)
        opener = interaction.guild.get_member(ticket["opener_id"])
        if opener is None:
            try:
                opener = await interaction.guild.fetch_member(ticket["opener_id"])
            except discord.NotFound:
                opener = None
        if opener:
            await interaction.channel.set_permissions(
                opener,
                view_channel=True,
                send_messages=False,
                read_message_history=True,
            )
        await db.update_ticket(
            ticket["ticket_id"], status="closed", closed_ts=int(time.time())
        )
        await interaction.channel.send(
            f"🔒 Ticket closed by {interaction.user.mention}. An admin can reopen it."
        )
        await interaction.followup.send(
            "Ticket closed and transcript saved.", ephemeral=True
        )

    @discord.ui.button(
        label="Reopen",
        style=discord.ButtonStyle.success,
        custom_id="gobig_ticket_reopen",
    )
    async def reopen_ticket(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not interaction.guild or not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        ticket = await self._ticket(interaction)
        if not ticket:
            return
        if ticket["status"] != "closed":
            await interaction.response.send_message(
                "This ticket is not closed.", ephemeral=True
            )
            return
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message("Invalid ticket channel.", ephemeral=True)
            return
        opener = interaction.guild.get_member(ticket["opener_id"])
        if opener is None:
            try:
                opener = await interaction.guild.fetch_member(ticket["opener_id"])
            except discord.NotFound:
                opener = None
        if opener:
            await interaction.channel.set_permissions(
                opener,
                view_channel=True,
                send_messages=True,
                read_message_history=True,
            )
        await db.update_ticket(
            ticket["ticket_id"], status="open", closed_ts=None
        )
        await interaction.response.send_message(
            f"🔓 Ticket reopened by {interaction.user.mention}."
        )

    @discord.ui.button(
        label="Delete",
        style=discord.ButtonStyle.danger,
        custom_id="gobig_ticket_delete",
    )
    async def delete_ticket(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not interaction.guild or not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        ticket = await self._ticket(interaction)
        if not ticket:
            return
        if not isinstance(interaction.channel, discord.TextChannel):
            await interaction.response.send_message("Invalid ticket channel.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        if ticket["status"] == "open":
            await self._save_transcript(interaction, ticket)
        await db.update_ticket(ticket["ticket_id"], status="deleted")
        await interaction.followup.send("Deleting ticket channel…", ephemeral=True)
        await interaction.channel.delete(
            reason=f"Ticket deleted by admin {interaction.user}"
        )

    async def _save_transcript(
        self, interaction: discord.Interaction, ticket: dict[str, Any]
    ) -> None:
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            return
        directory = Path("ticket_transcripts")
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"ticket-{ticket['ticket_id']}.txt"
        with path.open("w", encoding="utf-8") as transcript_file:
            found_message = False
            async for message in channel.history(limit=None, oldest_first=True):
                found_message = True
                attachments = " ".join(
                    attachment.url for attachment in message.attachments
                )
                transcript_file.write(
                    f"[{message.created_at.isoformat()}] {message.author} "
                    f"({message.author.id}): {message.content}"
                    f"{' ' + attachments if attachments else ''}\n"
                )
            if not found_message:
                transcript_file.write("(No messages)\n")
        await db.update_ticket(ticket["ticket_id"], transcript_path=str(path))

        cfg = await db.get_guild_config(interaction.guild.id) or {}
        staff_channel = interaction.guild.get_channel(
            cfg.get("staff_reports_channel_id") or 0
        )
        if isinstance(staff_channel, discord.TextChannel) and path.stat().st_size <= 7_000_000:
            try:
                await staff_channel.send(
                    content=f"📄 Transcript for ticket {channel.mention} (ticket ID {ticket['ticket_id']}).",
                    file=discord.File(str(path)),
                )
            except discord.HTTPException:
                logger.exception("Could not upload transcript for ticket %s", ticket["ticket_id"])
        elif isinstance(staff_channel, discord.TextChannel):
            logger.warning(
                "Transcript for ticket %s exceeds upload limit; saved at %s",
                ticket["ticket_id"],
                path,
            )


class TicketCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.pending_game_forms: dict[str, dict[str, Any]] = {}

    async def ensure_panel(self, guild: discord.Guild) -> None:
        cfg = await db.get_guild_config(guild.id) or {}
        panel_channel = guild.get_channel(cfg.get("tickets_channel_id") or 0)
        if not isinstance(panel_channel, discord.TextChannel):
            logger.error("Tickets panel channel missing in guild %s", guild.id)
            return
        message = None
        message_id = cfg.get("ticket_panel_message_id")
        if message_id:
            try:
                message = await panel_channel.fetch_message(message_id)
            except discord.NotFound:
                message = None
        if message is None:
            embed = discord.Embed(
                title="GoBig Studios — Support & Acquisition Tickets",
                description=(
                    "Choose a button below to open a private ticket. "
                    "Game stats submissions ask for the game link, Universe ID, "
                    "CCU, visits, revenue, and asking price."
                ),
                color=discord.Color.blurple(),
            )
            message = await panel_channel.send(
                embed=embed, view=TicketPanelView(self)
            )
            await db.set_ticket_panel_message_id(guild.id, message.id)
        else:
            await message.edit(view=TicketPanelView(self))

    async def open_ticket(
        self,
        guild: discord.Guild,
        user: discord.abc.User,
        ticket_type: str,
        details: dict[str, Any],
    ) -> discord.TextChannel:
        cfg = await db.get_guild_config(guild.id) or {}
        category = guild.get_channel(cfg.get("category_id") or 0)
        if not isinstance(category, discord.CategoryChannel):
            category = None
        bot_member = guild.me
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False)
        }
        overwrites[user] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            attach_files=True,
        )
        if bot_member:
            overwrites[bot_member] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                manage_channels=True,
            )
        base_name = re.sub(r"[^a-z0-9-]", "-", user.name.lower()).strip("-") or "user"
        channel = await guild.create_text_channel(
            name=f"ticket-{ticket_type[:12]}-{base_name[:30]}",
            category=category,
            overwrites=overwrites,
            topic=f"{ticket_type} ticket opened by {user} ({user.id})",
            reason=f"GoBig support ticket opened by {user}",
        )
        ticket_id = await db.create_ticket(
            guild.id,
            channel.id,
            user.id,
            ticket_type,
            **details,
        )
        lines = [
            f"**Ticket ID:** `{ticket_id}`",
            f"**Type:** `{ticket_type.replace('_', ' ').title()}`",
            f"**Opened by:** {user.mention}",
        ]
        for key, label in (
            ("game_link", "Game Link"),
            ("universe_id", "Universe ID"),
            ("ccu", "Current CCU"),
            ("visits", "Visits"),
            ("revenue", "Revenue"),
            ("asking_price", "Asking Price"),
        ):
            if details.get(key) is not None:
                lines.append(f"**{label}:** {details[key]}")
        await channel.send(
            content=user.mention,
            embed=discord.Embed(
                title=f"GoBig Ticket #{ticket_id}",
                description="\n".join(lines),
                color=discord.Color.blurple(),
            ),
            view=TicketControlsView(),
        )
        return channel

    @app_commands.command(name="ticket-panel", description="Repost the GoBig ticket panel")
    @app_commands.default_permissions(administrator=True)
    async def ticket_panel(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        await self.ensure_panel(interaction.guild)
        await interaction.response.send_message(
            "✅ Ticket panel checked or posted.", ephemeral=True
        )
