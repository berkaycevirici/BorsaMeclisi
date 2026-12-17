"""Analiz raporlarının oturum bazlı sunucu deposu (SQLite, yeniden başlatmaya dayanıklı).

Anahtar: (user_id, session_id). Başka oturum okuyamaz. Kayıtlar 2 saat geçerlidir.
"""

import json
import time
import threading

from peewee import CharField, FloatField, Model, TextField, CompositeKey

from .portfolio import db

_TTL = 2 * 60 * 60
_lock = threading.Lock()


class StoredReport(Model):
    user_id = CharField(max_length=64)
    session_id = CharField(max_length=128)
    data = TextField()
    expires_at = FloatField()

    class Meta:
        database = db
        table_name = "storedreport"
        primary_key = CompositeKey("user_id", "session_id")


db.create_tables([StoredReport], safe=True)


def save(user_id: str, session_id: str, record: dict) -> None:
    with _lock:
        StoredReport.replace(
            user_id=user_id,
            session_id=session_id,
            data=json.dumps(record, ensure_ascii=False, default=str),
            expires_at=time.time() + _TTL,
        ).execute()
        StoredReport.delete().where(StoredReport.expires_at < time.time()).execute()


def get(user_id: str, session_id: str) -> dict | None:
    with _lock:
        row = StoredReport.get_or_none(
            (StoredReport.user_id == user_id) & (StoredReport.session_id == session_id)
        )
        if not row:
            return None
        if row.expires_at < time.time():
            row.delete_instance()
            return None
        return json.loads(row.data)


def clear() -> None:
    with _lock:
        StoredReport.delete().execute()
