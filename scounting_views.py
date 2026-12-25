import re
import time
import discord
import database as db


class ProofModal(discord.ui.Modal, title="Submit Outreach Proof"):
    proof_note = discord.ui.TextInput(
        label="How did you contact the owner?",
        placeholder="e.g., Messaged owner @Username on Discord / Roblox messages",
        required=True,
        max_length=300,
    )
    proof_link = discord.ui.TextInput(
        label="Screenshot / Image URL (or paste message)",
        placeholder="https://discordapp.com... or screenshot link",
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
            content=f"✅ **Approved by {interaction.user.mention}** — Awarded **+{sp} SP** to <@{claim['scout_id']}>!",
            view=None,
        )

        thread = interaction.guild.get_thread(claim["thread_id"])
        if isinstance(thread, discord.Thread):
            await thread.send(f"🎉 **Outreach Verified by {interaction.user.mention}!** You earned **+{sp} SP**.")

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
            content=f"❌ **Rejected by {interaction.user.mention}** — 0 SP awarded to <@{claim['scout_id']}>.",
            view=None,
        )


class ThreadActionsView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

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
