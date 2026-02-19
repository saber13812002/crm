"""Normalization helpers from Telegram objects to SQLite-ready rows."""

from __future__ import annotations

import base64
import json
import re
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

URL_RE = re.compile(r"https?://[^\s<>\]\)]+")


def _json_default(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    if isinstance(value, bytearray):
        return base64.b64encode(bytes(value)).decode("ascii")
    if hasattr(value, "to_dict"):
        return value.to_dict()
    return str(value)


def safe_to_json(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, default=_json_default, ensure_ascii=False, separators=(",", ":"))


def to_iso8601(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(timezone.utc).isoformat()


def extract_links(text: str | None, entities: Sequence[Any] | None) -> list[tuple[str, str]]:
    ordered_links: list[tuple[str, str]] = []
    seen: set[str] = set()
    content = text or ""

    def add_link(url: str | None, source: str) -> None:
        if not url:
            return
        candidate = url.strip().strip("()[]<>.,")
        if not candidate or candidate in seen:
            return
        seen.add(candidate)
        ordered_links.append((candidate, source))

    for entity in entities or []:
        entity_name = entity.__class__.__name__
        if entity_name == "MessageEntityTextUrl":
            add_link(getattr(entity, "url", None), "entity")
            continue

        if entity_name == "MessageEntityUrl":
            offset = int(getattr(entity, "offset", 0))
            length = int(getattr(entity, "length", 0))
            if length > 0 and 0 <= offset < len(content):
                add_link(content[offset : offset + length], "entity")

    for match in URL_RE.findall(content):
        add_link(match, "regex")

    return ordered_links


def detect_question(text: str | None, media_kind: str | None) -> bool:
    if media_kind == "poll":
        return True

    if not text:
        return False

    return ("?" in text) or ("؟" in text)


def resolve_topic_id(message: Any) -> int | None:
    reply_to = getattr(message, "reply_to", None)
    if reply_to is not None:
        top_id = getattr(reply_to, "reply_to_top_id", None)
        if top_id is not None:
            return int(top_id)

    action = getattr(message, "action", None)
    if action is not None and action.__class__.__name__ == "MessageActionTopicCreate":
        message_id = getattr(message, "id", None)
        if message_id is not None:
            return int(message_id)

    return None


def resolve_topic_title(message: Any) -> str | None:
    action = getattr(message, "action", None)
    if action is None:
        return None

    action_name = action.__class__.__name__
    if action_name in {"MessageActionTopicCreate", "MessageActionTopicEdit"}:
        return getattr(action, "title", None)

    return None


def resolve_media_kind(message: Any) -> str | None:
    if getattr(message, "poll", None) is not None:
        return "poll"
    if getattr(message, "video", None) is not None:
        return "video"
    if getattr(message, "photo", None) is not None:
        return "photo"
    if getattr(message, "voice", None) is not None:
        return "voice"
    if getattr(message, "audio", None) is not None:
        return "audio"
    if getattr(message, "document", None) is not None:
        return "document"
    if getattr(message, "sticker", None) is not None:
        return "sticker"
    if getattr(message, "web_preview", None):
        return "webpage"
    if getattr(message, "contact", None) is not None:
        return "contact"
    if getattr(message, "geo", None) is not None:
        return "geo"

    media = getattr(message, "media", None)
    if media is None:
        return None
    return media.__class__.__name__


def _extract_document_fields(document: Any, payload: dict[str, Any]) -> None:
    payload["mime_type"] = getattr(document, "mime_type", None)
    payload["file_size"] = getattr(document, "size", None)
    attributes = getattr(document, "attributes", []) or []
    for attribute in attributes:
        attribute_name = attribute.__class__.__name__
        if attribute_name == "DocumentAttributeFilename":
            payload["file_name"] = getattr(attribute, "file_name", None)
        elif attribute_name == "DocumentAttributeVideo":
            payload["duration_seconds"] = getattr(attribute, "duration", None)
            payload["width"] = getattr(attribute, "w", None)
            payload["height"] = getattr(attribute, "h", None)
            payload["supports_streaming"] = bool(getattr(attribute, "supports_streaming", False))
        elif attribute_name == "DocumentAttributeAudio":
            payload["duration_seconds"] = getattr(attribute, "duration", None)


def _extract_photo_fields(photo: Any, payload: dict[str, Any]) -> None:
    sizes = getattr(photo, "sizes", []) or []
    max_w = None
    max_h = None
    for size in sizes:
        width = getattr(size, "w", None)
        height = getattr(size, "h", None)
        if width is None or height is None:
            continue
        if max_w is None or (width * height) > (max_w * max_h):
            max_w = width
            max_h = height
    payload["width"] = max_w
    payload["height"] = max_h


def build_media_payload(message: Any, media_kind: str | None) -> Mapping[str, Any] | None:
    if not media_kind:
        return None

    payload: dict[str, Any] = {
        "media_kind": media_kind,
        "mime_type": None,
        "file_name": None,
        "file_size": None,
        "duration_seconds": None,
        "width": None,
        "height": None,
        "supports_streaming": False,
        "raw_json": None,
    }

    document = getattr(message, "document", None)
    photo = getattr(message, "photo", None)
    media = getattr(message, "media", None)

    if document is not None:
        _extract_document_fields(document, payload)
        payload["raw_json"] = safe_to_json(document.to_dict() if hasattr(document, "to_dict") else document)
    elif photo is not None:
        _extract_photo_fields(photo, payload)
        payload["raw_json"] = safe_to_json(photo.to_dict() if hasattr(photo, "to_dict") else photo)
    else:
        payload["raw_json"] = safe_to_json(media.to_dict() if hasattr(media, "to_dict") else media)

    return payload


def build_poll_payload(message: Any) -> Mapping[str, Any] | None:
    media = getattr(message, "media", None)
    if media is None or media.__class__.__name__ != "MessageMediaPoll":
        return None

    poll_obj = getattr(media, "poll", None)
    if poll_obj is None:
        return None
    results_obj = getattr(media, "results", None)

    votes_by_option: dict[bytes, int | None] = {}
    for result in (getattr(results_obj, "results", None) or []):
        option = getattr(result, "option", None)
        if isinstance(option, bytearray):
            option = bytes(option)
        if not isinstance(option, bytes):
            option = str(option).encode("utf-8")
        votes_by_option[option] = getattr(result, "voters", None)

    answers: list[dict[str, Any]] = []
    for idx, answer in enumerate((getattr(poll_obj, "answers", None) or [])):
        option = getattr(answer, "option", None)
        if isinstance(option, bytearray):
            option = bytes(option)
        if not isinstance(option, bytes):
            option = str(option).encode("utf-8")
        answers.append(
            {
                "option_index": idx,
                "answer": getattr(answer, "text", ""),
                "voters": votes_by_option.get(option),
            }
        )

    return {
        "question": getattr(poll_obj, "question", None),
        "total_voters": getattr(results_obj, "total_voters", None),
        "allows_multiple_answers": bool(getattr(poll_obj, "multiple_choice", False)),
        "is_quiz": bool(getattr(poll_obj, "quiz", False)),
        "is_closed": bool(getattr(poll_obj, "closed", False)),
        "answers": answers,
        "raw_json": safe_to_json(media.to_dict() if hasattr(media, "to_dict") else media),
    }


def build_message_row(
    *,
    chat_id: int,
    message: Any,
    media_kind: str | None,
    topic_id: int | None,
) -> Mapping[str, Any] | None:
    message_id = getattr(message, "id", None)
    sent_at = to_iso8601(getattr(message, "date", None))
    if message_id is None or sent_at is None:
        return None

    text = getattr(message, "message", None) or getattr(message, "text", None) or ""
    reply_to = getattr(message, "reply_to", None)
    reply_to_message_id = getattr(reply_to, "reply_to_msg_id", None) if reply_to is not None else None
    is_reply = bool(reply_to_message_id or getattr(message, "is_reply", False))

    raw_json = safe_to_json(message.to_dict() if hasattr(message, "to_dict") else message)
    return {
        "chat_id": int(chat_id),
        "message_id": int(message_id),
        "topic_id": topic_id,
        "sender_user_id": getattr(message, "sender_id", None),
        "sent_at": sent_at,
        "edited_at": to_iso8601(getattr(message, "edit_date", None)),
        "text": text,
        "is_reply": is_reply,
        "reply_to_message_id": reply_to_message_id,
        "views": getattr(message, "views", None),
        "forwards": getattr(message, "forwards", None),
        "is_question": detect_question(text, media_kind),
        "has_media": media_kind is not None,
        "media_kind": media_kind,
        "raw_json": raw_json,
    }


def build_user_row(user: Any) -> Mapping[str, Any] | None:
    if user is None:
        return None

    user_id = getattr(user, "id", None)
    if user_id is None:
        return None

    return {
        "user_id": int(user_id),
        "username": getattr(user, "username", None),
        "first_name": getattr(user, "first_name", None),
        "last_name": getattr(user, "last_name", None),
        "phone": getattr(user, "phone", None),
        "is_bot": bool(getattr(user, "bot", False)),
        "is_deleted": bool(getattr(user, "deleted", False)),
        "raw_json": safe_to_json(user.to_dict() if hasattr(user, "to_dict") else user),
    }


def build_chat_row(dialog: Any) -> Mapping[str, Any]:
    entity = getattr(dialog, "entity", None)
    chat_id = getattr(dialog, "id", None)
    if chat_id is None and entity is not None:
        chat_id = getattr(entity, "id", None)
    if chat_id is None:
        raise ValueError("Unable to resolve chat id from Telegram dialog.")

    title = (
        getattr(dialog, "name", None)
        or getattr(entity, "title", None)
        or getattr(entity, "username", None)
        or str(chat_id)
    )
    username = getattr(entity, "username", None) if entity is not None else None
    public_url = f"https://t.me/{username}" if username else None

    is_forum = bool(getattr(entity, "forum", False))
    if is_forum:
        chat_type = "forum"
    elif bool(getattr(entity, "megagroup", False)):
        chat_type = "supergroup"
    elif bool(getattr(dialog, "is_group", False)):
        chat_type = "group"
    elif bool(getattr(dialog, "is_channel", False)):
        chat_type = "channel"
    else:
        chat_type = "chat"

    return {
        "chat_id": int(chat_id),
        "title": title,
        "username": username,
        "public_url": public_url,
        "chat_type": chat_type,
        "is_forum": is_forum,
        "members_count": getattr(entity, "participants_count", None) if entity is not None else None,
        "raw_json": safe_to_json(entity.to_dict() if entity is not None and hasattr(entity, "to_dict") else entity),
    }


def build_topic_row(
    *,
    chat_id: int,
    topic_id: int,
    message_row: Mapping[str, Any],
    topic_title: str | None,
    topic_action: Any | None,
) -> Mapping[str, Any]:
    return {
        "chat_id": int(chat_id),
        "topic_id": int(topic_id),
        "title": topic_title,
        "created_by_user_id": message_row.get("sender_user_id") if topic_title else None,
        "created_at": message_row.get("sent_at") if topic_title else None,
        "last_message_id": message_row.get("message_id"),
        "last_message_at": message_row.get("sent_at"),
        "raw_json": safe_to_json(topic_action.to_dict() if topic_action is not None and hasattr(topic_action, "to_dict") else topic_action),
    }
