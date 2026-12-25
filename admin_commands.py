import discord
from discord import app_commands
from discord.ext import commands

import database as db
from embeds import build_discovery_embed
from scouting import ClaimButtonView


class AdminCommandsCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    priority_group = app_commands.Group(
        name="priority",
        description="Admin-only Priority acquisition lead controls",
        default_permissions=discord.Permissions(administrator=True),
    )

    @priority_group.command(name="add", description="Mark a Universe ID as an Admin Priority lead")
    @app_commands.describe(universe_id="Roblox Universe ID from the discovery embed")
    async def priority_add(self, interaction: discord.Interaction, universe_id: str) -> None:
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        if not universe_id.isdigit():
            await interaction.response.send_message("❌ Universe ID must be numbers only.", ephemeral=True)
            return

        uid = int(universe_id)
        updated = await db.set_game_priority(uid, 1)
        if not updated:
            await interaction.response.send_message(f"❌ Universe ID `{uid}` was not found in the database yet.", ephemeral=True)
            return

        game = await db.get_game(uid)
        ccu_stats = await db.get_ccu_stats(uid)
        embed = build_discovery_embed(game, ccu_stats, channel_type="rising-games")
        await interaction.response.send_message(
            f"⭐ **Marked `{game['name']}` (`{uid}`) as PRIORITY!**",
            embed=embed,
            view=ClaimButtonView(),
        )

    @priority_group.command(name="remove", description="Remove Priority status from a Universe ID")
    @app_commands.describe(universe_id="Roblox Universe ID")
    async def priority_remove(self, interaction: discord.Interaction, universe_id: str) -> None:
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        if not universe_id.isdigit():
            await interaction.response.send_message("❌ Universe ID must be numbers only.", ephemeral=True)
            return

        uid = int(universe_id)
        updated = await db.set_game_priority(uid, 0)
        if not updated:
            await interaction.response.send_message(f"❌ Universe ID `{uid}` not found.", ephemeral=True)
            return

        await interaction.response.send_message(f"✅ Removed Priority status from Universe ID `{uid}`.", ephemeral=True)

    @priority_group.command(name="list", description="View all current Priority acquisition leads")
    async def priority_list(self, interaction: discord.Interaction) -> None:
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return

        games = await db.get_priority_games()
        if not games:
            await interaction.response.send_message("⭐ No Priority games are active right now.", ephemeral=True)
            return

        lines = [
            f"⭐ **{g['name']}** (`{g['universe_id']}`) — CCU: `{g['playing']:,}` | Visits: `{g['visits']:,}` | Score: `{g['score']}/100`"
            for g in games
        ]
        embed = discord.Embed(
            title="⭐ GoBig Studios — Priority Leads",
            description="\n".join(lines),
            color=discord.Color.gold(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
