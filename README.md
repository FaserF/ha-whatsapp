<!-- readme:header-start -->
<!-- ha-marketplace:exclude-start -->
<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=03a9f4&height=200&section=header&text=WhatsApp%20Integration&fontSize=44&fontColor=ffffff&fontAlignY=40&desc=Homeassistant%20Integration%20to%20interact%20with%20WhatsApp&descAlignY=68&descSize=18" alt="WhatsApp Integration Banner" width="100%">
</p>
<!-- ha-marketplace:exclude-end -->

# WhatsApp Integration

<!-- ha-marketplace:exclude-start -->
[![CI](https://github.com/FaserF/ha-whatsapp/actions/workflows/ci.yml/badge.svg)](https://github.com/FaserF/ha-whatsapp/actions/workflows/ci.yml)
[![Downloads (Current release)](https://img.shields.io/github/downloads/FaserF/ha-whatsapp/latest/whatsapp.zip?label=Downloads%20(Current%20release)&style=flat-square)](https://github.com/FaserF/ha-whatsapp/releases)
[![GitHub Release](https://img.shields.io/github/v/release/FaserF/ha-whatsapp?style=flat-square)](https://github.com/FaserF/ha-whatsapp/releases)
[![License](https://img.shields.io/github/license/FaserF/ha-whatsapp.svg?style=flat-square)](LICENSE)
[![Home Assistant Marketplace (fka HACS)](https://img.shields.io/badge/HA-Marketplace-blue.svg?style=flat-square)](https://my.home-assistant.io/redirect/marketplace_repository/?repository=FaserF/ha-whatsapp&category=integration)
[![Add to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=whatsapp)
[![Flagship Website](https://img.shields.io/badge/website-Live_Site-brightgreen.svg?style=flat-square)](https://faserf.github.io/ha-whatsapp/)
[![Live Demo](https://img.shields.io/badge/demo-Interactive-success.svg?style=flat-square)](https://faserf.github.io/ha-whatsapp/demo/)
[![Documentation](https://img.shields.io/badge/docs-Complete_Reference-blue.svg?style=flat-square)](https://faserf.github.io/ha-whatsapp/docs/)
<!-- ha-marketplace:exclude-end -->

Homeassistant Integration to interact with WhatsApp

## 🧭 Quick Links

| | | | |
| :--- | :--- | :--- | :--- |
| [🌐 Website](https://faserf.github.io/ha-whatsapp/) | [🚀 Live Demo](https://faserf.github.io/ha-whatsapp/demo/) | [📖 Docs](https://faserf.github.io/ha-whatsapp/docs/) | [🐛 Issues](https://github.com/FaserF/ha-whatsapp/issues) |
| [📦 Installation](#-installation) | [🏠 All HA Projects](https://fabiseitz.de/ha) | [❤️ Support](#-support-this-project) | [📄 License](#-license) |
<!-- readme:header-end -->

<!-- readme:docs-start -->
## 📖 Documentation & Guides

> Browse the interactive documentation UI at **[https://faserf.github.io/ha-whatsapp/docs/](https://faserf.github.io/ha-whatsapp/docs/)** — featuring full-text search, dark/light mode, configuration guides, and FAQ.

[📦 Installation](https://faserf.github.io/ha-whatsapp/docs/installation/) · [⚙️ Configuration](https://faserf.github.io/ha-whatsapp/docs/configuration/) · [🛠️ Troubleshooting](https://faserf.github.io/ha-whatsapp/docs/troubleshooting/) · [✨ Features](https://faserf.github.io/ha-whatsapp/docs/features/) · [🔌 API](https://faserf.github.io/ha-whatsapp/docs/api/) · [🏗️ Architecture](https://faserf.github.io/ha-whatsapp/docs/architecture/) · [🧪 Development](https://faserf.github.io/ha-whatsapp/docs/development/) · [🛡️ Security](https://faserf.github.io/ha-whatsapp/docs/security/)
<!-- readme:docs-end -->

<!-- readme:auto-start -->

## 🏗️ Architecture Overview

Homeassistant Integration to interact with WhatsApp (`v2.1.11-dev0`)

- **Type:** `ha-integration`
- **Repository:** `https://github.com/FaserF/ha-whatsapp`
- **HA Domain:** `whatsapp` (`local_push`)
- **Detected CLI Flags:** 3 option(s)

## 📋 Prerequisites

- Home Assistant `2026.11.0+`
- HACS / Home Assistant Marketplace (recommended) or manual copy

## 🚀 Quickstart

1. Install via **Home Assistant Marketplace (fka HACS)** or copy `custom_components/whatsapp` into your HA `/config/custom_components/`.
2. Restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration** and select **WhatsApp Integration**.

## ⚙️ Configuration

| Key | Scope | Type | Description |
| :--- | :--- | :--- | :--- |
| `host` | `config:user, config:reconfigure` | `string/auto` | Addon Host URL |
| `api_key` | `config:user, config:reconfigure, options:init` | `string/auto` | API Token (from Addon UI) |
| `request_new_qr` | `config:scan` | `string/auto` | Request new QR Code |
| `use_phone_pairing` | `config:scan` | `string/auto` | Pair with Phone Number instead |
| `phone_number` | `config:phone_pairing` | `string/auto` | Phone Number (with country code, e.g. 49151...) |
| `version` | `config:hassio_confirm` | `string/auto` | Add-on Version |
| `continue_with_passkey` | `config:passkey_warning` | `string/auto` | Try Option 2: Approve passkey on phone (experimental) |
| `action` | `config:already_connected` | `string/auto` | How would you like to proceed? |
| `privacy_accepted` | `config:privacy` | `string/auto` | I understand and accept this data processing |
| `sentinel_issues_opt_in` | `config:privacy` | `string/auto` | Optional: Share redacted error & diagnostic reports via HA Sentinel |
| `sentinel_analytics_opt_in` | `config:privacy` | `string/auto` | Optional: Share anonymous usage counters via HA Sentinel |
| `debug_payloads` | `options:init` | `option` | Debug Payloads (Log incoming events) |
| `polling_interval` | `options:init` | `option` | Polling Interval (Seconds) |
| `mask_sensitive_data` | `options:init` | `option` | Mask Sensitive Data in Logs |
| `mark_as_read` | `options:init` | `option` | Mark messages as read (send blue ticks) |
| `retry_attempts` | `options:init` | `option` | Retry Attempts (on failure) |
| `whitelist` | `options:init` | `option` | Whitelisted Users/Groups (Comma-separated phone numbers or Group IDs. Leave empty for no whitelist) |
| `recipient_aliases` | `options:init` | `option` | Recipient Aliases (YAML dict mapping names to numbers/JIDs) |
| `self_messages` | `options:init` | `option` | Process messages from self (Legacy fallback; message_sent event is recommended) |
| `buttons_as_polls` | `options:init` | `option` | Emulate Buttons via Polls (Converts send_buttons to native Polls & fires button events on vote) |
| `reset_session` | `options:init` | `option` | Reset Session (Logout & Clear Data) |

## 🔌 Services & Endpoints

**Home Assistant Services:** `whatsapp.add_chat_label`, `whatsapp.add_group_participant`, `whatsapp.add_telegram_mapping`, `whatsapp.archive_chat`, `whatsapp.block_contact`, `whatsapp.check_number`, `whatsapp.clear_chat`, `whatsapp.clear_warnings`, `whatsapp.configure_telegram_bot`, `whatsapp.configure_webhook`, `whatsapp.create_group`, `whatsapp.delete_chat`, `whatsapp.demote_group_participant`, `whatsapp.disable_moderation`, `whatsapp.edit_message`, `whatsapp.enable_moderation`, `whatsapp.follow_channel`, `whatsapp.forward_message`, `whatsapp.get_channel_info`, `whatsapp.get_chat_messages`, `whatsapp.get_contact_info`, `whatsapp.get_contacts`, `whatsapp.get_profile_picture`, `whatsapp.import_moderation_config`, `whatsapp.join_group`, `whatsapp.leave_group`, `whatsapp.mark_as_read`, `whatsapp.mark_as_unread`, `whatsapp.mute_channel`, `whatsapp.mute_chat`, `whatsapp.pin_message`, `whatsapp.promote_group_participant`, `whatsapp.remove_chat_label`, `whatsapp.remove_group_participant`, `whatsapp.remove_telegram_mapping`, `whatsapp.reset_auto_responder_seen`, `whatsapp.revoke_message`, `whatsapp.search_groups`, `whatsapp.send_audio`, `whatsapp.send_buttons`, `whatsapp.send_contact`, `whatsapp.send_document`, `whatsapp.send_event`, `whatsapp.send_image`, `whatsapp.send_list`, `whatsapp.send_location`, `whatsapp.send_message`, `whatsapp.send_poll`, `whatsapp.send_reaction`, `whatsapp.send_status`, `whatsapp.send_video`, `whatsapp.set_auto_responder`, `whatsapp.star_message`, `whatsapp.unarchive_chat`, `whatsapp.unblock_contact`, `whatsapp.unfollow_channel`, `whatsapp.unmute_channel`, `whatsapp.unmute_chat`, `whatsapp.unpin_message`, `whatsapp.unstar_message`, `whatsapp.update_group_description`, `whatsapp.update_group_settings`, `whatsapp.update_group_subject`, `whatsapp.update_presence`, `whatsapp.warn_user`

## 🔗 Automatic FaserF Ecosystem Connectors

| Connector | Protocol | Integration |
| :--- | :--- | :--- |
| **Home Assistant Supervisor / Core** | `native` | Standardized `faserf-ha-templates` / `faserf-addon-sdk` lifecycle & repairs |

## 🛠️ Troubleshooting

- `addon_install_error`: Failed to install the WhatsApp Add-on. Please check the Supervisor logs.
- `cannot_connect`: Failed to connect to the WhatsApp Addon. Please ensure the [WhatsApp Addon](https://github.com/FaserF/hassio-addons/tree/master/whatsapp) is installed and running.
- `connection_error`: Not connected to WhatsApp. Please scan the QR code first.
- `invalid_api_key_format`: The API Token must be 8 to 128 alphanumeric characters (a-z, A-Z, 0-9, _, -).
- `invalid_auth`: Invalid authentication
- `invalid_url`: Invalid URL format.
- `no_results`: No matching results found. Please adjust your search.
- `passkey_timeout`: Passkey approval was not received within 2 minutes. Open WhatsApp on your phone and look for a passkey/notification prompt, then click Submit to try again.
- `privacy_required`: Please confirm the data processing notice to continue.
- `qr_timeout`: QR code generation timed out or failed. Please check the addon log, ensure it is online, and click Submit to try again.
- `rate_limit`: Too many requests. Please wait 15 minutes and try again.
- `timeout`: Connection timed out. Please try again.

<!-- readme:auto-end -->

<!-- readme:install-start -->
<!-- ha-marketplace:exclude-start -->
## 📦 Installation

### Home Assistant Marketplace (fka HACS) (Recommended)

1. Open **Home Assistant Marketplace** (or **HACS**) in Home Assistant.
2. Search for **ha-whatsapp** (or add `https://github.com/FaserF/ha-whatsapp` as a custom repository).
3. Download the integration and restart Home Assistant.
4. Add the integration via **Settings → Devices & Services → Add Integration** (`whatsapp`).

> 💡 **Browse all FaserF Home Assistant integrations & add-ons:** [https://fabiseitz.de/ha](https://fabiseitz.de/ha)

<!-- ha-marketplace:exclude-end -->
<!-- readme:install-end -->

<!-- readme:support-start -->
## ❤️ Support This Project

> I maintain this project in my **free time** — bug hunting, new features, and testing on real hardware. Every donation helps keep open-source projects independent and 100% free.

<div align="center">

[![GitHub Sponsors](https://img.shields.io/badge/Sponsor%20on-GitHub-%23EA4AAA?style=for-the-badge&logo=github-sponsors&logoColor=white)](https://github.com/sponsors/FaserF)&nbsp;&nbsp;
[![PayPal](https://img.shields.io/badge/Donate%20via-PayPal-%2300457C?style=for-the-badge&logo=paypal&logoColor=white)](https://paypal.me/FaserF)

</div>

More sponsorship options: [https://github.com/sponsors/FaserF](https://github.com/sponsors/FaserF)
<!-- readme:support-end -->

<!-- readme:footer-start -->
## 🤖 Autonomous Agent Commands

Interact with `faserf-hermes-agent[bot]` in issues and pull requests:

- `@faserf-hermes-agent review` — Request an on-demand automated code review.
- `@faserf-hermes-agent resolve` — Request autonomous investigation and bugfix PR generation.
- `@faserf-hermes-agent help` — Display supported commands and capabilities.

## 🤝 Contributing

Contributions, issues, and feature requests are welcome via the [issues page](https://github.com/FaserF/ha-whatsapp/issues).

## 📄 License

Distributed under the [MIT License](LICENSE).
<!-- readme:footer-end -->
