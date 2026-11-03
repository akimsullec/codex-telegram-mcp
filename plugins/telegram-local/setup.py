"""Interactive owner-only setup. No credentials accepted as command arguments."""

import argparse
import asyncio
import getpass
import json
import subprocess
import sys
from pathlib import Path

from onboarding import AUTH_INSTRUCTIONS
from runtime_paths import runtime_dir, user_data_dir
from vault import Vault

ROOT = Path(__file__).resolve().parent


async def login(vault):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise RuntimeError(
            "Откройте отдельный интерактивный PowerShell для входа; ввод через Codex запрещён."
        )
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    from transport import client_options

    with vault.locked():
        state = vault.load()
        print("API ID и API hash: https://my.telegram.org → API development tools")
        raw_api_id = getpass.getpass("API ID (скрытый ввод): ").strip()
        if (
            not raw_api_id.isascii()
            or not raw_api_id.isdecimal()
            or len(raw_api_id) > 12
        ):
            raise ValueError("Некорректный API ID.")
        api_id = int(raw_api_id)
        api_hash = getpass.getpass("API hash (скрытый ввод): ").strip()
        if (
            api_id <= 0
            or len(api_hash) != 32
            or any(c not in "0123456789abcdefABCDEF" for c in api_hash)
        ):
            raise ValueError("Некорректные API ID / API hash.")
        client = TelegramClient(
            StringSession(state.get("session") or ""),
            api_id,
            api_hash,
            **client_options(),
        )
        try:
            await client.start(
                phone=lambda: input("Ваш номер Telegram с кодом страны: ").strip(),
                code_callback=lambda: getpass.getpass("Код Telegram (скрытый ввод): "),
                password=lambda: getpass.getpass("Пароль 2FA (скрытый ввод): "),
            )
            # Refuse bot sessions: this integration sends as the account owner.
            if (await client.get_me()).bot:
                raise ValueError("Требуется личный аккаунт, а не бот.")
            state["credentials"] = {"api_id": api_id, "api_hash": api_hash}
            state["session"] = client.session.save()
            vault.save(state)
            print(
                "Сессия сохранена через Windows DPAPI. Чаты пока не разрешены автоматически."
            )
        finally:
            await client.disconnect()


def install_runtime():
    if sys.platform != "win32":
        raise RuntimeError(
            "Telegram Local runtime setup currently supports Windows only."
        )
    target = runtime_dir()
    target.parent.mkdir(parents=True, exist_ok=True)
    if not (target / "Scripts" / "python.exe").is_file():
        subprocess.run([sys.executable, "-m", "venv", str(target)], check=True)
    python = target / "Scripts" / "python.exe"
    subprocess.run(
        [str(python), "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")],
        check=True,
    )
    print(f"Локальная среда установлена: {target}")


def configure_manifest(plugin_root):
    """Use the provisioned per-user runtime directly in the installed plugin."""
    root = Path(plugin_root).resolve()
    if not (root / ".codex-plugin" / "plugin.json").is_file():
        raise ValueError(
            "Указанный каталог не содержит Telegram Local plugin manifest."
        )
    python = runtime_dir() / "Scripts" / "python.exe"
    if not python.is_file():
        raise RuntimeError("Сначала установите локальную среду Python.")
    manifest = {
        "mcpServers": {
            "telegram-local": {
                "command": str(python),
                # Codex can pass ${PLUGIN_ROOT} literally. Generate a per-user
                # path after installation instead of relying on substitution.
                "args": [str(root / "server.py")],
                "env": {"PYTHONIOENCODING": "utf-8"},
            }
        }
    }
    (root / ".mcp.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description="Локальная настройка Telegram Local")
    parser.add_argument(
        "command",
        choices=[
            "install-runtime",
            "onboarding",
            "configure-manifest",
            "login",
            "file-root",
            "history-on",
            "history-off",
        ],
    )
    parser.add_argument("path", nargs="?")
    args = parser.parse_args()
    if args.command == "onboarding":
        print(AUTH_INSTRUCTIONS)
        return
    if args.command == "install-runtime":
        install_runtime()
        return
    if args.command == "configure-manifest":
        if not args.path:
            parser.error("configure-manifest требует путь установленного плагина")
        configure_manifest(args.path)
        return
    vault = Vault(user_data_dir())
    if args.command == "login":
        asyncio.run(login(vault))
    else:
        with vault.locked():
            state = vault.load()
            if args.command == "file-root":
                if not args.path:
                    parser.error(
                        "file-root требует абсолютную папку для исходящих файлов"
                    )
                path = Path(args.path)
                if not path.is_absolute() or not path.is_dir():
                    raise ValueError("Укажите существующую абсолютную папку.")
                resolved = path.resolve()
                if resolved == vault.directory or vault.directory in resolved.parents:
                    raise ValueError(
                        "Папка сессии не может быть папкой исходящих файлов."
                    )
                if str(resolved) not in state["file_roots"]:
                    state["file_roots"].append(str(resolved))
            else:
                enabled = args.command == "history-on"
                if (
                    enabled
                    and input(
                        "Разрешить старую историю разрешённых чатов, включая входящие и исходящие, до отключения? Введите ДА: "
                    )
                    != "ДА"
                ):
                    print("Настройка не изменена.")
                    return
                state["history_enabled"] = enabled
            vault.save(state)
            print("Настройка сохранена.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError) as error:
        print(f"Настройка не завершена: {error}", file=sys.stderr)
        sys.exit(1)
