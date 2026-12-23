---
layout: default
title: Moderation Commands
parent: Group Moderation & Bot Commands
nav_order: 1
---

# Moderation Commands Reference

Back to [Group Moderation & Bot Commands Handbook](moderation.md).

## 🤖 Complete Command Reference

---

### 👥 Public User Commands

These commands can be run by **any member** in the group.

---

#### 1. `!help`

- **Description**: Displays the interactive command menu. Automatically hides admin commands when used by non-admins.
- **Syntax**: `!help`
- **Example**:

  ```text
  User: !help
  Bot: 📖 Group Commands Help (Prefix: !)
       User Commands:
       • !help: Shows this help message
       • !ping: Check if the bot is responsive
       ...
  ```

---

#### 2. `!ping`

- **Description**: Verifies that the bot is online and active.
- **Syntax**: `!ping`
- **Response**: `🏓 Pong!`

---

#### 3. `!id`

- **Description**: Returns the unique JID (Jabber Identifier) of the current group chat and your own WhatsApp user JID. Useful for setting up Home Assistant automations.
- **Syntax**: `!id`
- **Response**:

  ```text
  Group ID: 120363000000000000@g.us
  Your ID: 491701234567@s.whatsapp.net
  ```

---

#### 4. `!rules`

- **Description**: Displays the group rules. If an optional question is appended and Gemini AI is enabled, the bot uses AI natural language interpretation to answer questions based on the group's rules.
- **Syntax**: `!rules [question]`
- **Examples**:
  - `!rules` ➔ Displays stored group rules text.
  - `!rules Are external links allowed?` ➔ *Bot (via Gemini AI):* "Based on rule #2, links are only allowed if approved by an admin."

---

#### 5. `!info`

- **Description**: Displays a comprehensive status card for a target user (or yourself if no user is specified). Shows warning count, max limit, Captcha verification status, Whitelist approval status, mute status, and recent warning log timestamps.
- **Syntax**: `!info [@user]`
- **Example**:

  ```text
  User: !info @491701234567
  Bot: 📋 User Info: John Doe
       🆔 ID: 491701234567
       ⚠️ Warnings: 2/3
       🤖 Captcha Verified: Yes
       ✅ Approved (Whitelist): No
       🔇 Muted: Yes
       
       Warning History:
       1. Excessive caps lock (05/08/2026, 10:15)
       2. Shared link without permission (05/08/2026, 11:30)
  ```

---

#### 6. `!adminlist` (Alias: `!admins`)

- **Description**: Fetches and lists all current administrators of the WhatsApp group, visually distinguishing the Group Owner/Creator (👑) from Group Admins (👮).
- **Syntax**: `!adminlist` or `!admins`

---

#### 7. `!roll` (Alias: `!dice`)

- **Description**: Rolls dice or picks random options. Supports standard 6-sided dice (`!roll`), polyhedral dice (`!roll d20`, `!roll 2d6`), coin flips (`!roll coin`), random choice (`!roll pick Pizza, Burger, Sushi`), group rolls (`!roll all`), and unique turn order without duplicates (`!roll all unique`).
- **Syntax**: `!roll [formula] [all] [unique]`
- **Examples**:
  - `!roll` ➔ `🎲 *Dice Roll (1d6):* ⚄ *5*`
  - `!roll 2d6` ➔ `🎲 *Dice Roll (2d6):* *9* _(4 + 5)_`
  - `!roll all 20` ➔ Ranked rolls for all group members with medals (🥇, 🥈, 🥉).
  - `!roll all unique` ➔ Unique turn order without duplicate numbers.

---

#### 8. `!coin` (Alias: `!coinflip`, `!münze`, `!flip`)

- **Description**: Flips a coin to return Heads or Tails.
- **Syntax**: `!coin` or `!coinflip`
- **Response**: `🪙 *Coin Flip:* *Kopf (Heads) 🪙*`

---

#### 9. `!approved`

- **Description**: Lists all whitelisted/approved users in the group *(MissRose Parity)*.
- **Syntax**: `!approved`

---

#### 10. `#notename`

- **Description**: Hashtag shortcut trigger to retrieve and display a saved note *(MissRose Parity)*.
- **Example**: `#wifi`, `#rules`

---

### 👮 Admin Commands Overview

The following admin commands are available to group administrators:

| Command | Arguments | Description |
|---|---|---|
| `!newfed` | `<name>` | Create a new ban federation *(MissRose parity)* |
| `!joinfed` | `<fed_id>` | Join group to a ban federation *(MissRose parity)* |
| `!leavefed` | - | Leave current ban federation *(MissRose parity)* |
| `!fban` | `[@user]` | Federation-ban user across all linked groups *(MissRose parity)* |
| `!unfban` | `<user_id>` | Remove federation ban from user *(MissRose parity)* |
| `!fedinfo` | `[fed_id]` | Show federation details *(MissRose parity)* |
| `!fbanlist` | - | List active federation bans *(MissRose parity)* |
| `!fedadmins` | - | List federation owner and admins *(MissRose parity)* |
| `!removespamlinks` | `<on\|off>` | Toggle automatic removal of `t.me` and `wa.me` invite links *(RemoveSpamLinkBot parity)* |
| `!pin` | `[loud]` | Pin message in group |
| `!unpin` | - | Unpin message in group |
| `!unpinall` | - | Unpin all messages in group |
| `!pinned` | - | Display current pinned message |
| `!blacklist` | `[word]` | List blacklisted words or add `<word>` to blacklist *(MissRose parity)* |
| `!rmblacklist` / `!unblacklist` | `<word>` | Remove word from group blacklist *(MissRose parity)* |
| `!setblacklistaction` | `<action>` | Set action on blacklist hit (`delete`, `warn`, `mute`, `kick`, `ban`) |
| `!setlog` | `<jid>` | Set moderation log channel *(MissRose parity)* |
| `!unsetlog` | - | Remove log channel |
| `!slowmode` | `<time\|off>` | Configure chat rate limit delay (e.g. `10s`, `1m`, `off`) |
| `!settitle` | `<title>` | Update group subject/title |
| `!setdescription` | `<text>` | Update group description |
| `!setphoto` | - | Update group photo/avatar |
| `!mode` | `<quiet\|normal>` | Set scanner notification mode: `quiet` vs `normal` *(DrWebBot parity)* |
| `!unapproveall` | - | Bulk clear all user approvals *(MissRose parity)* |
| `!reports` | `<on\|off>` | Toggle `/report` system for group members *(MissRose parity)* |

---

#### 7. `!locktypes`

- **Description**: Displays all 12 available content lock types that admins can lock or unlock.
- **Syntax**: `!locktypes`
- **Response**: Lists `image`, `video`, `audio`, `document`, `sticker`, `url`, `invite`, `poll`, `contact`, `location`, `forwarded`, `rtl`.

---

#### 8. `!report`

- **Description**: Allows group members to flag problematic messages. When called (or sent as a reply to an offending message), it tags all group admins instantly with an optional reason.
- **Syntax**: `!report [reason]` (or reply to a message with `!report`)
- **Example**:

  ```text
  User (replying to spam): !report Scam link
  Bot: 🚨 Report from @491703333333
       Admins requested.
       Reason: Scam link
       @491701111111 @491702222222
  ```

---

#### 9. `!get`

- **Description**: Fetches and posts a pre-saved text note by name.
- **Syntax**: `!get <notename>`
- **Example**: `!get wifi` ➔ *Bot:* "Guest Wi-Fi SSID: Home-Guest, Pass: 12345678"

---

#### 10. `!notes`

- **Description**: Lists all saved text notes available in the group.
- **Syntax**: `!notes`
- **Response**: Shows `#wifi`, `#faq`, `#rules`, etc.

---

#### 11. `!filters`

- **Description**: Lists all active auto-responder keyword triggers configured in the group.
- **Syntax**: `!filters`

---

#### 12. `!translate`

- **Description**: Translates a replied-to message or provided text into the group's target language using Gemini AI.
- **Syntax**: `!translate [text]` (or reply to a message with `!translate`)
- **Example**:

  ```text
  User (replying to Spanish message): !translate
  Bot: 🌐 Translation (en):
       Hello everyone, welcome to the group!
  ```

---

### 👮 Admin Moderation Commands

These commands require **Group Admin** privileges.

---

#### 13. `!warn`

- **Description**: Issues a formal warning to a user. Can mention the user or be sent in reply to their message. When the user reaches `max_warnings` (default 3), the bot automatically executes the configured punishment (Mute, Kick, or Ban) and resets their warning count.
- **Syntax**: `!warn [@user] [reason]`
- **Example**: `!warn @491709999999 Stop spamming` ➔ *Bot:* "⚠️ Warning Issued to @491709999999 (1/3). Reason: Stop spamming"

---

#### 14. `!unwarn`

- **Description**: Clears all active warnings for the specified user.
- **Syntax**: `!unwarn [@user]`
- **Example**: `!unwarn @491709999999` ➔ *Bot:* "✅ Cleared warnings for @491709999999"

---

#### 15. `!warns`

- **Description**: Displays detailed warning logs for a user, including timestamps and reasons.
- **Syntax**: `!warns [@user]`

---

#### 16. `!kick` (Alias: `!ban`)

- **Description**: Immediately removes the targeted user from the WhatsApp group via Baileys `groupParticipantsUpdate`.
- **Syntax**: `!kick [@user] [reason]`
- **Example**: `!kick @491709999999 Unacceptable behavior` ➔ User is removed from group.

---

#### 17. `!tban`

- **Description**: Temporarily bans a user by kicking them and scheduling an automated notification timer when the ban duration expires.
- **Syntax**: `!tban <duration> [@user] [reason]`
- **Supported Durations**: `10s` (seconds), `30m` (minutes), `12h` (hours), `1d` (days).
- **Example**: `!tban 1d @491709999999 Off-topic spam` ➔ Kicks user for 1 day.

---

#### 18. `!mute`

- **Description**: Stummschaltung (Mute). Because WhatsApp does not natively allow muting individual users in a group, **the bot enforces mutes by automatically deleting any new messages sent by the muted user** as soon as they arrive!
- **Syntax**: `!mute [@user] [reason]`
- **Example**: `!mute @491709999999 Flooding` ➔ Any future message from `@491709999999` is deleted instantly.

---

#### 19. `!tmute`

- **Description**: Temporarily mutes a user for a specific duration. The bot auto-deletes their messages until the duration expires, after which the mute is lifted automatically.
- **Syntax**: `!tmute <duration> [@user] [reason]`
- **Example**: `!tmute 2h @491709999999 Cool down period`

---

#### 20. `!unmute`

- **Description**: Removes the mute restriction from a user, allowing them to send messages again.
- **Syntax**: `!unmute [@user]`

---

#### 21. `!del` (Alias: `!delete`)

- **Description**: Deletes the replied-to message immediately using WhatsApp's message deletion API.
- **Syntax**: `!del` (must reply to a message)

---

#### 22. `!approve`

- **Description**: Whitelists a user. Approved users **completely bypass** all content locks, word blacklists, anti-spam rate limits, and captchas.
- **Syntax**: `!approve [@user]`
- **Example**: `!approve @491708888888` ➔ User can now post links, images, etc., even if locked.

---

#### 23. `!unapprove`

- **Description**: Removes a user from the approved whitelist.
- **Syntax**: `!unapprove [@user]`

---

