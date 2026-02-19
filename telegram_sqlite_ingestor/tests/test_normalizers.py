from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from telegram_sqlite_ingestor.normalizers import (
    build_media_payload,
    build_message_row,
    build_poll_payload,
    detect_question,
    extract_links,
    resolve_media_kind,
    resolve_topic_id,
)


class MessageEntityTextUrl:
    def __init__(self, url: str) -> None:
        self.url = url


class MessageEntityUrl:
    def __init__(self, offset: int, length: int) -> None:
        self.offset = offset
        self.length = length


class DocumentAttributeFilename:
    def __init__(self, file_name: str) -> None:
        self.file_name = file_name


class DocumentAttributeVideo:
    def __init__(self, duration: int, w: int, h: int, supports_streaming: bool) -> None:
        self.duration = duration
        self.w = w
        self.h = h
        self.supports_streaming = supports_streaming


class MessageMediaPoll:
    def __init__(self, poll: object, results: object) -> None:
        self.poll = poll
        self.results = results

    def to_dict(self) -> dict[str, object]:
        return {"poll": True}


class NormalizersTest(unittest.TestCase):
    def test_extract_links_from_entities_and_text(self) -> None:
        text = "Read https://example.org/docs and ping me."
        entity = MessageEntityTextUrl("https://t.me/public_group")
        links = extract_links(text, [entity])
        self.assertEqual(
            links,
            [("https://t.me/public_group", "entity"), ("https://example.org/docs", "regex")],
        )

    def test_detect_question_marks(self) -> None:
        self.assertTrue(detect_question("can we ship now?", None))
        self.assertTrue(detect_question("این آماده است؟", None))
        self.assertFalse(detect_question("ready for release", None))
        self.assertTrue(detect_question("poll content", "poll"))

    def test_topic_resolution(self) -> None:
        reply = SimpleNamespace(reply_to_top_id=190)
        message = SimpleNamespace(reply_to=reply, action=None)
        self.assertEqual(resolve_topic_id(message), 190)

    def test_media_payload_from_document(self) -> None:
        document = SimpleNamespace(
            mime_type="video/mp4",
            size=4096,
            attributes=[
                DocumentAttributeFilename("sample.mp4"),
                DocumentAttributeVideo(duration=22, w=1920, h=1080, supports_streaming=True),
            ],
            to_dict=lambda: {"id": 1},
        )
        message = SimpleNamespace(
            poll=None,
            video=object(),
            photo=None,
            voice=None,
            audio=None,
            document=document,
            sticker=None,
            web_preview=False,
            contact=None,
            geo=None,
            media=None,
        )

        self.assertEqual(resolve_media_kind(message), "video")
        payload = build_media_payload(message, "video")
        self.assertIsNotNone(payload)
        assert payload is not None
        self.assertEqual(payload["file_name"], "sample.mp4")
        self.assertEqual(payload["duration_seconds"], 22)
        self.assertEqual(payload["width"], 1920)
        self.assertEqual(payload["height"], 1080)

    def test_poll_payload(self) -> None:
        answers = [
            SimpleNamespace(text="Yes", option=b"a"),
            SimpleNamespace(text="No", option=b"b"),
        ]
        poll = SimpleNamespace(
            question="Deploy?",
            answers=answers,
            multiple_choice=False,
            quiz=False,
            closed=False,
        )
        results = SimpleNamespace(
            total_voters=3,
            results=[
                SimpleNamespace(option=b"a", voters=2),
                SimpleNamespace(option=b"b", voters=1),
            ],
        )
        media = MessageMediaPoll(poll=poll, results=results)
        message = SimpleNamespace(media=media)
        payload = build_poll_payload(message)
        self.assertIsNotNone(payload)
        assert payload is not None
        self.assertEqual(payload["question"], "Deploy?")
        self.assertEqual(payload["total_voters"], 3)
        self.assertEqual(payload["answers"][0]["voters"], 2)

    def test_build_message_row(self) -> None:
        message = SimpleNamespace(
            id=99,
            date=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
            edit_date=None,
            message="Where is the design doc?",
            text=None,
            reply_to=SimpleNamespace(reply_to_msg_id=70),
            is_reply=True,
            views=10,
            forwards=1,
            sender_id=501,
            to_dict=lambda: {"id": 99},
        )
        row = build_message_row(chat_id=7, message=message, media_kind=None, topic_id=None)
        self.assertIsNotNone(row)
        assert row is not None
        self.assertEqual(row["chat_id"], 7)
        self.assertEqual(row["message_id"], 99)
        self.assertTrue(row["is_reply"])
        self.assertTrue(row["is_question"])


if __name__ == "__main__":
    unittest.main()
