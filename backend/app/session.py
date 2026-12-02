"""Sunucu tarafından üretilen oturum çerezi ile kullanıcı kimliği.

Not: Bu tam bir kimlik doğrulama değildir; ancak istemcinin `user_id`
seçmesini engeller. Kimlik, HttpOnly + SameSite çerezde tutulur ve
tahmin edilemez (192 bit) rastgele bir değerdir.
"""

import os
import re
import secrets

from fastapi import Request, Response

COOKIE_NAME = "bm_session"
_COOKIE_MAX_AGE = 60 * 60 * 24 * 180
_VALID = re.compile(r"^[A-Za-z0-9_-]{20,128}$")


def is_valid_user_id(uid: str | None) -> bool:
    return bool(uid) and bool(_VALID.match(uid))


def current_user_id(request: Request, response: Response) -> str:
    uid = request.cookies.get(COOKIE_NAME)
    if uid and _VALID.match(uid):
        return uid

    uid = secrets.token_urlsafe(24)
    response.set_cookie(
        COOKIE_NAME,
        uid,
        max_age=_COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=os.getenv("SESSION_COOKIE_SECURE", "0") == "1",
        path="/",
    )
    return uid
