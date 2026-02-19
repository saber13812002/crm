# Telegram SQLite Ingestor

User-account Telegram ingestion pipeline that logs in with OTP and writes group/forum content into SQLite.

## What it stores

- Chats (group/supergroup/forum metadata + public URL)
- Topics (forum topic id/title + activity timestamps)
- Users (senders)
- Messages (text, reply graph, question flag, media flag)
- Links (entity/regex extracted URLs)
- Media metadata (photo/document/video/audio/webpage/poll metadata only)
- Polls and options
- Ingestion run telemetry

> Media files are **not downloaded** in this step; only metadata is stored.

## Install

```bash
python -m pip install -e ./telegram_sqlite_ingestor
```

## Run

```bash
python3 -m telegram_sqlite_ingestor.cli \
  --api-id "$TG_API_ID" \
  --api-hash "$TG_API_HASH" \
  --phone "$TG_PHONE" \
  --sqlite-path "storage/telegram_archive.sqlite3"
```

First run requests OTP code and (if enabled) Telegram 2FA password.  
Session is persisted at `telegram_sqlite_ingestor/.sessions/user.session`.

### Optional targeting

Ingest only specific groups/forums:

```bash
python3 -m telegram_sqlite_ingestor.cli ... \
  --chat "@my_group" \
  --chat "https://t.me/my_forum" \
  --chat "1234567890"
```

### Smoke-test mode

```bash
python3 -m telegram_sqlite_ingestor.cli ... --max-dialogs 3 --message-limit 100
```

## Data model

Schema file: `src/telegram_sqlite_ingestor/schema.py`

Core tables:

- `chats`
- `topics`
- `users`
- `messages`
- `message_links`
- `media`
- `polls`
- `poll_answers`
- `ingest_runs`
- `ingest_run_chats`
