---
layout: default
title: Group, Chat & Contact Services
parent: Services & Features
nav_order: 2
---

# Group, Chat & Contact Services

Back to [Services & Messaging Reference](services.md).

## Group Management

### `whatsapp.create_group`

Creates a new WhatsApp group with subject and initial participants.

```yaml
service: whatsapp.create_group
data:
  account: "..."
  subject: "..."
  participants: "..."
```

### `whatsapp.add_group_participant`

Adds participants to an existing WhatsApp group.

```yaml
service: whatsapp.add_group_participant
data:
  account: "..."
  target: "..."
  participants: "..."
```

### `whatsapp.remove_group_participant`

Removes participants from a WhatsApp group.

```yaml
service: whatsapp.remove_group_participant
data:
  account: "..."
  target: "..."
  participants: "..."
```

### `whatsapp.promote_group_participant`

Promotes participants to group admin.

```yaml
service: whatsapp.promote_group_participant
data:
  account: "..."
  target: "..."
  participants: "..."
```

### `whatsapp.demote_group_participant`

Demotes group admins to regular participants.

```yaml
service: whatsapp.demote_group_participant
data:
  account: "..."
  target: "..."
  participants: "..."
```

### `whatsapp.leave_group`

Leaves a WhatsApp group.

```yaml
service: whatsapp.leave_group
data:
  account: "..."
  target: "..."
```

### `whatsapp.update_group_subject`

Changes the title / subject of a WhatsApp group.

```yaml
service: whatsapp.update_group_subject
data:
  account: "..."
  target: "..."
  subject: "..."
```

### `whatsapp.update_group_description`

Changes the description of a WhatsApp group.

```yaml
service: whatsapp.update_group_description
data:
  account: "..."
  target: "..."
  description: "..."
```

### `whatsapp.update_group_settings`

Configures group announcement mode and info restriction mode.

```yaml
service: whatsapp.update_group_settings
data:
  account: "..."
  target: "..."
  announce: "..."
  locked: "..."
```

### `whatsapp.join_group`

Joins a group using an invite link or code.

```yaml
service: whatsapp.join_group
data:
  account: "..."
  code: "..."
```

### `whatsapp.search_groups`

Finds WhatsApp Group IDs by searching for group names.
⚠️ IMPORTANT: Results appear as a PERSISTENT NOTIFICATION in Home Assistant! After running this service, click the bell icon (🔔) in the sidebar to see results.
The notification shows a table with Group Name, Group ID, and participant count. Copy the Group ID (format: <120363012345678901@g.us>) to use in other services.

```yaml
service: whatsapp.search_groups
data:
  account: "49171234567"
  name_filter: "Family"
```

## Chat Management

### `whatsapp.mark_as_read`

Marks messages as read in a chat (blue double-check ✓✓). Works for both individual chats AND group chats.
• With message_id: Marks that specific message as read • Without message_id: Marks ALL unread messages in the chat as read

```yaml
service: whatsapp.mark_as_read
data:
  account: "49171234567"
  target: "49171234567"
  message_id: "3EB0B8A7C2E4F6789ABCDE"
```

### `whatsapp.mark_as_unread`

Marks a specific chat as unread. Works for both individual chats AND group chats.

```yaml
service: whatsapp.mark_as_unread
data:
  account: "49171234567"
  target: "49171234567"
```

### `whatsapp.archive_chat`

Archives a chat.

```yaml
service: whatsapp.archive_chat
data:
  account: "..."
  target: "..."
```

### `whatsapp.unarchive_chat`

Unarchives a chat.

```yaml
service: whatsapp.unarchive_chat
data:
  account: "..."
  target: "..."
```

### `whatsapp.mute_chat`

Mutes notifications for a chat.

```yaml
service: whatsapp.mute_chat
data:
  account: "..."
  target: "..."
  duration_ms: "..."
```

### `whatsapp.unmute_chat`

Unmutes notifications for a chat.

```yaml
service: whatsapp.unmute_chat
data:
  account: "..."
  target: "..."
```

### `whatsapp.clear_chat`

Clears all messages in a chat history, effectively emptying the conversation while keeping the chat itself listed in your chat list.

**Fields**:

- **account** (Optional): Specify the account to use if you have multiple accounts configured.
- **target**: The phone number or Group JID to clear.
  - Examples: `"491701234567"`, `"+49 170 1234567"`, `"120363012345678901@g.us"`

```yaml
service: whatsapp.clear_chat
data:
  account: "..."
  target: "491701234567"
```

### `whatsapp.delete_chat`

Deletes a chat entirely from WhatsApp. The conversation will be removed from your chat list.

**Fields**:

- **account** (Optional): Specify the account to use if you have multiple accounts configured.
- **target**: The phone number or Group JID to delete.
  - Examples: `"491701234567"`, `"+49 170 1234567"`, `"120363012345678901@g.us"`

**Example Automation**: Periodic cleanup of test or alert chats to prevent ban risk.

```yaml
alias: "WhatsApp: Cleanup Test Chat"
trigger:
  - platform: time
    at: "03:00:00"
action:
  - service: whatsapp.delete_chat
    data:
      target: "491701234567"
```

### `whatsapp.get_chat_messages`

Fetches recent stored messages for a chat.

```yaml
service: whatsapp.get_chat_messages
data:
  account: "..."
  target: "..."
  limit: "..."
```

## Contacts & Profile

### `whatsapp.get_contacts`

Retrieves the list of contacts cached from your paired phone. Returns response data with contact details (id/JID, name from phonebook, notify/pushName, verified_name). Note: 'notify' is populated when contacts send a message, 'verified_name' is for Business accounts only.

**Managing Contacts**: This service pulls contacts synchronized directly from the phonebook on your paired device. If you wish to manage contacts, you should add or edit them within the contacts app on the actual paired phone. The changes will eventually sync and reflect in the output of `whatsapp.get_contacts`.

```yaml
service: whatsapp.get_contacts
data:
  account: "49171234567"
```

### `whatsapp.check_number`

Checks if a phone number exists on WhatsApp and whether it is saved in your paired phone's contacts. Returns response data with 'exists', 'in_contacts', 'name', 'notify', and 'jid'.

```yaml
service: whatsapp.check_number
data:
  account: "49171234567"
  number: "49171234567"
```

### `whatsapp.get_profile_picture`

Fetches profile picture / avatar URL of contact or group.

```yaml
service: whatsapp.get_profile_picture
data:
  account: "..."
  target: "..."
```

### `whatsapp.get_contact_info`

Fetches contact status/about message.

```yaml
service: whatsapp.get_contact_info
data:
  account: "..."
  target: "..."
```

### `whatsapp.block_contact`

Blocks a contact number.

```yaml
service: whatsapp.block_contact
data:
  account: "..."
  target: "..."
```

### `whatsapp.unblock_contact`

Unblocks a contact number.

```yaml
service: whatsapp.unblock_contact
data:
  account: "..."
  target: "..."
```

### `whatsapp.update_presence`

Updates your online presence status in a specific chat. Shows typing indicator, recording indicator, or online/offline status. Use "composing" before sending a message to show "typing...", or "recording" to show "recording audio...".

```yaml
service: whatsapp.update_presence
data:
  account: "49171234567"
  target: "49171234567"
  presence: "composing"
```

