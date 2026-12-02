"""Hassas değerleri log/hata metinlerinden temizler."""

import re

_PATTERNS = [
    re.compile(r"(?i)([?&](?:token|api[_-]?key|key|apikey)=)[^&\s]+"),
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"AQ\.[0-9A-Za-z_.\-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{10,}"),
    re.compile(r"\d{6,12}:[A-Za-z0-9_-]{30,}"),  # Telegram bot token
]


def redact(text) -> str:
    if text is None:
        return ""
    out = str(text)
    for pattern in _PATTERNS:
        if pattern.groups:
            out = pattern.sub(r"\1***", out)
        else:
            out = pattern.sub("***", out)
    return out
