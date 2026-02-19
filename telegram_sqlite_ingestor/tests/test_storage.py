from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from telegram_sqlite_ingestor.storage import SQLiteStore


class SQLiteStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "archive.sqlite3"
        self.store = SQLiteStore(self.db_path)
        self.store.init_schema()

    def tearDown(self) -> None:
        self.store.close()
        self.tmp_dir.cleanup()

    def test_end_to_end_upserts(self) -> None:
        run_id = self.store.start_run("+989121234567")

        self.store.upsert_chat(
            {
                "chat_id": 1001,
                "title": "Architecture Group",
                "username": "arch_group",
                "public_url": "https://t.me/arch_group",
                "chat_type": "supergroup",
                "is_forum": False,
                "members_count": 450,
                "raw_json": "{}",
            }
        )
        self.store.upsert_user(
            {
                "user_id": 2002,
                "username": "dev_lead",
                "first_name": "Dev",
                "last_name": "Lead",
                "phone": None,
                "is_bot": False,
                "is_deleted": False,
                "raw_json": "{}",
            }
        )
        self.store.upsert_topic(
            {
                "chat_id": 1001,
                "topic_id": 3003,
                "title": "Queue Design",
                "created_by_user_id": 2002,
                "created_at": "2026-01-01T00:00:00+00:00",
                "last_message_id": 4004,
                "last_message_at": "2026-01-01T00:10:00+00:00",
                "raw_json": "{}",
            }
        )
        self.store.upsert_message(
            {
                "chat_id": 1001,
                "message_id": 4004,
                "topic_id": 3003,
                "sender_user_id": 2002,
                "sent_at": "2026-01-01T00:10:00+00:00",
                "edited_at": None,
                "text": "What is our retry policy?",
                "is_reply": False,
                "reply_to_message_id": None,
                "views": 10,
                "forwards": 0,
                "is_question": True,
                "has_media": True,
                "media_kind": "video",
                "raw_json": "{}",
            }
        )
        self.store.replace_message_links(
            chat_id=1001,
            message_id=4004,
            links=[("https://example.com", "regex")],
        )
        self.store.upsert_media(
            chat_id=1001,
            message_id=4004,
            media={
                "media_kind": "video",
                "mime_type": "video/mp4",
                "file_name": "demo.mp4",
                "file_size": 1024,
                "duration_seconds": 17,
                "width": 1280,
                "height": 720,
                "supports_streaming": True,
                "raw_json": "{}",
            },
        )
        self.store.upsert_message(
            {
                "chat_id": 1001,
                "message_id": 5005,
                "topic_id": 3003,
                "sender_user_id": 2002,
                "sent_at": "2026-01-01T00:12:00+00:00",
                "edited_at": None,
                "text": "Deploy now?",
                "is_reply": False,
                "reply_to_message_id": None,
                "views": 10,
                "forwards": 0,
                "is_question": True,
                "has_media": True,
                "media_kind": "poll",
                "raw_json": "{}",
            }
        )
        self.store.upsert_poll(
            chat_id=1001,
            message_id=5005,
            poll={
                "question": "Deploy now?",
                "total_voters": 8,
                "allows_multiple_answers": False,
                "is_quiz": False,
                "is_closed": False,
                "raw_json": "{}",
                "answers": [
                    {"option_index": 0, "answer": "Yes", "voters": 6},
                    {"option_index": 1, "answer": "No", "voters": 2},
                ],
            },
        )
        self.store.record_run_chat(run_id, 1001, 2)
        self.store.finish_run(
            run_id,
            status="success",
            dialogs_scanned=1,
            dialogs_ingested=1,
            messages_ingested=2,
        )
        self.store.commit()

        self.assertEqual(self.store.table_count("chats"), 1)
        self.assertEqual(self.store.table_count("users"), 1)
        self.assertEqual(self.store.table_count("topics"), 1)
        self.assertEqual(self.store.table_count("messages"), 2)
        self.assertEqual(self.store.table_count("message_links"), 1)
        self.assertEqual(self.store.table_count("media"), 1)
        self.assertEqual(self.store.table_count("polls"), 1)
        self.assertEqual(self.store.table_count("poll_answers"), 2)
        self.assertEqual(self.store.table_count("ingest_runs"), 1)
        self.assertEqual(self.store.table_count("ingest_run_chats"), 1)

    def test_replace_message_links_overwrites_old_rows(self) -> None:
        self.store.upsert_chat(
            {
                "chat_id": 11,
                "title": "Chat",
                "username": None,
                "public_url": None,
                "chat_type": "group",
                "is_forum": False,
                "members_count": None,
                "raw_json": "{}",
            }
        )
        self.store.upsert_message(
            {
                "chat_id": 11,
                "message_id": 12,
                "topic_id": None,
                "sender_user_id": None,
                "sent_at": "2026-01-01T00:00:00+00:00",
                "edited_at": None,
                "text": "Link",
                "is_reply": False,
                "reply_to_message_id": None,
                "views": None,
                "forwards": None,
                "is_question": False,
                "has_media": False,
                "media_kind": None,
                "raw_json": "{}",
            }
        )
        self.store.replace_message_links(chat_id=11, message_id=12, links=[("https://a.com", "regex")])
        self.store.replace_message_links(chat_id=11, message_id=12, links=[("https://b.com", "regex")])
        self.store.commit()

        rows = self.store.conn.execute(
            "SELECT url FROM message_links WHERE chat_id = ? AND message_id = ?",
            (11, 12),
        ).fetchall()
        self.assertEqual(rows, [("https://b.com",)])


if __name__ == "__main__":
    unittest.main()
