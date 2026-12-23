---
layout: default
title: Messaging, Polls & Media Services
parent: Services & Features
nav_order: 1
---

# Messaging, Polls & Media Services

Back to [Services & Messaging Reference](services.md).

## Messaging

### `whatsapp.send_message`

Sends a plain text message to a WhatsApp user or group. This is the most basic messaging action. Use it for notifications, alerts, or any text-based communication from your automations. Supports emoji, line breaks (\n), and basic formatting (*bold*, *italic*).

Supports `response_variable` to capture the result (`success`, `message_id`).

```yaml
service: whatsapp.send_message
data:
  account: "49171234567"
  target: "49171234567"
  message: |
      🏠 *Home Assistant Alert*
      
      The front door was opened at {{ now().strftime('%H:%M') }}.
  quote: "3EB0B8A7C2E4F6789ABCDE"
  reply_to: "3EB0B8A7C2E4F6789ABCDE"
  expiration: 86400
response_variable: send_result
```

*Response Data:*

```json
{
  "success": true,
  "message_id": "3EB0B8A7C2E4F6789ABCDE"
}
```

### `whatsapp.edit_message`

Edits the text content of a previously sent message. The message will show "(edited)" indicator. Useful for correcting typos or updating information in a sent message. Only works for text messages, not media.

```yaml
service: whatsapp.edit_message
data:
  account: "49171234567"
  target: "49171234567"
  message_id: "3EB0B8A7C2E4F6789ABCDE"
  message: "Updated: The meeting is now at 3 PM instead of 2 PM."
```

### `whatsapp.revoke_message`

Deletes a previously sent message for everyone in the chat. Works like "Delete for Everyone" in WhatsApp. The message is replaced with "This message was deleted". Must be called within the WhatsApp time limit (usually ~1 hour for groups, longer for individual chats).

```yaml
service: whatsapp.revoke_message
data:
  account: "49171234567"
  target: "49171234567"
  message_id: "3EB0B8A7C2E4F6789ABCDE"
```

### `whatsapp.send_reaction`

Adds an emoji reaction to a specific message. Just like tapping and holding a message in WhatsApp to react. Requires the message_id which you receive from webhook events or from the response of a send action.

```yaml
service: whatsapp.send_reaction
data:
  account: "49171234567"
  target: "49171234567"
  message_id: "3EB0B8A7C2E4F6789ABCDE"
  reaction: "👍"
```

### `whatsapp.forward_message`

Forwards an existing message to another chat target.

```yaml
service: whatsapp.forward_message
data:
  account: "..."
  target: "..."
  message_id: "..."
  destination: "..."
```

### `whatsapp.star_message`

Stars a specific message in a chat.

```yaml
service: whatsapp.star_message
data:
  account: "..."
  target: "..."
  message_id: "..."
```

### `whatsapp.unstar_message`

Unstars a specific message in a chat.

```yaml
service: whatsapp.unstar_message
data:
  account: "..."
  target: "..."
  message_id: "..."
```

### `whatsapp.pin_message`

Pins a message in a chat.

```yaml
service: whatsapp.pin_message
data:
  account: "..."
  target: "..."
  message_id: "..."
  duration: "..."
```

### `whatsapp.unpin_message`

Unpins a message in a chat.

```yaml
service: whatsapp.unpin_message
data:
  account: "..."
  target: "..."
  message_id: "..."
```

## Polls/Buttons

### `whatsapp.send_poll`

Sends an interactive poll/survey to a WhatsApp user or group. Recipients can vote on the options. Perfect for household decisions, dinner choices, or gathering feedback from family members. Note: Poll results are received via webhook events.

```yaml
service: whatsapp.send_poll
data:
  account: "49171234567"
  target: "49171234567"
  question: "What should we have for dinner tonight?"
  options: ['Pizza 🍕', 'Sushi 🍣', 'Pasta 🍝', 'Order something else']
  allow_multiple_responses: true
  quote: "3EB0B8A7C2E4F6789ABCDE"
  reply_to: "3EB0B8A7C2E4F6789ABCDE"
  expiration: 86400
```

### `whatsapp.send_buttons`

Sends a message with interactive buttons that the recipient can tap. Note: WhatsApp/Meta has deprecated legacy interactive buttons on standard Multi-Device (Web) accounts, which may cause modern WhatsApp clients to display only text without clickable buttons. For reliable 1-click interactions, use 'whatsapp.send_poll' instead. See [Buttons Guide](https://faserf.github.io/ha-whatsapp/buttons) for details.

```yaml
service: whatsapp.send_buttons
data:
  account: "49171234567"
  target: "49171234567"
  message: |
      🚨 *Security Alert*
      
      Motion detected at the front door. What would you like to do?
  buttons: [{'id': 'arm_alarm', 'displayText': '🔒 Arm Alarm'}, {'id': 'view_camera', 'displayText': '📷 View Camera'}, {'id': 'ignore', 'displayText': '✓ Dismiss'}]
  footer: "Tap a button to respond"
  quote: "3EB0B8A7C2E4F6789ABCDE"
  reply_to: "3EB0B8A7C2E4F6789ABCDE"
  expiration: 86400
```

### `whatsapp.send_list`

Sends an interactive list/menu that expands when the user taps a button. Contains sections with selectable rows. When a row is selected, its ID is sent back via webhook. Ideal for complex menus, settings selection, or multi-option responses.

```yaml
service: whatsapp.send_list
data:
  account: "49171234567"
  target: "49171234567"
  title: "🏠 Smart Home Control"
  text: "Select an action from the menu below to control your home."
  button_text: "Open Menu"
  sections: [{'title': 'Lighting', 'rows': [{'id': 'lights_on', 'title': '💡 All Lights On', 'description': 'Turn on all lights in the house'}, {'id': 'lights_off', 'title': '🌙 All Lights Off', 'description': 'Turn off all lights'}]}, {'title': 'Climate', 'rows': [{'id': 'heating_boost', 'title': '🔥 Heating Boost', 'description': 'Boost heating for 1 hour'}, {'id': 'ac_on', 'title': '❄️ AC On', 'description': 'Turn on air conditioning'}]}]
```

## Media & Location

### `whatsapp.send_image`

Sends an image with an optional caption to a WhatsApp user or group. The image must be accessible via a public URL (HTTPS recommended). Ideal for sending camera snapshots, graphs, or notifications with visuals. Supported formats: JPEG, PNG, WebP. Max size: 16MB.

```yaml
service: whatsapp.send_image
data:
  account: "49171234567"
  target: "49171234567"
  url: "https://my-home.duckdns.org/local/camera_snapshots/front_door.jpg"
  caption: "📷 Front door camera snapshot at {{ now().strftime('%H:%M:%S') }}"
  quote: "3EB0B8A7C2E4F6789ABCDE"
  reply_to: "3EB0B8A7C2E4F6789ABCDE"
  expiration: 86400
```

### `whatsapp.send_document`

Sends a document/file to a WhatsApp user or group. Supports PDF, Word, Excel, ZIP, and many other file types. Perfect for sending reports, invoices, backups, or log files. The file must be accessible via a public URL. Max size: 100MB.

```yaml
service: whatsapp.send_document
data:
  account: "49171234567"
  target: "49171234567"
  url: "https://my-home.duckdns.org/local/reports/energy_report.pdf"
  file_name: "Energy_Report_January_2024.pdf"
  mimetype: "audio/mpeg"
  message: "📊 Here's your monthly energy consumption report."
  quote: "3EB0B8A7C2E4F6789ABCDE"
  reply_to: "3EB0B8A7C2E4F6789ABCDE"
  expiration: 86400
```

### `whatsapp.send_video`

Sends a video file to a WhatsApp user or group. Useful for sending security camera clips, doorbell recordings, or any video content. Supported formats: MP4, 3GP, MOV. Max size: 16MB for standard, 64MB for WhatsApp Web.

```yaml
service: whatsapp.send_video
data:
  account: "49171234567"
  target: "49171234567"
  url: "https://my-home.duckdns.org/local/clips/doorbell_motion.mp4"
  message: "🚪 Motion detected at front door - {{ now().strftime('%H:%M') }}"
  quote: "3EB0B8A7C2E4F6789ABCDE"
  reply_to: "3EB0B8A7C2E4F6789ABCDE"
  expiration: 86400
  seconds: 33
```

### `whatsapp.send_audio`

Sends an audio file or voice note to a WhatsApp user or group. Can send as a regular audio file (shows as playable file) or as a voice note/PTT (shows with waveform, like a recorded message). Supported formats: MP3, OGG, WAV, AAC. Max size: 16MB.

```yaml
service: whatsapp.send_audio
data:
  account: "49171234567"
  target: "49171234567"
  url: "https://my-home.duckdns.org/local/audio/doorbell_chime.mp3"
  ptt: true
  quote: "3EB0B8A7C2E4F6789ABCDE"
  reply_to: "3EB0B8A7C2E4F6789ABCDE"
  expiration: 86400
  seconds: 33
```

### `whatsapp.send_location`

Sends a location pin to a WhatsApp user or group. The recipient sees an interactive map preview they can tap to open in their maps app. Perfect for sharing addresses, meeting points, or your home location for deliveries.

```yaml
service: whatsapp.send_location
data:
  account: "49171234567"
  target: "49171234567"
  latitude: 48.137154
  longitude: 11.576124
  name: "Home"
  address: "Marienplatz 1, 80331 München, Germany"
  quote: "3EB0B8A7C2E4F6789ABCDE"
  reply_to: "3EB0B8A7C2E4F6789ABCDE"
  expiration: 86400
```

### `whatsapp.send_contact`

Sends a contact card (vCard) to a WhatsApp user or group. The recipient can save the contact directly to their phone. Useful for sharing business contacts, emergency numbers, or service provider details.

```yaml
service: whatsapp.send_contact
data:
  account: "49171234567"
  target: "49171234567"
  name: "Dr. Max Mustermann"
  contact_number: "+49 89 12345678"
```

### `whatsapp.send_event`

Sends an interactive WhatsApp Group Event message to a chat or group. Group members can RSVP directly inside WhatsApp.

```yaml
service: whatsapp.send_event
data:
  account: "49171234567"
  target: "123456789@g.us"
  name: "Squash - Tuesday evening"
  description: "Court 1 booked from 20:00 to 21:00"
  date: "2026-07-22T20:00:00"
  location: "SquashCity Amsterdam"
  join_link: "https://call.whatsapp.com/video/example"
  is_canceled: false
  expiration: 86400
```

## Status/Stories

### `whatsapp.send_status`

Posts a text or image/media status (story) to status@broadcast.

```yaml
service: whatsapp.send_status
data:
  account: "..."
  message: "..."
  url: "..."
  caption: "..."
```

