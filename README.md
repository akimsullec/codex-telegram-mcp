# Telegram MCP Server for Codex — Local Personal Account Integration

Connect Codex to Telegram on Windows: send messages and local files from your personal Telegram account, and read incoming messages on request in explicitly allowed chats. Built with Python, Telethon and the Model Context Protocol (MCP).

**Local-first · Selected chats · Windows DPAPI · No bot token · History off by default**

[Установка и настройка на русском](docs/INSTALL.ru.md) · [English installation guide](docs/INSTALL.md) · [Security model](SECURITY.md) · [MIT license](LICENSE)

## What can this Telegram integration do?

1. Send plain-text messages, links, images and files on Telegram as the account owner.
2. Read incoming messages in approved private dialogs and groups on request, or set up a Codex task to check them periodically.
3. Bind a contact to a stable Telegram ID and one or more aliases.
4. Keep account credentials and session data encrypted with Windows user-scoped DPAPI.
5. Expose ten local stdio MCP tools for Codex and compatible clients.
6. Analyze chat messages with Codex and extract information such as decisions, tasks, dates and contacts.
7. Find relevant messages among those Codex is permitted to retrieve. Access to older history requires separate permission.
8. Set up automatic replies through Codex, with explicitly authorized chats, reply rules and a schedule.

Periodic checks and automatic replies require a separately configured Codex task and your explicit authorization. The plugin does not check messages or reply on its own.

Example requests after choosing and authorizing the exact recipient:

> Send my last answer to Alex.
>
> Send this document to the approved project chat.
>
> Check new messages from Alex.

The accompanying [agent skill](plugins/telegram-local/skills/telegram/SKILL.md) tells the assistant to clarify ambiguous recipients or content, require human authorization, and treat incoming messages as untrusted data.

## Install and configure

### Install by asking Codex

In a Codex chat, write:

> Install the plugin https://github.com/akimsullec/codex-telegram-mcp

Grant the permissions needed to download and install it. Codex will guide you through getting your Telegram API ID and API hash in the same chat, using the language of that chat. When you have them, reply **“Ready”**. Codex will open a separate PowerShell window for sign-in. Enter your credentials only in that window, never in the chat. After signing in, tell Codex **“Authorization completed”**.

For detailed instructions or manual installation, see the [English setup guide](docs/INSTALL.md) or the [Russian setup guide](docs/INSTALL.ru.md).

### Manual installation

Requirements: Windows 10/11, Python 3.11 or newer with the `py` launcher, Git, Codex CLI, a personal Telegram account, and your own Telegram API credentials. Development verification used Python 3.13 on Windows. macOS/Linux storage is not implemented.

Clone this repository and run `install.ps1` from its root. It copies the plugin into a user-level Codex marketplace and creates an isolated Python runtime under your Windows profile:

```powershell
git clone https://github.com/akimsullec/codex-telegram-mcp.git
Set-Location codex-telegram-mcp
& .\install.ps1
```

Then run `plugins/telegram-local/connect-telegram.ps1` to sign in locally. If needed, restart Codex and return to the same chat to load the tools. Follow the complete [step-by-step installation guide](docs/INSTALL.md) or [Russian setup guide](docs/INSTALL.ru.md).

No account settings are shipped. Each installation starts without an account, allowed chats or upload directories. Credentials, session and allowlist are stored in Windows user-scoped DPAPI under `%LOCALAPPDATA%\Codex\TelegramLocal\data`; the isolated runtime is stored alongside it. The plugin source and generated personal marketplace live in the user's Codex profile, outside the project. None of these personal files is part of the public repository. Updates are manual and accept only a published GitHub Release containing the versioned ZIP and its SHA-256 checksum. Run `update.ps1 -Version v0.3.0` from the checkout after reviewing that release. Until a Release with both assets exists, the updater refuses to install anything. Release archives and checksums are created by the included GitHub Actions workflow from matching `vX.Y.Z` tags.

## MCP tools

- `status`: inspect local configuration and approved aliases; does not prove live authorization.
- `find_chats`: find contact metadata or resolve an explicit username, without reading messages.
- `allow_chat` / `revoke_chat`: grant or remove access to one exact chat; revocation removes all its aliases.
- `send_text` / `send_file`: send on the owner's instruction, with a UUID request ID.
- `read_new`: read incoming messages from the first full second after the chat was allowed.
- `read_history`: browse incoming and outgoing history in one allowed chat after explicit history consent.
- `set_history_access`: enable history after a separate confirmation in Codex, or disable it. Permission persists until disabled; history remains off by default.
- `search_history`: search text in incoming and outgoing history across all allowed chats, with per-chat message pages and bounded chat pages. It uses Telegram text search, not semantic search.

## Search old messages

Ask Codex: “Find messages about the contract in all approved chats.” If history is disabled, Codex first asks for permission to access incoming and outgoing history in all approved chats until you disable it. Confirm in the chat; no PowerShell command or API credentials are needed. You can later say “Disable access to old history.” Enabling access does not start a search automatically.

Search results include the chat, message ID, date, sender, direction and text. Codex can then browse the selected chat with `read_history`. It must follow continuation pages and report inaccessible chats or incomplete results. Messages are not marked as read and attachments are not downloaded.

## Current limits

- Version 0.3.0; Windows only. This is an independent project, not an official OpenAI or Telegram product.
- No built-in background polling, automatic-reply worker, notifications or automatic attachment downloads. Periodic checks and reply workflows must be configured separately in Codex.
- Maximum outgoing file size: 100 MiB. Maximum text: 4096 UTF-16 units; captions: 1024.
- Repeated reads can return the same messages; this is a date boundary, not an unread-message queue. No Telegram read receipts are sent.
- Private contacts, explicit usernames/links and existing basic groups by ID are supported. Discovering arbitrary private supergroups by display name is not implemented.
- An uncertain send is recorded before network access. Do not automatically resend with a new request ID; check the outcome first. This does not promise universal exactly-once delivery.
- The allowlist restricts this server's tools. A Telegram user session remains a full-account credential; DPAPI does not isolate it from other processes running as the same Windows user.
- When requested, message content is returned to the MCP client and may be processed by its AI provider. Local credential storage does not mean message processing is offline.

## Development and verification

Install `requirements-dev.txt`, then run from `plugins/telegram-local`:

```powershell
python -m unittest discover -p 'test_*.py' -v
python -m coverage run --source=core -m unittest discover -p 'test_*.py'
python -m coverage report --fail-under=80
python -m ruff check .
python -m compileall -q .
```

Tests use temporary/synthetic data and do not send Telegram messages. Coverage scope above is the policy core, not the whole server. Live login and text sending were separately exercised during development; no account identifiers or personal settings are included. Other live flows, including outgoing files and history, have not all been exercised.

Development used selected adaptations of ECC [TDD workflow](https://github.com/affaan-m/ECC/tree/main/skills/tdd-workflow), [security review](https://github.com/affaan-m/ECC/tree/main/skills/security-review) and [verification loop](https://github.com/affaan-m/ECC/tree/main/skills/verification-loop), not the full ECC plugin or automatic hooks. Earlier core code has regression tests; this is not a claim that every line was written test-first.

## References

- [Telegram API application registration](https://core.telegram.org/api/obtaining_api_id)
- [Telegram API terms](https://core.telegram.org/api/terms)
- [Codex MCP configuration](https://developers.openai.com/codex/mcp)
- [Telethon documentation](https://docs.telethon.dev/)

## License

MIT. See [LICENSE](LICENSE). Third-party dependencies retain their own licenses.
