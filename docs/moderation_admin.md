---
layout: default
title: Admin Management Commands
parent: Group Moderation & Bot Commands
nav_order: 2
---

# Admin Management & Configuration Commands

Back to [Group Moderation & Bot Commands Handbook](moderation.md).

### 👮 Admin Management & Configuration Commands

---

#### 24. `!setrules`

- **Description**: Updates the group's rules text directly from WhatsApp.
- **Syntax**: `!setrules <text>`
- **Example**: `!setrules 1. Be polite. 2. No advertising. 3. No NSFW content.`

---

#### 25. `!promote`

- **Description**: Promotes a member to WhatsApp Group Admin.
- **Syntax**: `!promote [@user]`

---

#### 26. `!demote`

- **Description**: Demotes a Group Admin back to regular member status.
- **Syntax**: `!demote [@user]`

---

#### 27. `!setwelcome`

- **Description**: Sets the greeting message sent when a new member joins. Enables welcome greetings automatically.
- **Placeholders**:
  - `{mention}` / `{user}` ➔ `@491701234567` (clickable mention)
  - `{name}` ➔ `491701234567` (phone number/name)
  - `{pushname}` ➔ WhatsApp profile name (if available)
  - `{group}` / `{subject}` / `{title}` ➔ Group Title
  - `{count}` / `{members}` ➔ Total group member count
  - `{rules}` ➔ Group rules text
  - `{date}` ➔ Current date (e.g. `06.08.2026`)
  - `{time}` ➔ Current time (e.g. `10:15`)
- **Syntax**: `!setwelcome <text>`
- **Example**: `!setwelcome Welcome {pushname} ({mention}) to {group}! You are member #{count}. Please read our rules: {rules}`

---

#### 28. `!welcome`

- **Description**: Displays the current welcome message template.
- **Syntax**: `!welcome`

---

#### 29. `!setgoodbye`

- **Description**: Sets the message sent when a member leaves or is removed from the group.
- **Placeholders**: `{mention}`, `{name}`, `{pushname}`, `{group}`, `{subject}`, `{title}`, `{count}`, `{members}`, `{rules}`, `{date}`, `{time}`.
- **Syntax**: `!setgoodbye <text>`

---

#### 30. `!goodbye`

- **Description**: Displays the current goodbye message template.
- **Syntax**: `!goodbye`

---

#### 31. `!lock`

- **Description**: Locks a specific content type in the group. Any non-approved member attempting to post this content type will have their message deleted automatically.
- **Syntax**: `!lock <type>`
- **Example**: `!lock image`, `!lock url`, `!lock invite`, `!lock forwarded`

---

#### 32. `!unlock`

- **Description**: Unlocks a previously locked content type.
- **Syntax**: `!unlock <type>`

---

#### 33. `!locks`

- **Description**: Lists all currently active content locks in the group.
- **Syntax**: `!locks`

---

#### 34. `!save`

- **Description**: Saves a reusable text note. Once saved, any user can retrieve it with `!get <name>` or simply by typing `#<name>` in the chat.
- **Syntax**: `!save <name> <content>`
- **Example**: `!save faq For support visit https://example.com`

---

#### 35. `!filter`

- **Description**: Sets up an automated keyword responder. When a user message matches the trigger, the bot sends the reply.
- **Syntax**: `!filter <trigger> <reply>`
- **Example**: `!filter website Check out https://mywebsite.com`

---

#### 36. `!stop`

- **Description**: Deletes an auto-responder filter.
- **Syntax**: `!stop <trigger>`

---

#### 38. `!resetwarn` (Alias: `!rmwarn`)

- **Description**: Resets/clears all warnings for a specific user.
- **Syntax**: `!resetwarn [@user]` or `!rmwarn [@user]`

---

#### 39. `!setwarnlimit`

- **Description**: Sets the maximum warning threshold (1 to 20) before a penalty is executed.
- **Syntax**: `!setwarnlimit <count>`

---

#### 40. `!setwarnaction`

- **Description**: Sets the penalty action when warning limit is reached (`mute`, `kick`, `ban`).
- **Syntax**: `!setwarnaction <mute|kick|ban>`

---

#### 41. `!whitelist` / `!approve`

- **Description**: Adds a user to the group approved whitelist, bypassing moderation checks.
- **Syntax**: `!whitelist [@user]`

---

#### 42. `!unwhitelist` / `!unapprove`

- **Description**: Removes a user from the group approved whitelist.
- **Syntax**: `!unwhitelist [@user]`

---

#### 43. `!whitelisted`

- **Description**: Lists all whitelisted users in the group.
- **Syntax**: `!whitelisted`

---

#### 44. `!scan`

- **Description**: Triggers an AI security scan on the group or replied message.
- **Syntax**: `!scan`

---

#### 45. `!autotranslate`

- **Description**: Configures auto-translation settings for group messages.
- **Syntax**: `!autotranslate <on|off>`

---

#### 46. `!flood`

- **Description**: Configures rate-limit flood protection settings.
- **Syntax**: `!flood <max_messages> <window_seconds>`

---

#### 47. `!newfed`

- **Description**: Creates a new cross-group Ban Federation.
- **Syntax**: `!newfed <name>`

---

#### 48. `!joinfed`

- **Description**: Connects the current group to a Ban Federation.
- **Syntax**: `!joinfed <fed_id>`

---

#### 49. `!leavefed`

- **Description**: Disconnects the current group from its Ban Federation.
- **Syntax**: `!leavefed`

---

#### 50. `!fban`

- **Description**: Bans a user across all groups linked to the active Ban Federation.
- **Syntax**: `!fban [@user] [reason]`

---

#### 51. `!unfban`

- **Description**: Lifts a federation ban for a user.
- **Syntax**: `!unfban <user_id>`

---

#### 52. `!fedinfo`

- **Description**: Displays details, statistics, and owner of a Ban Federation.
- **Syntax**: `!fedinfo [fed_id]`

---

#### 53. `!fbanlist`

- **Description**: Lists all users currently banned in the federation.
- **Syntax**: `!fbanlist`

---

#### 54. `!fedadmins`

- **Description**: Lists administrators of the Ban Federation.
- **Syntax**: `!fedadmins`

---

#### 55. `!removespamlinks`

- **Description**: Toggles automatic deletion of invite links (`t.me`, `wa.me`, `signal`, etc.).
- **Syntax**: `!removespamlinks <on|off>`

---

#### 56. `!pin`

- **Description**: Pins a message in the WhatsApp group.
- **Syntax**: `!pin [loud]` (replying to a message)

---

#### 57. `!unpin`

- **Description**: Unpins the currently pinned message in the group.
- **Syntax**: `!unpin`

---

#### 58. `!unpinall`

- **Description**: Unpins all pinned messages in the group.
- **Syntax**: `!unpinall`

---

#### 59. `!pinned`

- **Description**: Shows the current pinned message in the group.
- **Syntax**: `!pinned`

---

#### 60. `!blacklist`

- **Description**: Views or adds a word/pattern to the group word blacklist.
- **Syntax**: `!blacklist [word]`

---

#### 61. `!rmblacklist` / `!unblacklist`

- **Description**: Removes a word from the group blacklist.
- **Syntax**: `!rmblacklist <word>`

---

#### 62. `!setblacklistaction`

- **Description**: Sets penalty action when a blacklisted word is posted (`delete`, `warn`, `mute`, `kick`, `ban`).
- **Syntax**: `!setblacklistaction <action>`

---

#### 63. `!setlog`

- **Description**: Sets a log channel for moderation events.
- **Syntax**: `!setlog <jid>`

---

#### 64. `!unsetlog`

- **Description**: Removes the configured log channel.
- **Syntax**: `!unsetlog`

---

#### 65. `!slowmode`

- **Description**: Sets chat rate limit delay between member messages.
- **Syntax**: `!slowmode <10s|1m|off>`

---

#### 66. `!settitle`

- **Description**: Updates the WhatsApp group title/subject.
- **Syntax**: `!settitle <new_title>`

---

#### 67. `!setdescription`

- **Description**: Updates the WhatsApp group description text.
- **Syntax**: `!setdescription <text>`

---

#### 68. `!setphoto`

- **Description**: Updates the group icon/avatar.
- **Syntax**: `!setphoto` (replying to an image)

---

#### 69. `!mode`

- **Description**: Configures bot notification mode (`quiet` vs `normal`).
- **Syntax**: `!mode <quiet|normal>`

---

#### 70. `!unapproveall`

- **Description**: Clears all whitelisted user approvals in the group.
- **Syntax**: `!unapproveall`

---

#### 71. `!reports`

- **Description**: Enables or disables member message reporting (`!report`).
- **Syntax**: `!reports <on|off>`

---

