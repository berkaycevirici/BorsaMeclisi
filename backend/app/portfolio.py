import datetime
import os
from peewee import *

_raw = os.getenv("DATABASE_URL", "sqlite:///./borsa.db")
_db_path = _raw.replace("sqlite:///./", "").replace("sqlite:///", "")
db = SqliteDatabase(_db_path)


class PortfolioItem(Model):
    ticker    = CharField(max_length=20)
    user_id   = CharField(max_length=64, default="default")
    quantity  = FloatField(default=0.0)
    avg_price = FloatField(default=0.0)
    currency  = CharField(max_length=5, default="USD")
    added_at  = DateTimeField(default=datetime.datetime.now)

    class Meta:
        database = db
        indexes = ((("user_id", "ticker"), True),)


db.connect(reuse_if_open=True)
db.create_tables([PortfolioItem], safe=True)

# Add new columns to existing table without breaking old data
for col, sql in [
    ("quantity",  "ALTER TABLE portfolioitem ADD COLUMN quantity  REAL DEFAULT 0"),
    ("avg_price", "ALTER TABLE portfolioitem ADD COLUMN avg_price REAL DEFAULT 0"),
    ("currency",  "ALTER TABLE portfolioitem ADD COLUMN currency  TEXT DEFAULT 'USD'"),
]:
    try:
        db.execute_sql(sql)
    except Exception:
        pass  # column already exists
