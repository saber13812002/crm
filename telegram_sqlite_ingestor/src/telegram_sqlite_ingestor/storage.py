"""SQLite persistence layer for Telegram ingestion."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .schema import SCHEMA_SQL


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SQLiteStore:
    """Thin wrapper around sqlite3 with explicit upsert methods."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.conn.execute("PRAGMA journal_mode = WAL;")
        self.conn.execute("PRAGMA synchronous = NORMAL;")

    def init_schema(self) -> None:
        self.conn.executescript(SCHEMA_SQL)
        self.conn.commit()

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def start_run(self, account_phone: str) -> int:
        cursor = self.conn.execute(
            """
            INSERT INTO ingest_runs (
                started_at,
                account_phone,
                status
            ) VALUES (?, ?, ?)
            """,
            (utc_now_iso(), account_phone, "running"),
        )
        return int(cursor.lastrowid)

    def finish_run(
        self,
        run_id: int,
        *,
        status: str,
        dialogs_scanned: int,
        dialogs_ingested: int,
        messages_ingested: int,
        error: str | None = None,
    ) -> None:
        self.conn.execute(
            """
            UPDATE ingest_runs
            SET
                finished_at = ?,
                dialogs_scanned = ?,
                dialogs_ingested = ?,
                messages_ingested = ?,
                status = ?,
                error = ?
            WHERE run_id = ?
            """,
            (
                utc_now_iso(),
                dialogs_scanned,
                dialogs_ingested,
                messages_ingested,
                status,
                error,
                run_id,
            ),
        )

    def record_run_chat(self, run_id: int, chat_id: int, messages_ingested: int) -> None:
        self.conn.execute(
            """
            INSERT INTO ingest_run_chats (run_id, chat_id, messages_ingested)
            VALUES (?, ?, ?)
            ON CONFLICT(run_id, chat_id) DO UPDATE SET
                messages_ingested = excluded.messages_ingested
            """,
            (run_id, chat_id, messages_ingested),
        )

    def upsert_chat(self, chat: Mapping[str, Any]) -> None:
        now = utc_now_iso()
        self.conn.execute(
            """
            INSERT INTO chats (
                chat_id,
                title,
                username,
                public_url,
                chat_type,
                is_forum,
                members_count,
                raw_json,
                first_seen_at,
                updated_at
            ) VALUES (
                :chat_id,
                :title,
                :username,
                :public_url,
                :chat_type,
                :is_forum,
                :members_count,
                :raw_json,
                :first_seen_at,
                :updated_at
            )
            ON CONFLICT(chat_id) DO UPDATE SET
                title = excluded.title,
                username = excluded.username,
                public_url = excluded.public_url,
                chat_type = excluded.chat_type,
                is_forum = excluded.is_forum,
                members_count = excluded.members_count,
                raw_json = excluded.raw_json,
                updated_at = excluded.updated_at
            """,
            {
                "chat_id": chat["chat_id"],
                "title": chat["title"],
                "username": chat.get("username"),
                "public_url": chat.get("public_url"),
                "chat_type": chat["chat_type"],
                "is_forum": int(bool(chat.get("is_forum"))),
                "members_count": chat.get("members_count"),
                "raw_json": chat.get("raw_json"),
                "first_seen_at": now,
                "updated_at": now,
            },
        )

    def upsert_user(self, user: Mapping[str, Any]) -> None:
        now = utc_now_iso()
        self.conn.execute(
            """
            INSERT INTO users (
                user_id,
                username,
                first_name,
                last_name,
                phone,
                is_bot,
                is_deleted,
                raw_json,
                first_seen_at,
                updated_at
            ) VALUES (
                :user_id,
                :username,
                :first_name,
                :last_name,
                :phone,
                :is_bot,
                :is_deleted,
                :raw_json,
                :first_seen_at,
                :updated_at
            )
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_name = excluded.last_name,
                phone = excluded.phone,
                is_bot = excluded.is_bot,
                is_deleted = excluded.is_deleted,
                raw_json = excluded.raw_json,
                updated_at = excluded.updated_at
            """,
            {
                "user_id": user["user_id"],
                "username": user.get("username"),
                "first_name": user.get("first_name"),
                "last_name": user.get("last_name"),
                "phone": user.get("phone"),
                "is_bot": int(bool(user.get("is_bot"))),
                "is_deleted": int(bool(user.get("is_deleted"))),
                "raw_json": user.get("raw_json"),
                "first_seen_at": now,
                "updated_at": now,
            },
        )

    def upsert_topic(self, topic: Mapping[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO topics (
                chat_id,
                topic_id,
                title,
                created_by_user_id,
                created_at,
                last_message_id,
                last_message_at,
                raw_json
            ) VALUES (
                :chat_id,
                :topic_id,
                :title,
                :created_by_user_id,
                :created_at,
                :last_message_id,
                :last_message_at,
                :raw_json
            )
            ON CONFLICT(chat_id, topic_id) DO UPDATE SET
                title = COALESCE(excluded.title, topics.title),
                created_by_user_id = COALESCE(topics.created_by_user_id, excluded.created_by_user_id),
                created_at = COALESCE(topics.created_at, excluded.created_at),
                last_message_id = COALESCE(excluded.last_message_id, topics.last_message_id),
                last_message_at = COALESCE(excluded.last_message_at, topics.last_message_at),
                raw_json = COALESCE(excluded.raw_json, topics.raw_json)
            """,
            {
                "chat_id": topic["chat_id"],
                "topic_id": topic["topic_id"],
                "title": topic.get("title"),
                "created_by_user_id": topic.get("created_by_user_id"),
                "created_at": topic.get("created_at"),
                "last_message_id": topic.get("last_message_id"),
                "last_message_at": topic.get("last_message_at"),
                "raw_json": topic.get("raw_json"),
            },
        )

    def upsert_message(self, message: Mapping[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO messages (
                chat_id,
                message_id,
                topic_id,
                sender_user_id,
                sent_at,
                edited_at,
                text,
                is_reply,
                reply_to_message_id,
                views,
                forwards,
                is_question,
                has_media,
                media_kind,
                raw_json
            ) VALUES (
                :chat_id,
                :message_id,
                :topic_id,
                :sender_user_id,
                :sent_at,
                :edited_at,
                :text,
                :is_reply,
                :reply_to_message_id,
                :views,
                :forwards,
                :is_question,
                :has_media,
                :media_kind,
                :raw_json
            )
            ON CONFLICT(chat_id, message_id) DO UPDATE SET
                topic_id = excluded.topic_id,
                sender_user_id = excluded.sender_user_id,
                sent_at = excluded.sent_at,
                edited_at = excluded.edited_at,
                text = excluded.text,
                is_reply = excluded.is_reply,
                reply_to_message_id = excluded.reply_to_message_id,
                views = excluded.views,
                forwards = excluded.forwards,
                is_question = excluded.is_question,
                has_media = excluded.has_media,
                media_kind = excluded.media_kind,
                raw_json = excluded.raw_json
            """,
            {
                "chat_id": message["chat_id"],
                "message_id": message["message_id"],
                "topic_id": message.get("topic_id"),
                "sender_user_id": message.get("sender_user_id"),
                "sent_at": message["sent_at"],
                "edited_at": message.get("edited_at"),
                "text": message.get("text"),
                "is_reply": int(bool(message.get("is_reply"))),
                "reply_to_message_id": message.get("reply_to_message_id"),
                "views": message.get("views"),
                "forwards": message.get("forwards"),
                "is_question": int(bool(message.get("is_question"))),
                "has_media": int(bool(message.get("has_media"))),
                "media_kind": message.get("media_kind"),
                "raw_json": message.get("raw_json"),
            },
        )

    def replace_message_links(
        self,
        *,
        chat_id: int,
        message_id: int,
        links: Sequence[tuple[str, str]],
    ) -> None:
        self.conn.execute(
            "DELETE FROM message_links WHERE chat_id = ? AND message_id = ?",
            (chat_id, message_id),
        )
        if not links:
            return

        self.conn.executemany(
            """
            INSERT INTO message_links (chat_id, message_id, url, source)
            VALUES (?, ?, ?, ?)
            """,
            [(chat_id, message_id, url, source) for url, source in links],
        )

    def upsert_media(self, *, chat_id: int, message_id: int, media: Mapping[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO media (
                chat_id,
                message_id,
                media_kind,
                mime_type,
                file_name,
                file_size,
                duration_seconds,
                width,
                height,
                supports_streaming,
                raw_json
            ) VALUES (
                :chat_id,
                :message_id,
                :media_kind,
                :mime_type,
                :file_name,
                :file_size,
                :duration_seconds,
                :width,
                :height,
                :supports_streaming,
                :raw_json
            )
            ON CONFLICT(chat_id, message_id) DO UPDATE SET
                media_kind = excluded.media_kind,
                mime_type = excluded.mime_type,
                file_name = excluded.file_name,
                file_size = excluded.file_size,
                duration_seconds = excluded.duration_seconds,
                width = excluded.width,
                height = excluded.height,
                supports_streaming = excluded.supports_streaming,
                raw_json = excluded.raw_json
            """,
            {
                "chat_id": chat_id,
                "message_id": message_id,
                "media_kind": media["media_kind"],
                "mime_type": media.get("mime_type"),
                "file_name": media.get("file_name"),
                "file_size": media.get("file_size"),
                "duration_seconds": media.get("duration_seconds"),
                "width": media.get("width"),
                "height": media.get("height"),
                "supports_streaming": int(bool(media.get("supports_streaming"))),
                "raw_json": media.get("raw_json"),
            },
        )

    def upsert_poll(self, *, chat_id: int, message_id: int, poll: Mapping[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO polls (
                chat_id,
                message_id,
                question,
                total_voters,
                allows_multiple_answers,
                is_quiz,
                is_closed,
                raw_json
            ) VALUES (
                :chat_id,
                :message_id,
                :question,
                :total_voters,
                :allows_multiple_answers,
                :is_quiz,
                :is_closed,
                :raw_json
            )
            ON CONFLICT(chat_id, message_id) DO UPDATE SET
                question = excluded.question,
                total_voters = excluded.total_voters,
                allows_multiple_answers = excluded.allows_multiple_answers,
                is_quiz = excluded.is_quiz,
                is_closed = excluded.is_closed,
                raw_json = excluded.raw_json
            """,
            {
                "chat_id": chat_id,
                "message_id": message_id,
                "question": poll.get("question"),
                "total_voters": poll.get("total_voters"),
                "allows_multiple_answers": int(bool(poll.get("allows_multiple_answers"))),
                "is_quiz": int(bool(poll.get("is_quiz"))),
                "is_closed": int(bool(poll.get("is_closed"))),
                "raw_json": poll.get("raw_json"),
            },
        )

        self.conn.execute(
            "DELETE FROM poll_answers WHERE chat_id = ? AND message_id = ?",
            (chat_id, message_id),
        )

        answers: Iterable[Mapping[str, Any]] = poll.get("answers", [])
        self.conn.executemany(
            """
            INSERT INTO poll_answers (
                chat_id,
                message_id,
                option_index,
                answer,
                voters
            ) VALUES (?, ?, ?, ?, ?)
            """,
            [
                (
                    chat_id,
                    message_id,
                    answer["option_index"],
                    answer["answer"],
                    answer.get("voters"),
                )
                for answer in answers
            ],
        )

    def table_count(self, table_name: str) -> int:
        cursor = self.conn.execute(f"SELECT COUNT(*) FROM {table_name}")
        row = cursor.fetchone()
        return int(row[0] if row else 0)
