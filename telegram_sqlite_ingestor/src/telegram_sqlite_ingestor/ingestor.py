"""Telegram -> SQLite ingestion runtime."""

from __future__ import annotations

import getpass
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .normalizers import (
    build_chat_row,
    build_media_payload,
    build_message_row,
    build_poll_payload,
    build_topic_row,
    build_user_row,
    extract_links,
    resolve_media_kind,
    resolve_topic_id,
    resolve_topic_title,
)
from .storage import SQLiteStore


@dataclass(slots=True)
class IngestConfig:
    api_id: int
    api_hash: str
    phone: str
    sqlite_path: str
    session_path: str
    chats: tuple[str, ...] = field(default_factory=tuple)
    message_limit: int | None = None
    max_dialogs: int | None = None
    commit_interval: int = 500


class TelegramSQLiteIngestor:
    def __init__(self, config: IngestConfig, store: SQLiteStore) -> None:
        self.config = config
        self.store = store
        self._sender_cache: dict[int, Any] = {}

    async def run(self) -> dict[str, int]:
        from telethon import TelegramClient

        self.store.init_schema()
        run_id = self.store.start_run(self.config.phone)
        dialogs_scanned = 0
        dialogs_ingested = 0
        messages_ingested = 0

        session_path = Path(self.config.session_path)
        session_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            async with TelegramClient(str(session_path), self.config.api_id, self.config.api_hash) as client:
                await client.start(
                    phone=lambda: self.config.phone,
                    code_callback=self._code_callback,
                    password=self._password_callback,
                )

                filters = tuple(self._normalize_chat_filter(item) for item in self.config.chats if item.strip())

                async for dialog in client.iter_dialogs(ignore_migrated=True):
                    dialogs_scanned += 1
                    if self.config.max_dialogs and dialogs_scanned > self.config.max_dialogs:
                        break

                    if not self._is_group_like_dialog(dialog):
                        continue
                    if not self._dialog_matches_filter(dialog, filters):
                        continue

                    chat_row = build_chat_row(dialog)
                    self.store.upsert_chat(chat_row)
                    dialogs_ingested += 1
                    chat_messages_ingested = 0

                    print(f"[sync] chat={chat_row['title']} id={chat_row['chat_id']}")

                    async for message in client.iter_messages(dialog.entity, limit=self.config.message_limit):
                        ingested = await self._ingest_single_message(client=client, chat_id=int(chat_row["chat_id"]), message=message)
                        if not ingested:
                            continue
                        chat_messages_ingested += 1
                        messages_ingested += 1

                        if messages_ingested % self.config.commit_interval == 0:
                            self.store.commit()

                    self.store.record_run_chat(run_id, int(chat_row["chat_id"]), chat_messages_ingested)
                    self.store.commit()

            self.store.finish_run(
                run_id,
                status="success",
                dialogs_scanned=dialogs_scanned,
                dialogs_ingested=dialogs_ingested,
                messages_ingested=messages_ingested,
            )
            self.store.commit()
            return {
                "dialogs_scanned": dialogs_scanned,
                "dialogs_ingested": dialogs_ingested,
                "messages_ingested": messages_ingested,
            }
        except Exception as exc:
            self.store.finish_run(
                run_id,
                status="failed",
                dialogs_scanned=dialogs_scanned,
                dialogs_ingested=dialogs_ingested,
                messages_ingested=messages_ingested,
                error=f"{type(exc).__name__}: {exc}",
            )
            self.store.commit()
            raise

    async def _ingest_single_message(self, *, client: Any, chat_id: int, message: Any) -> bool:
        media_kind = resolve_media_kind(message)
        topic_id = resolve_topic_id(message)
        message_row = build_message_row(
            chat_id=chat_id,
            message=message,
            media_kind=media_kind,
            topic_id=topic_id,
        )
        if not message_row:
            return False

        sender_id = message_row.get("sender_user_id")
        if isinstance(sender_id, int):
            sender = await self._resolve_sender(client=client, message=message, sender_id=sender_id)
            user_row = build_user_row(sender)
            if user_row:
                self.store.upsert_user(user_row)

        if topic_id is not None:
            topic_row = build_topic_row(
                chat_id=chat_id,
                topic_id=topic_id,
                message_row=message_row,
                topic_title=resolve_topic_title(message),
                topic_action=getattr(message, "action", None),
            )
            self.store.upsert_topic(topic_row)

        self.store.upsert_message(message_row)

        links = extract_links(message_row.get("text"), getattr(message, "entities", None))
        self.store.replace_message_links(chat_id=chat_id, message_id=int(message_row["message_id"]), links=links)

        media_payload = build_media_payload(message, media_kind)
        if media_payload:
            self.store.upsert_media(chat_id=chat_id, message_id=int(message_row["message_id"]), media=media_payload)

        poll_payload = build_poll_payload(message)
        if poll_payload:
            self.store.upsert_poll(chat_id=chat_id, message_id=int(message_row["message_id"]), poll=poll_payload)

        return True

    async def _resolve_sender(self, *, client: Any, message: Any, sender_id: int) -> Any:
        if sender_id in self._sender_cache:
            return self._sender_cache[sender_id]

        sender = getattr(message, "sender", None)
        get_sender = getattr(message, "get_sender", None)
        if sender is None and callable(get_sender):
            try:
                sender = await get_sender()
            except Exception:
                sender = None

        if sender is None:
            try:
                sender = await client.get_entity(sender_id)
            except Exception:
                sender = None

        self._sender_cache[sender_id] = sender
        return sender

    def _dialog_matches_filter(self, dialog: Any, filters: tuple[str, ...]) -> bool:
        if not filters:
            return True

        entity = getattr(dialog, "entity", None)
        title = ((getattr(dialog, "name", None) or getattr(entity, "title", None) or "")).strip().lower()
        username = (getattr(entity, "username", None) or "").strip().lower()
        dialog_id = str(getattr(dialog, "id", "")).strip().lower()
        entity_id = str(getattr(entity, "id", "")).strip().lower() if entity is not None else ""

        exact_tokens = {token for token in (dialog_id, entity_id) if token}
        if username:
            exact_tokens.add(username)
            exact_tokens.add(f"@{username}")
            exact_tokens.add(f"https://t.me/{username}")

        for chat_filter in filters:
            if chat_filter in exact_tokens:
                return True
            if title and chat_filter in title:
                return True

        return False

    @staticmethod
    def _is_group_like_dialog(dialog: Any) -> bool:
        if bool(getattr(dialog, "is_group", False)):
            return True

        entity = getattr(dialog, "entity", None)
        if entity is None:
            return False
        return bool(getattr(entity, "megagroup", False) or getattr(entity, "forum", False))

    @staticmethod
    def _normalize_chat_filter(chat_filter: str) -> str:
        normalized = chat_filter.strip().lower()
        if normalized.startswith("https://t.me/"):
            normalized = normalized.replace("https://t.me/", "", 1)
        return normalized

    @staticmethod
    def _code_callback() -> str:
        return input("Telegram OTP code: ").strip()

    @staticmethod
    def _password_callback() -> str:
        return getpass.getpass("Telegram 2FA password (leave empty if none): ").strip()
