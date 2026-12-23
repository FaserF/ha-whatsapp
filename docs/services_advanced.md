---
layout: default
title: Channels, Labels, Moderation & Bridge Services
parent: Services & Features
nav_order: 3
---

# Channels, Labels, Moderation & Bridge Services

Back to [Services & Messaging Reference](services.md).

## Channel/Newsletter

### `whatsapp.get_channel_info`

Fetches metadata for a WhatsApp Channel (Newsletter) via JID or invite code.

```yaml
service: whatsapp.get_channel_info
data:
  account: "..."
  target: "..."
  code: "..."
```

### `whatsapp.follow_channel`

Follows a WhatsApp Channel (Newsletter).

```yaml
service: whatsapp.follow_channel
data:
  account: "..."
  target: "..."
```

### `whatsapp.unfollow_channel`

Unfollows a WhatsApp Channel (Newsletter).

```yaml
service: whatsapp.unfollow_channel
data:
  account: "..."
  target: "..."
```

### `whatsapp.mute_channel`

Mutes notifications for a WhatsApp Channel.

```yaml
service: whatsapp.mute_channel
data:
  account: "..."
  target: "..."
```

### `whatsapp.unmute_channel`

Unmutes notifications for a WhatsApp Channel.

```yaml
service: whatsapp.unmute_channel
data:
  account: "..."
  target: "..."
```

## Business Labels

### `whatsapp.add_chat_label`

Adds a WhatsApp Business label to a chat.

```yaml
service: whatsapp.add_chat_label
data:
  account: "..."
  target: "..."
  label_id: "..."
```

### `whatsapp.remove_chat_label`

Removes a WhatsApp Business label from a chat.

```yaml
service: whatsapp.remove_chat_label
data:
  account: "..."
  target: "..."
  label_id: "..."
```

## Moderation

### `whatsapp.enable_moderation`

Enables group moderation engine for a target WhatsApp group.

```yaml
service: whatsapp.enable_moderation
data:
  account: "..."
  target: "..."
```

### `whatsapp.disable_moderation`

Disables group moderation engine for a target WhatsApp group.

```yaml
service: whatsapp.disable_moderation
data:
  account: "..."
  target: "..."
```

### `whatsapp.warn_user`

Issues a warning to a group user and enforces penalty upon reaching maximum warnings.

```yaml
service: whatsapp.warn_user
data:
  account: "..."
  target: "..."
  user_id: "..."
  reason: "..."
```

### `whatsapp.clear_warnings`

Clears all active warnings for a group member.

```yaml
service: whatsapp.clear_warnings
data:
  account: "..."
  target: "..."
  user_id: "..."
```

### `whatsapp.import_moderation_config`

Imports JSON moderation configuration for a group.

```yaml
service: whatsapp.import_moderation_config
data:
  account: "..."
  target: "..."
  config: "..."
```

## Telegram Bridge

### `whatsapp.configure_telegram_bot`

Configures or updates Telegram Bot token and active state for the native bridge.

```yaml
service: whatsapp.configure_telegram_bot
data:
  account: "..."
  bot_token: "..."
  enabled: "..."
```

### `whatsapp.add_telegram_mapping`

Creates or updates a chat bridging mapping between WhatsApp and Telegram.

```yaml
service: whatsapp.add_telegram_mapping
data:
  account: "..."
  bot_id: "..."
  mapping_name: "..."
  wa_jid: "..."
  tg_chat_id: "..."
  sync_mode: "..."
  sync_self_messages: "..."
  tg_thread_id: "..."
  convert_formatting: "..."
  anonymize_phone_numbers: "..."
  ignore_command_prefixes: "..."
  is_direct_chat_mirror: "..."
```

### `whatsapp.remove_telegram_mapping`

Deletes an existing Telegram chat mapping by ID.

```yaml
service: whatsapp.remove_telegram_mapping
data:
  account: "..."
  mapping_id: "..."
```

## Auto Responder

### `whatsapp.set_auto_responder`

Configures and activates/deactivates the automated away / vacation auto-responder.

```yaml
service: whatsapp.set_auto_responder
data:
  account: "49171234567"
  enabled: true
  start_time: "2026-08-20T08:00"
  end_time: "2026-08-30T18:00"
  direct_only: true
  once_per_contact: true
  message_template: "Hello {sender_name}!\n\nI am on vacation{end_time_text}.\n{once_notice}"
```

### `whatsapp.reset_auto_responder_seen`

Clears the cache of contacts who have already received an automated response during the active period.

```yaml
service: whatsapp.reset_auto_responder_seen
data:
  account: "49171234567"
```

## Other

### `whatsapp.configure_webhook`

Configures the webhook URL where the WhatsApp Home Assistant App sends incoming message events. This is how Home Assistant receives incoming messages, button clicks, poll votes, and read receipts. Usually set during initial configuration, but can be updated dynamically.

```yaml
service: whatsapp.configure_webhook
data:
  account: "49171234567"
  url: "https://my-home.duckdns.org/api/webhook/whatsapp_incoming"
  enabled: true
  token: "my_secret_token_12345"
```
