"""Kullanıcı oturumu ↔ Telegram chat eşleştirmesi.

Chat ID istemciden alınmaz. Bağlantı:
  * tek seferlik kod (/start <kod>) ile, veya
  * demo/ilk kurulum: TELEGRAM_CHAT_ID env'deki kişisel sohbet ilk oturuma
    bir kez atanır (TelegramMeta.env_chat_claimed).
"""

import os
import re
import secrets
import datetime

from peewee import CharField, DateTimeField, Model

from .portfolio import db

CHAT_RE = re.compile(r"^-?\d{5,20}$")


class TelegramLink(Model):
    user_id = CharField(max_length=64, primary_key=True)
    chat_id = CharField(max_length=32)
    linked_at = DateTimeField(default=datetime.datetime.now)

    class Meta:
        database = db
        table_name = "telegramlink"


class TelegramLinkCode(Model):
    code = CharField(max_length=16, primary_key=True)
    user_id = CharField(max_length=64)
    expires_at = DateTimeField()

    class Meta:
        database = db
        table_name = "telegramlinkcode"


class TelegramMeta(Model):
    key = CharField(max_length=64, primary_key=True)
    value = CharField(max_length=255)

    class Meta:
        database = db
        table_name = "telegrammeta"


db.create_tables([TelegramLink, TelegramLinkCode, TelegramMeta], safe=True)


def get_link(user_id: str) -> str | None:
    row = TelegramLink.get_or_none(TelegramLink.user_id == user_id)
    return row.chat_id if row else None


def set_link(user_id: str, chat_id: str) -> bool:
    if not CHAT_RE.match(str(chat_id).strip()):
        return False
    TelegramLink.replace(
        user_id=user_id, chat_id=str(chat_id).strip(), linked_at=datetime.datetime.now()
    ).execute()
    return True


def remove_link(user_id: str) -> None:
    TelegramLink.delete().where(TelegramLink.user_id == user_id).execute()


def create_code(user_id: str, ttl_seconds: int = 1800) -> str:
    TelegramLinkCode.delete().where(TelegramLinkCode.user_id == user_id).execute()
    code = secrets.token_urlsafe(6).replace("-", "").replace("_", "")[:8].upper()
    TelegramLinkCode.create(
        code=code,
        user_id=user_id,
        expires_at=datetime.datetime.now() + datetime.timedelta(seconds=ttl_seconds),
    )
    return code


def consume_code(code: str) -> str | None:
    code = (code or "").strip().upper()
    row = TelegramLinkCode.get_or_none(TelegramLinkCode.code == code)
    if not row:
        return None
    TelegramLinkCode.delete().where(TelegramLinkCode.code == code).execute()
    if row.expires_at < datetime.datetime.now():
        return None
    return row.user_id


def bootstrap_env_chat(user_id: str) -> str | None:
    """İlk kurulumda env'deki kişisel chat'i tek seferliğine bağlar."""
    chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not chat or not CHAT_RE.match(chat):
        return None
    claimed = TelegramMeta.get_or_none(TelegramMeta.key == "env_chat_claimed")
    if claimed:
        return None
    TelegramMeta.replace(key="env_chat_claimed", value="1").execute()
    return chat if set_link(user_id, chat) else None
