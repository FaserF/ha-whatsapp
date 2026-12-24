# AI Agent Reference: ha-whatsapp

## 1. Rules & Token Efficiency

- Output: Bullet points only (<=5 items for changes), no pleasantries/filler/narration, default English (EN).
- Code/Files: Targeted reads (`StartLine`/`EndLine`). Markdown links only, no code echo. No unrequested plans/walkthroughs.
- Tests/Linters: Report failures only. Run specific test files (`pytest tests/<test_file>.py`).

## 2. Architecture (`custom_components/whatsapp`)

- `__init__.py`: Setup, unload, service registration, reload handlers.
- `api.py`: Baileys / REST WhatsApp bridge.
- `coordinator.py`: HA `DataUpdateCoordinator`.
- `config_flow.py`: UI configuration, re-auth, options flow.
- `notify.py`, `sensor.py`, `binary_sensor.py`, `button.py`: HA entity platforms.
- `strings.json`, `translations/`: UI localization (EN/DE).

## 3. Coding & HA Standards

- **Async Pattern**: All I/O must use HA `async_` patterns and `async_get_clientsession(hass)`.
- **Hygiene**: No `raise e` (use `raise ... from e` or naked `raise`). `except: pass` strictly forbidden.
- **Typing**: 100% type hints for mypy.
- **Strings**: All user-facing strings in `strings.json` and mirrored in `translations/de.json`.

## 4. CLI Commands

- Run test: `pytest tests/test_config_flow.py`
- Lint: `ruff check custom_components tests --fix && mypy custom_components`
- Format: `ruff format custom_components tests`

## 5. Fast Access, Testing & Paired Add-on Verification

Privacy-safe access patterns for testing `ha-whatsapp` alongside its companion WhatsApp add-on/bridge (no personal domains, private/Tailscale IPs, user-home paths, or secrets).

| Target / Tool | Access Pattern | Best Used For |
|---|---|---|
| **SSH: `dell-worker`** | `ssh dell-worker` (often already local) | `pytest`, `ruff`, `mypy`, and mocked Baileys/REST contract tests |
| **SSH: `ha`** | `ssh ha` | Live `ha core logs`, integration reload checks, and paired WhatsApp add-on status |
| **HA Dev Instance** | Dev add-on / `ha-dev` (`:8124`) | Isolated `config_flow`, re-auth, notify/service, and QR pairing tests |
| **MCPHub Gateway** | `$MCPHUB_URL` (`Authorization: Bearer $MCPHUB_TOKEN`) | Unified MCP access for HA state checks, logs, and docs |
| **Infisical** | `$INFISICAL_HOST` / `infisical run -- ...` | Inject bridge/webhook tokens for local E2E tests; never commit JIDs, phone numbers, or auth sessions |

- **Paired add-on rule:** Verify webhook/REST payload compatibility with `FaserF/hassio-addons/whatsapp` whenever changing `api.py`, JID normalization, or session auth flows.
- **Privacy rule:** Never commit real phone numbers, JIDs, QR payloads, or WhatsApp session credentials to code, logs, or test fixtures.

---

<!-- faserf-agents-tooling-v10 -->

## Tooling, MCPHub & Template-First Centralization (`v10`)

* **Local `gh` CLI First:** Always use local `gh` CLI subcommands (`gh pr`, `gh issue`, `gh run`, `gh workflow`, `gh release`, `gh repo`) with `--json` / `--jq` for GitHub operations (`gh api` only when no subcommand exists).
* **MCPHub MCP for External Integrations:** Route external tool and service calls (Home Assistant, ADB, Playwright, docs, search, external APIs) exclusively through MCPHub (`$MCPHUB_URL` with `Authorization: Bearer $MCPHUB_TOKEN`). Do not spawn duplicate local MCP servers or hardcode credentials.
* **Template-First (`FaserF/repo-template` SSoT):** Centralize reusable CI workflows (`reusable-*.yml@v10`), design tokens (`@faserf/tokens@10`), UI kits (`@faserf/*`), SDKs (`faserf-*`), and resilient HTTP clients in [`FaserF/repo-template`](https://github.com/FaserF/repo-template). If a shared capability is missing there, implement it in `FaserF/repo-template` first — **push directly to `main` when acting as repository owner (`FaserF`), or open a focused Pull Request for everyone else** — and run guided `/grill-me` playbooks via `prompts/` (`python3 scripts/run_prompt.py`).

---

<!-- faserf-agx-offload-v1 -->

## AGX Offload & Routing Policy (Optional Gemini Web Pool)

When an `agx` MCP server is available (separate Gemini Web Agent quota), offload only when reasoning or research effort clearly exceeds handoff overhead:

* **Delegate to `agx` (via a lightweight `flash_lite`/`flash` subagent calling `agx_task_start` + `agx_task_status`):**
  * Deep web/documentation research, API comparisons, and best-practice lookups.
  * Architecture design, data models, refactoring strategies, trade-off analyses, and multi-step plans before editing.
  * Second-opinion reviews for complex bugs, security concerns, or performance bottlenecks (compact text context only).
* **Execute directly locally (never offload to `agx`):**
  * File/code edits, multi-file refactors, shell commands, builds, tests, linters, and tight edit-test loops.
  * Short or trivial questions (~150 words or fewer) and simple syntax/logic fixes.
* **Efficiency & Approval Gate:**
  * Pass only minimal relevant snippets or errors — never dump a full repository.
  * Never poll `agx_task_status` in the main conversation context; consume condensed results instead of echoing them verbatim.
  * If `agx_task_status` returns `needs_approval` or `needs_input`, pause, summarize the question/risk, and obtain explicit user approval before calling `agx_task_reply(user_confirmed=True)`.
