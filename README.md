# GoBig Studios Bot

A clean Python/discord.py foundation for the GoBig Studios scouting bot.

## Included in this first milestone

- Connects to Discord.
- Creates the `Trial`, `Game Bot Access`, and `Trainer` roles if missing.
- Creates/reuses the `Gamebot` category.
- Creates/reuses the `games`, `new-games`, `rising-games`, `staff-reports`,
  `tickets`, `guide` (forum), and `message-prompt` channels.
- Stores basic setup metadata in SQLite.
- Does not delete existing channels, roles, or database records.
- Reuses existing roles/channels by name on restarts instead of duplicating them.

## Setup

1. Create a Discord application and bot in the Discord Developer Portal.
2. Enable the **Server Members Intent** if you later want member/role automation.
3. Invite the bot with `Manage Roles`, `Manage Channels`, `View Channels`,
   `Send Messages`, `Read Message History`, and `Create Public Threads` /
   `Manage Threads` as needed for later features.
4. Put the bot's role above the roles it needs to manage.
5. Copy `.env.example` to `.env` and add your bot token.
6. Install dependencies: `pip install -r requirements.txt`
7. Start the bot: `python bot.py`

For hosting, add `DISCORD_TOKEN` as an environment variable in the host panel.
Do not upload `.env` or share your bot token.

## Notes

- This is the foundation only. Discovery, claims, exams, tickets, and reports
  will be added in separate tested stages.
- The `guide` channel is created as a Forum channel.
- The `tickets` channel is a public panel location; individual private ticket
  channels will be implemented in the ticket-system stage.
- If a same-named channel already exists in the server, it is reused. The bot
  does not change its type or move it automatically.
