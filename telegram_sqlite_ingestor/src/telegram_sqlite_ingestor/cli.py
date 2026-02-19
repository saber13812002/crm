"""CLI entrypoint for Telegram SQLite ingestion."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

from .ingestor import IngestConfig, TelegramSQLiteIngestor
from .storage import SQLiteStore


def _env_first(names: tuple[str, ...]) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


def _env_int(names: tuple[str, ...]) -> int | None:
    raw = _env_first(names)
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="telegram-sqlite-sync",
        description="Ingest Telegram group/forum messages into SQLite.",
    )
    parser.add_argument("--api-id", type=int, default=_env_int(("TG_API_ID", "TELEGRAM_API_ID")))
    parser.add_argument("--api-hash", default=_env_first(("TG_API_HASH", "TELEGRAM_API_HASH")))
    parser.add_argument("--phone", default=_env_first(("TG_PHONE", "TELEGRAM_PHONE")))
    parser.add_argument(
        "--sqlite-path",
        default="storage/telegram_archive.sqlite3",
        help="SQLite output path.",
    )
    parser.add_argument(
        "--session-path",
        default="telegram_sqlite_ingestor/.sessions/user.session",
        help="Telethon session file path.",
    )
    parser.add_argument(
        "--chat",
        action="append",
        default=[],
        help="Optional chat filter (id, username, title fragment, or https://t.me/... ). Repeatable.",
    )
    parser.add_argument(
        "--message-limit",
        type=int,
        default=None,
        help="Per-chat message limit. Omit for full history.",
    )
    parser.add_argument(
        "--max-dialogs",
        type=int,
        default=None,
        help="Limit the number of dialogs scanned (for smoke tests).",
    )
    parser.add_argument(
        "--commit-interval",
        type=int,
        default=500,
        help="Commit transaction every N messages.",
    )
    return parser


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.api_id is None:
        parser.error("--api-id is required (or TG_API_ID env var).")
    if args.api_hash is None:
        parser.error("--api-hash is required (or TG_API_HASH env var).")
    if args.phone is None:
        parser.error("--phone is required (or TG_PHONE env var).")
    if args.message_limit is not None and args.message_limit <= 0:
        parser.error("--message-limit must be > 0.")
    if args.max_dialogs is not None and args.max_dialogs <= 0:
        parser.error("--max-dialogs must be > 0.")
    if args.commit_interval <= 0:
        parser.error("--commit-interval must be > 0.")

    return args


async def _run_async(args: argparse.Namespace) -> dict[str, int]:
    store = SQLiteStore(args.sqlite_path)
    ingestor = TelegramSQLiteIngestor(
        IngestConfig(
            api_id=args.api_id,
            api_hash=args.api_hash,
            phone=args.phone,
            sqlite_path=args.sqlite_path,
            session_path=args.session_path,
            chats=tuple(args.chat),
            message_limit=args.message_limit,
            max_dialogs=args.max_dialogs,
            commit_interval=args.commit_interval,
        ),
        store,
    )

    try:
        return await ingestor.run()
    finally:
        store.close()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    summary = asyncio.run(_run_async(args))
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
