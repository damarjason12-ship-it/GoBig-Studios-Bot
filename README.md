# GoBig Studios Game Bot

Python Discord bot for Roblox game discovery, scouting, trial exams, tickets,
Scout Points, and scheduled staff reporting.

## Features

- Scans Roblox experiences and posts detailed discovery embeds to `#games`,
  `#new-games`, and `#rising-games`, including a CCU graph and persistent claim
  and admin-priority controls.
- Opens two-hour private scouting threads from discovery posts, `/manualfind`,
  or Roblox links posted in `#thread-maker`.
- Queues outreach proof and interested group chats for admin review; Scout
  Points are awarded only after approval. Includes `/leaderboard`, `/profile`,
  and `/stats`.
- Ensures the `Trial`, `Game Bot Access`, and `Trainer` roles and required
  channels exist without duplicating them on restart. New members automatically
  receive `Trial` and `Community Member`.
- Provides a randomized 10-question `/exam` (80% passing score, two attempts)
  with persistent admin approval controls.
- Posts a persistent ticket panel in `#tickets`; private tickets include
  claim, close, reopen, delete, and transcript controls.
- Sends scout performance and discovery summaries to `#staff-reports` daily
  at 00:05 UTC.
- In TalentHub server `1556737624956211280`, posts join welcomes in the existing
  `#welcome` channel and a persistent Developer/Scout/Lead Scout/Producer
  application menu in `#apply`. Each two-page application opens a private
  applicant/admin review ticket; approval assigns the matching existing role.

## Setup

1. Create a Discord application and bot in the Discord Developer Portal.
2. Enable the **Server Members Intent** and **Message Content Intent**.
3. Invite the bot with `Manage Roles`, `Manage Channels`, `Manage Threads`,
   `Create Private Threads`, `View Channels`, `Send Messages`,
   `Read Message History`, and `Attach Files`.
4. Put the bot's role above `Trial`, `Community Member`, and any roles it needs
   to manage.
5. Set `DISCORD_TOKEN` in the host's environment variables. Do not upload `.env`
   or share your bot token.
6. Install dependencies with `pip install -r requirements.txt`.
7. Start the bot with `python app.py`.

The bot creates or reuses its required channels and roles on startup. Add the
`Game Bot Access` role only after approving a scout's exam. Staff report and
admin review queues use `#staff-reports`.

In the TalentHub server, the bot reuses channels whose names contain `welcome`
and `apply`. Create roles named `Developer`, `Scout`, `Lead Scout`, and
`Producer` for application approvals. The bot needs `Manage Roles` and
`Manage Channels`; put its role above those application roles. Only server
administrators can approve or deny applications, and each application channel
is private to its applicant, the bot, and administrator roles.

## Database and hosting

The bot preserves existing SQLite data and applies missing-column migrations
on startup. It uses `rosearch.db` when present; otherwise it reuses an existing
`gobig.db`, or creates `rosearch.db`. `GOBIG_DB_PATH` can explicitly select a
database file. Keep the database file on persistent host storage when updating
the bot.

For Bot-Hosting, pull the latest repository branch, install requirements, set
the startup file to `app.py`, and restart the server. Ticket transcripts are
saved under `ticket_transcripts/` and uploaded to `#staff-reports` when within
the host's Discord upload limit.
