"""SQLite schema for Telegram ingestion."""

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS chats (
    chat_id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    username TEXT,
    public_url TEXT,
    chat_type TEXT NOT NULL,
    is_forum INTEGER NOT NULL DEFAULT 0,
    members_count INTEGER,
    raw_json TEXT,
    first_seen_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    last_name TEXT,
    phone TEXT,
    is_bot INTEGER NOT NULL DEFAULT 0,
    is_deleted INTEGER NOT NULL DEFAULT 0,
    raw_json TEXT,
    first_seen_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS topics (
    chat_id INTEGER NOT NULL,
    topic_id INTEGER NOT NULL,
    title TEXT,
    created_by_user_id INTEGER,
    created_at TEXT,
    last_message_id INTEGER,
    last_message_at TEXT,
    raw_json TEXT,
    PRIMARY KEY (chat_id, topic_id),
    FOREIGN KEY (chat_id) REFERENCES chats(chat_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS messages (
    chat_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    topic_id INTEGER,
    sender_user_id INTEGER,
    sent_at TEXT NOT NULL,
    edited_at TEXT,
    text TEXT,
    is_reply INTEGER NOT NULL DEFAULT 0,
    reply_to_message_id INTEGER,
    views INTEGER,
    forwards INTEGER,
    is_question INTEGER NOT NULL DEFAULT 0,
    has_media INTEGER NOT NULL DEFAULT 0,
    media_kind TEXT,
    raw_json TEXT,
    PRIMARY KEY (chat_id, message_id),
    FOREIGN KEY (chat_id) REFERENCES chats(chat_id) ON DELETE CASCADE,
    FOREIGN KEY (sender_user_id) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS message_links (
    chat_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    url TEXT NOT NULL,
    source TEXT NOT NULL,
    PRIMARY KEY (chat_id, message_id, url),
    FOREIGN KEY (chat_id, message_id) REFERENCES messages(chat_id, message_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS media (
    chat_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    media_kind TEXT NOT NULL,
    mime_type TEXT,
    file_name TEXT,
    file_size INTEGER,
    duration_seconds INTEGER,
    width INTEGER,
    height INTEGER,
    supports_streaming INTEGER,
    raw_json TEXT,
    PRIMARY KEY (chat_id, message_id),
    FOREIGN KEY (chat_id, message_id) REFERENCES messages(chat_id, message_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS polls (
    chat_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    question TEXT,
    total_voters INTEGER,
    allows_multiple_answers INTEGER,
    is_quiz INTEGER,
    is_closed INTEGER,
    raw_json TEXT,
    PRIMARY KEY (chat_id, message_id),
    FOREIGN KEY (chat_id, message_id) REFERENCES messages(chat_id, message_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS poll_answers (
    chat_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    option_index INTEGER NOT NULL,
    answer TEXT NOT NULL,
    voters INTEGER,
    PRIMARY KEY (chat_id, message_id, option_index),
    FOREIGN KEY (chat_id, message_id) REFERENCES polls(chat_id, message_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ingest_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    account_phone TEXT NOT NULL,
    dialogs_scanned INTEGER NOT NULL DEFAULT 0,
    dialogs_ingested INTEGER NOT NULL DEFAULT 0,
    messages_ingested INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    error TEXT
);

CREATE TABLE IF NOT EXISTS ingest_run_chats (
    run_id INTEGER NOT NULL,
    chat_id INTEGER NOT NULL,
    messages_ingested INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (run_id, chat_id),
    FOREIGN KEY (run_id) REFERENCES ingest_runs(run_id) ON DELETE CASCADE,
    FOREIGN KEY (chat_id) REFERENCES chats(chat_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_messages_chat_sent_at
    ON messages(chat_id, sent_at);
CREATE INDEX IF NOT EXISTS idx_messages_chat_topic
    ON messages(chat_id, topic_id);
CREATE INDEX IF NOT EXISTS idx_messages_is_question
    ON messages(is_question);
CREATE INDEX IF NOT EXISTS idx_links_url
    ON message_links(url);
"""
