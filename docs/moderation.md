---
layout: default
title: Group Moderation & Bot Commands
nav_order: 8
---

# 🛡️ Group Moderation & Bot Commands Handbook

Welcome to the comprehensive guide for the **WhatsApp Group Moderation, Defender, and Interactive Bot Command Engine**. Modeled after popular community management bots (like Rose Bot and AegisBot), this system provides total control over WhatsApp group security, automated moderation, member verification, and interactive commands.

---

## 📖 Table of Contents

1. [Architecture & How It Works](#-architecture--how-it-works)
2. [Role-Based Access Control (RBAC)](#-role-based-access-control-rbac)
3. [Complete Command Reference](#-complete-command-reference)
   - [Public User Commands](#-public-user-commands)
   - [Admin Moderation Commands](#-admin-moderation-commands)
   - [Admin Management & Configuration Commands](#-admin-management--configuration-commands)
4. [Content Locks & Security Controls](#-content-locks--security-controls)
5. [Warnings & Automated Penalty Decay](#-warnings--automated-penalty-decay)
6. [Welcome Greetings & Captcha Verification](#-welcome-greetings--captcha-verification)
7. [Notes & Auto-Responder Filters](#-notes--auto-responder-filters)
8. [Gemini AI Capabilities](#-gemini-ai-capabilities)
9. [Anti-Raid & Flood Protection](#-anti-raid--flood-protection)
10. [Global Ban Federations](#-global-ban-federations)
11. [Automated Moderation Testing](#-automated-moderation-testing)

---

## 🏗️ Architecture & How It Works

The Moderation Engine operates as a high-performance interceptor inside the WhatsApp gateway. Every incoming message and group event follows a strict execution pipeline:

```text
Incoming Message ➔ Approved Whitelist Check ➔ Command Parser ➔ Global Ban Check ➔ Captcha Check ➔ Content Locks ➔ Word Blacklist ➔ Flood Rate Check ➔ Filters & Notes ➔ AI Assistant
```

### Key Highlights

- **Disabled by Default**: Privacy-first design. Moderation features remain completely dormant until enabled globally or for a specific group.
- **Prefix Engine**: Configure custom command prefixes per group (e.g. `!`, `/`, `#`). Defaults to `!`.
- **Stateless & Resilient**: Group settings are stored locally in `/data/moderation_config.json` and persist across container restarts.

---

## 🔐 Role-Based Access Control (RBAC)

Commands are categorized into **Public Commands** and **Admin Commands**.

- **Admin Detection**: A user is recognized as an Admin if:
  1. They are a WhatsApp Group Admin or Superadmin.
  2. Their phone number is listed in `admin_numbers` in the Addon Configuration.
  3. The message is sent by the bot account itself (`fromMe`).
- **Help Menu Filtering**: Non-admin users who type `!help` will only see public commands. Admin commands are hidden to prevent clutter and security discovery.
- **Unauthorized Interception**: If a regular member attempts to run an admin command (e.g. `!kick @user`), the bot responds with an explicit permission error message: `⚠️ Permission Denied: You must be a group admin to use !kick.`

---


## Command Reference Sub-Pages

- [Public & Moderation Commands](moderation_commands.md)
- [Admin Management & Configuration Commands](moderation_admin.md)

## 🔒 Content Locks & Security Controls

Content locks allow administrators to restrict specific media or text types. When a restricted message type is posted:

1. The message is **deleted instantly**.
2. A notice is posted: `🔒 Message deleted: Images are locked in this group.`
3. If configured, a secondary penalty (Warn, Kick, Ban) is applied to the sender.

### Supported Locks Table

| Lock Key | What it Blocks | Detection Mechanism |
| :--- | :--- | :--- |
| `image` | Photo attachments | Baileys `imageMessage` |
| `video` | Video attachments | Baileys `videoMessage` |
| `audio` | Voice notes and audio files | Baileys `audioMessage` |
| `document` | Files (PDFs, ZIPs, docs) | Baileys `documentMessage` |
| `sticker` | WebP stickers | Baileys `stickerMessage` |
| `url` | Web links | Text containing `http://`, `https://`, `www.` |
| `invite` | WhatsApp group links | Text containing `chat.whatsapp.com/` |
| `poll` | Poll creations & updates | Event type `poll_update` or poll creation |
| `contact` | Shared contact cards (vCards) | Baileys `contactMessage` / `contactsArrayMessage` |
| `location` | Location pins | Baileys `locationMessage` / `liveLocationMessage` |
| `forwarded` | Forwarded messages | Context info `isForwarded: true` |
| `rtl` | Right-to-Left character text | Regex `/[\u0591-\u07FF\uFB1D-\uFDFD\uFE70-\uFEFC]/` |

---

## ⚠️ Warnings & Automated Penalty Decay

The Warning Engine tracks user infractions (manual warnings via `!warn`, or automatic warnings from blacklisted words, toxicity detection, or flood protection).

### Features

- **Max Warnings**: Threshold (1 to 20, default 3).
- **Max Action**: Penalty executed upon reaching threshold (`mute`, `kick`, `ban`). Warnings reset to 0 after penalty.
- **Warning Decay (`decay_hours`)**: Configurable expiration window (e.g. 24 hours). Warnings older than `decay_hours` automatically expire and vanish from the user's warning count, giving reformed users a fresh start!

---

## 👋 Welcome Greetings & Captcha Verification

### Welcome & Goodbye Greetings

When a new participant joins (`action === 'add'`) or leaves (`action === 'remove'`), the bot generates a dynamic message substituting template tags:

- `{mention}` / `{user}` ➔ Clickable mention using configured Name Priority
- `{name}` ➔ `491701234567` (User ID / Phone digits)
- `{pushname}` ➔ WhatsApp Profile Pushname
- `{group}` / `{subject}` / `{title}` ➔ Group Title
- `{count}` / `{members}` ➔ Member Count
- `{rules}` ➔ Group Rules text
- `{date}` ➔ Current Date (e.g. `06.08.2026`)
- `{time}` ➔ Current Time (e.g. `10:15`)

Farewell (Goodbye) messages automatically include the exact departure reason:

- 🚶 **Left voluntarily**
- ⏱️ **Captcha verification timed out**
- 🚫 **Banned** (with ban reason)
- 🌐 **Banned via Global Security Federation**
- ⚠️ **Removed after N warnings**
- 🔇 **Removed by an admin**

### User Addressing & Name Format Priority

Configure how members are mentioned in bot responses and greeting messages:

- **Name Priority Order**:
  1. `Contact Name > Pushname > Phone Number` (Default)
  2. `Pushname > Contact Name > Phone Number`
  3. `Phone Number Only` (+49...)
- **Fallback**: Select between `Phone Number` (+49...) or Generic (`@User`) when name information is missing.

### Captcha Verification & DM Resolution

Protect your group against automated spam accounts joining via invite links:

- **Challenge Modes**: Security Code (e.g. `M5UAY`), Math Problem (`7 + 4 = ?`), or Button Challenge (`pass`).
- **Delivery Target**: Group Chat or **Private Chat (DM)**.
- **Private DM Resolution**: When configured for Private Chat, challenges are sent via DM. Users can reply with the security code directly in their private chat with the bot. The bot verifies them instantly, cancels the kick timer, sends a confirmation DM, and posts a welcome notice in the group.
- **Captcha Dashboard**: Manage pending and verified users directly in the Web UI Dashboard with 1-click manual verification toggling.
- **Timeout**: Configurable timeout (30s–600s, default 120s). Users who fail to verify in time are automatically removed with a timeout notification.

### Custom Command Handler Modes

Create custom group commands (`!wifi`, `!faq`, `!socials`) with three execution types:

1. 🤖 **Auto Reply**: Bot sends an automated text response.
2. 🏠 **HA / Webhook**: No automated bot reply is sent; the event is forwarded to Home Assistant / Webhooks for custom automation handling. Still appears in `!help`.
3. 🔗 **Alias**: Redirects execution to execute another built-in or custom command target.

---

## 📝 Notes & Auto-Responder Filters

### Notes System

Save frequently requested information (Wi-Fi passwords, server IPs, links) using `!save <name> <content>`.

- Members can query notes via `!get <name>`.
- **Auto-Trigger**: Simply typing `#<name>` (e.g. `#wifi` or `#rules`) in any message automatically triggers the bot to post the note content!

### Auto-Responder Filters

Set up keyword triggers using `!filter <trigger> <reply>`. Supports exact matches and regular expressions.

---

## 🧠 Multi-AI Provider Capabilities (OpenAI & Gemini)

Configure an **OpenAI API Key** or **Gemini API Key** in the Addon UI to unlock advanced multi-model AI capabilities:

1. **Multi-Model Provider Support**: Select between OpenAI (e.g. `gpt-4o-mini`) and Gemini (e.g. `gemini-1.5-flash`) for auto-responses, intent scanning, and rules interpretation.
2. **AI Intent & Scam Detection**: Automatically scans long or suspicious messages for phishing, crypto-scams, or fraud intent. Malicious messages are deleted instantly.
3. **AI Group Assistant & FAQ**: Auto-replies to user questions in the group using a custom system persona prompt.
4. **AI Natural Language Rules Interpreter**: Typing `!rules <question>` lets AI analyze your group rules and answer the member's question intelligently.
5. **AI Sentiment & Toxicity Moderation**: Automatically scans incoming messages for hate speech, extreme insults, or harassment. Toxic messages are deleted instantly and a warning is logged.
6. **AI Translation Engine**: On-demand translation via `!translate` and automated multi-engine translation (`Google Translate`, `Lingva`, `MyMemory`, or `Gemini AI`).
7. **Speech-to-Text (STT) Transcription**: Converts incoming voice notes and audio messages (`.ogg/opus`) into readable text. Quotes the original audio message with multi-language transcription and automated diagnostic error feedback. Supports 3 backend engines:
   - **Google Gemini**: Cloud-based transcription using Gemini 1.5 Multimodal Audio.
   - **OpenAI Whisper**: Cloud-based transcription via OpenAI Audio Transcriptions API.
   - **AegisBot Native Server**: Local, cloudless transcription powered by AegisBot's dynamic Faster-Whisper engine. Supports custom base URLs (`http://<host>:8000`), bearer API token authentication, automatic host hardware auto-tuning, timeout protection against server hangs, and zero-idle RAM sleep.

---

## 📦 External Blocklists & Filter Subscriptions (GitHub Sync)

Import external YAML filter blocklists (compatible with **AegisBot** standard filter definitions):

- **GitHub Auto-Sync**: Automatically syncs raw YAML rule sets (e.g. `filters/default.yaml`) from GitHub repositories.
- **1-Click Import & Export**: Import and export complete group configurations as JSON.

---

## ⚡ Anti-Raid & Flood Protection

### Flood Protection (Anti-Spam Rate Limit)

Uses a sliding-window tracker per user (`groupId:userId`). If a user sends more than `max_messages` within `window_seconds` (e.g. 5 messages in 5 seconds), their extra messages are stopped and a penalty (Mute/Kick) is issued.

### Anti-Raid Shield

Tracks join velocity across the whole group (`max_joins` within `window_seconds`). If a botnet or raid attempt is detected (e.g. 10 joins in 10 seconds), the bot automatically puts the group in **Lockdown Mode**:

1. Sets group send permissions to **Announcement Mode** (only admins can send messages) via `session.sock.groupSettingUpdate(groupId, 'announcement')`.
2. Posts an urgent alert in the group.

---

## 🌐 Global Ban Federations

Cluster multiple WhatsApp groups into a shared **Ban Federation**:

- When a user is banned in one group of the federation, their ID is registered in the central federation ban list.
- If that user joins or posts in any other group linked to the same federation, they are **automatically banned immediately**!
- **⚡ Spam Link Guard Synergy**: When `!removespamlinks on` is active in a federated group, any member posting `t.me` or `wa.me` spam invite links is deleted AND automatically **Federation-Banned (`!fban`)** across all linked groups in the network!

---

## 🎛️ Home Assistant Control Entities

The integration provides native Home Assistant entities to monitor and control the Moderation Engine:

- **Moderation Master Switch (`switch.*_moderation_master`)**: A global switch to instantly turn the Moderation Engine on or off across all groups.
- **Moderation Status (`binary_sensor.*_moderation_status`)**: Shows whether the engine is globally enabled or disabled, with detailed attributes about managed groups.
- **Moderation Warnings (`sensor.*_moderation_warnings`)**: Real-time counter of active user warnings across all managed groups.
- **Moderation Raid Status (`sensor.*_moderation_raid_status`)**: Counter of groups currently with the Anti-Raid shield active.
- **Pending Captchas (`sensor.*_pending_captchas`)**: Total number of pending group member Captcha verifications.

*(Note: Most moderation sensors are disabled by default in the Home Assistant entity registry and will automatically activate when moderation features are used.)*

---

## 💡 Acknowledgments & Inspiration

The Group Moderation Engine, Content Locks, Security Federations, and Group Commands features in this project were inspired by the conceptual architecture of **Miss Rose** and **AegisBot**.

---

## 🧪 Automated Moderation Testing & Bot Outbound Anti-Spam Shield

The Group Moderation Engine includes an **Autonomous Test Suite** accessible via the Web UI by clicking **Generate Test Commands 🧪** inside any group's settings panel, as well as a **Bot Outbound Anti-Spam Shield 🛡️**.

- **Bot Outbound Anti-Spam Shield 🛡️**:
  - Active by default for all moderation-enabled groups.
  - Automatically triggers if the bot sends 5+ messages in 5 seconds in a chat.
  - Sends one final warning notification before muting.
  - Calculates mute duration via the formula: `muteSeconds = Math.max(10, msgs_in_5s * group_members)` (e.g. 5 msgs × 20 members = 100 seconds mute).
  - Automatically un-mutes after expiration. (Telegram Relay messages are explicitly exempt).

- **Automated Test Modes**:
  - 📋 **Manual Mode (Default)**: Generates sample command payloads and trigger strings categorized by type for manual copying & pasting into WhatsApp.
  - 🤖 **Autonomous Mode**: Runs automated command test suites directly from the Web UI with customizable execution delays (`delay_ms`) and selective subtest feature checkboxes (*Select All* / *Select None*).
- **Options**:
  - **Safe-Only Commands**: Restricts automated testing to read-only diagnostic commands (`!rules`, `!help`, `!notes`, `!filters`, `!warns`, `!locks`, `!info`) to avoid accidental kicks, bans, or mutes in active production groups.
- **Live Output Streaming**: Renders real-time log events in the modal as commands are dispatched and verified.
- **Group Verification Report**: Formats and dispatches a comprehensive Markdown test summary report to the target WhatsApp group upon completion.

- **AegisBot Project**: Private companion repository (`FaserF/AegisBot`)
