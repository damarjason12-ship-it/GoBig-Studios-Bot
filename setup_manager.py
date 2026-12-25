"""Idempotent Discord role and channel setup."""
import discord

ROLE_NAMES = ("Trial", "Game Bot Access", "Trainer")
CATEGORY_NAME = "---Gamebot---"

TEXT_CHANNELS = (
    "games",
    "new-games",
    "rising-games",
    "staff-reports",
    "tickets",
    "message-prompt",
)


async def ensure_role(guild: discord.Guild, name: str) -> discord.Role:
    role = discord.utils.get(guild.roles, name=name)
    if role is not None:
        return role
    return await guild.create_role(
        name=name,
        reason="GoBig Studios Bot initial server setup",
    )


async def ensure_category(guild: discord.Guild) -> discord.CategoryChannel:
    category = discord.utils.get(guild.categories, name=CATEGORY_NAME)
    if category is not None:
        return category
    return await guild.create_category(
        CATEGORY_NAME,
        reason="GoBig Studios Bot initial server setup",
    )


async def ensure_text_channel(
    guild: discord.Guild,
    category: discord.CategoryChannel,
    name: str,
) -> discord.TextChannel:
    existing = discord.utils.get(guild.text_channels, name=name)
    if existing is not None:
        return existing
    return await guild.create_text_channel(
        name,
        category=category,
        reason="GoBig Studios Bot initial server setup",
    )


async def ensure_guide_forum(
    guild: discord.Guild,
    category: discord.CategoryChannel,
) -> discord.ForumChannel | discord.TextChannel:
    # Reuse a same-named channel if one already exists, regardless of type.
    existing = discord.utils.get(guild.channels, name="guide")
    if existing is not None:
        return existing

    create_forum = getattr(guild, "create_forum", None)
    if create_forum is not None:
        return await create_forum(
            "guide",
            category=category,
            topic="GoBig Studios Scout Guide",
            reason="GoBig Studios Bot initial server setup",
        )

    # Fallback for discord.py variants without create_forum.
    return await guild.create_text_channel(
        "guide",
        category=category,
        topic="GoBig Studios Scout Guide",
        reason="GoBig Studios Bot initial server setup",
    )


async def setup_guild(guild: discord.Guild) -> dict:
    roles = {}
    for role_name in ROLE_NAMES:
        roles[role_name] = await ensure_role(guild, role_name)

    category = await ensure_category(guild)

    channels = {}
    for channel_name in TEXT_CHANNELS:
        channels[channel_name] = await ensure_text_channel(
            guild, category, channel_name
        )

    channels["guide"] = await ensure_guide_forum(guild, category)

    return {
        "category": category,
        "roles": roles,
        "channels": channels,
    }
