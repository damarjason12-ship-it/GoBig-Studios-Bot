import random

import discord
from discord import app_commands
from discord.ext import commands

import database as db
from talenthub import MAIN_GUILD_ID


EXAM_QUESTIONS = (
    (
        "Which game is the strongest initial GoBig target?",
        (
            "A game with under 250,000 visits and at least 500 current players",
            "A game with millions of visits and no current players",
            "Any game with a large Discord server",
            "A game chosen only because its owner is online",
        ),
        0,
    ),
    (
        "Which deal types may GoBig discuss with an interested owner?",
        (
            "Only a full purchase",
            "A percentage purchase, full purchase, or LiveOps partnership",
            "Only free promotion",
            "A guaranteed revenue amount set by the scout",
        ),
        1,
    ),
    (
        "How should you introduce yourself in initial outreach?",
        (
            "Claim to be a Roblox employee",
            "Send repeated messages until the owner replies",
            "Identify yourself honestly as reaching out from GoBig Studios",
            "Promise a purchase before the team reviews the game",
        ),
        2,
    ),
    (
        "What should you include in the initial outreach message?",
        (
            "A clear business inquiry and a link to the game",
            "The owner's personal information",
            "A made-up offer with a deadline",
            "A request for the owner's account password",
        ),
        0,
    ),
    (
        "When may a scout promise specific purchase terms?",
        (
            "Whenever the owner asks",
            "Only after an authorized GoBig representative approves the terms",
            "After the first message",
            "Never discuss that the team may evaluate a deal",
        ),
        1,
    ),
    (
        "The owner responds positively. What is the appropriate next step?",
        (
            "Ask whether they are open to discussing a deal and coordinate a group chat",
            "Tell them the deal is already approved",
            "Post their private response publicly",
            "Stop replying and mark the lead complete",
        ),
        0,
    ),
    (
        "When is a polite follow-up appropriate if the owner has not replied?",
        (
            "Every hour",
            "After 1–3 days",
            "Immediately, with a threat to remove the game",
            "Never",
        ),
        1,
    ),
    (
        "When are Scout Points awarded for outreach?",
        (
            "As soon as a game is claimed",
            "When the scout posts any game link",
            "Only after an admin approves submitted proof",
            "When the scout passes the exam",
        ),
        2,
    ),
    (
        "What should a scout do with a game claim?",
        (
            "Use the two-hour claim window for outreach and submit accurate proof",
            "Claim it indefinitely without contacting the owner",
            "Share the private scouting thread with everyone",
            "Submit proof copied from another scout",
        ),
        0,
    ),
    (
        "What is the passing score for the Scout exam?",
        (
            "50% (5 of 10)",
            "70% (7 of 10)",
            "80% (8 of 10)",
            "100% (10 of 10)",
        ),
        2,
    ),
)


def randomized_questions():
    questions = []
    for prompt, answers, correct_index in random.sample(EXAM_QUESTIONS, len(EXAM_QUESTIONS)):
        shuffled = list(enumerate(answers))
        random.shuffle(shuffled)
        options = [answer for _, answer in shuffled]
        correct = next(i for i, (original, _) in enumerate(shuffled) if original == correct_index)
        questions.append((prompt, options, correct))
    return questions


def question_embed(index: int, prompt: str, options: list[str], score: int) -> discord.Embed:
    labels = "ABCD"
    choices = "\n".join(
        f"**{labels[i]}.** {answer}" for i, answer in enumerate(options)
    )
    return discord.Embed(
        title=f"GoBig Studios Scout Exam · Question {index + 1}/10",
        description=f"{prompt}\n\n{choices}",
        color=discord.Color.blurple(),
    ).set_footer(text=f"Correct answers so far: {score}")


class ExamQuestionView(discord.ui.View):
    def __init__(
        self,
        cog: "TrialExamCog",
        user_id: int,
        guild_id: int,
        questions: list[tuple[str, list[str], int]],
        index: int = 0,
        score: int = 0,
    ) -> None:
        super().__init__(timeout=600)
        self.cog = cog
        self.user_id = user_id
        self.guild_id = guild_id
        self.questions = questions
        self.index = index
        self.score = score

        for answer_index in range(4):
            button = discord.ui.Button(
                label="ABCD"[answer_index],
                style=discord.ButtonStyle.primary,
                custom_id=f"gobig_exam_answer_{answer_index}",
            )

            async def answer_callback(
                interaction: discord.Interaction, selected: int = answer_index
            ) -> None:
                await self.answer(interaction, selected)

            button.callback = answer_callback
            self.add_item(button)

    async def answer(self, interaction: discord.Interaction, selected: int) -> None:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "This exam belongs to another scout.", ephemeral=True
            )
            return
        prompt, options, correct = self.questions[self.index]
        score = self.score + int(selected == correct)
        next_index = self.index + 1
        if next_index < len(self.questions):
            next_prompt, next_options, _ = self.questions[next_index]
            view = ExamQuestionView(
                self.cog,
                self.user_id,
                self.guild_id,
                self.questions,
                next_index,
                score,
            )
            await interaction.response.edit_message(
                embed=question_embed(next_index, next_prompt, next_options, score),
                view=view,
            )
            return

        passed = score >= 8
        attempt = await db.create_exam_attempt(
            self.guild_id, self.user_id, score, len(self.questions), passed
        )
        if not attempt:
            await interaction.response.edit_message(
                content="❌ The maximum of two exam attempts has been reached.",
                embed=None,
                view=None,
            )
            return

        result = discord.Embed(
            title="Scout Exam Result",
            description=(
                f"**Score:** {score}/10 ({score * 10}%)\n"
                f"**Attempt:** {attempt['attempt_number']}/2\n"
                + (
                    "✅ You passed. An admin must approve your result before "
                    "Game Bot Access is granted."
                    if passed
                    else "❌ You did not reach the 80% passing score."
                )
            ),
            color=discord.Color.green() if passed else discord.Color.red(),
        )
        if passed:
            guild = interaction.guild
            cfg = await db.get_guild_config(self.guild_id) or {}
            queue = guild.get_channel(cfg.get("staff_reports_channel_id") or 0) if guild else None
            if not isinstance(queue, discord.TextChannel):
                result.description += "\nThe admin approval queue is not configured; please notify an admin."
            else:
                queue_embed = discord.Embed(
                    title="📝 Scout Exam Passed — Approval Needed",
                    description=(
                        f"exam_attempt_id={attempt['attempt_id']}\n"
                        f"**Scout:** <@{self.user_id}>\n"
                        f"**Score:** {score}/10 ({score * 10}%)\n"
                        f"**Attempt:** {attempt['attempt_number']}/2"
                    ),
                    color=discord.Color.gold(),
                )
                await queue.send(embed=queue_embed, view=ExamApprovalView())
        await interaction.response.edit_message(embed=result, view=None)


class ExamApprovalView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    def _attempt_id(self, interaction: discord.Interaction) -> int:
        if interaction.message and interaction.message.embeds:
            description = interaction.message.embeds[0].description or ""
            import re
            match = re.search(r"exam_attempt_id=(\d+)", description)
            if match:
                return int(match.group(1))
        return 0

    @discord.ui.button(
        label="Approve — Grant Access",
        style=discord.ButtonStyle.success,
        custom_id="gobig_exam_approve",
    )
    async def approve(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not interaction.guild or not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        attempt = await db.get_exam_attempt(self._attempt_id(interaction))
        if not attempt or attempt["status"] != "pending_approval":
            await interaction.response.send_message(
                "⚠️ This exam result was already reviewed or is invalid.",
                ephemeral=True,
            )
            return
        cfg = await db.get_guild_config(interaction.guild.id) or {}
        role = interaction.guild.get_role(cfg.get("access_role_id") or 0)
        if role is None:
            role = discord.utils.get(interaction.guild.roles, name="Game Bot Access")
        if role is None:
            await interaction.response.send_message(
                "❌ The Game Bot Access role is missing.", ephemeral=True
            )
            return
        member = interaction.guild.get_member(attempt["user_id"])
        if member is None:
            try:
                member = await interaction.guild.fetch_member(attempt["user_id"])
            except discord.NotFound:
                await interaction.response.send_message(
                    "❌ The scout is no longer in this server.", ephemeral=True
                )
                return
        result = await db.review_exam_attempt(
            attempt["attempt_id"], interaction.user.id, approve=True
        )
        if not result:
            await interaction.response.send_message(
                "⚠️ This exam result was already reviewed.", ephemeral=True
            )
            return
        await interaction.response.edit_message(
            content=f"✅ Approved by {interaction.user.mention}; {member.mention} received {role.mention}.",
            view=None,
        )

    @discord.ui.button(
        label="Deny",
        style=discord.ButtonStyle.danger,
        custom_id="gobig_exam_deny",
    )
    async def deny(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not interaction.guild or not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ Admins only.", ephemeral=True)
            return
        result = await db.review_exam_attempt(
            self._attempt_id(interaction), interaction.user.id, approve=False
        )
        if not result:
            await interaction.response.send_message(
                "⚠️ This exam result was already reviewed or is invalid.",
                ephemeral=True,
            )
            return
        try:
            await member.add_roles(role, reason="Scout exam approved")
        except discord.HTTPException:
            await db.reset_exam_approval(attempt["attempt_id"])
            await interaction.response.send_message(
                "❌ Could not grant Game Bot Access. The result was returned to the approval queue.",
                ephemeral=True,
            )
            return
        await interaction.response.edit_message(
            content=f"❌ Denied by {interaction.user.mention}; no access role was granted.",
            view=None,
        )


class TrialExamCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.guilds(discord.Object(id=MAIN_GUILD_ID))
    @app_commands.command(name="exam", description="Take the 10-question GoBig Studios Scout exam")
    async def exam(self, interaction: discord.Interaction) -> None:
        if (
            not interaction.guild
            or interaction.guild.id != MAIN_GUILD_ID
            or not isinstance(interaction.user, discord.Member)
        ):
            await interaction.response.send_message(
                "The Scout exam is available to everyone in the GoBig main server.",
                ephemeral=True,
            )
            return
        attempts = await db.get_exam_attempt_count(
            interaction.guild.id, interaction.user.id
        )
        previous_attempt = await db.get_latest_exam_attempt(
            interaction.guild.id, interaction.user.id
        )
        if previous_attempt and previous_attempt["status"] in {
            "pending_approval",
            "approved",
            "denied",
        }:
            status_message = {
                "pending_approval": "Your passing result is waiting for admin review.",
                "approved": "Your exam was already approved.",
                "denied": "An admin already reviewed your exam result; contact staff.",
            }[previous_attempt["status"]]
            await interaction.response.send_message(
                f"You have already taken the Scout exam. {status_message}",
                ephemeral=True,
            )
            return
        if attempts >= 2:
            await interaction.response.send_message(
                "You have already taken the Scout exam twice and used both attempts. Please contact an admin.",
                ephemeral=True,
            )
            return
        cfg = await db.get_guild_config(interaction.guild.id) or {}
        if not isinstance(
            interaction.guild.get_channel(cfg.get("staff_reports_channel_id") or 0),
            discord.TextChannel,
        ):
            await interaction.response.send_message(
                "❌ The admin approval queue is not configured yet. Please notify an admin.",
                ephemeral=True,
            )
            return

        questions = randomized_questions()
        first_prompt, first_options, _ = questions[0]
        view = ExamQuestionView(
            self, interaction.user.id, interaction.guild.id, questions
        )
        await interaction.response.send_message(
            content=(
                "You have taken the exam before; this is your second and final attempt."
                if previous_attempt
                else None
            ),
            embed=question_embed(0, first_prompt, first_options, 0),
            view=view,
            ephemeral=True,
        )
