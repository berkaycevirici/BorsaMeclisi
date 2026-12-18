"""Merkezi Gemini LLM yönetimi.

Tüm LLM çağrıları bu modülden geçer. Sağladıkları:

* Yapılandırılabilir model öncelik listesi (GEMINI_MODELS).
* Birden fazla API anahtarı havuzu (GOOGLE_API_KEYS + GOOGLE_API_KEY).
* 429 / 500 / 503 / 401 / 403 / 400 için sınıflandırılmış hata yönetimi.
* Günlük kota dolduğunda modele cooldown uygulama.
* Sınırlı deneme sayısı — sonsuz döngü yok.
* Anahtar değeri asla loglanmaz; sadece havuz indeksi loglanır.

Not: Aynı Google Cloud projesine bağlı anahtarlar proje bazlı kotayı
paylaşabilir. Bu yüzden anahtar havuzu sınırlı şekilde (en fazla
LLM_MAX_KEYS_PER_MODEL kadar) taranır; kotayı aşmanın garantisi değildir.
"""

import os
import re
import time
import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Optional

from langchain_google_genai import ChatGoogleGenerativeAI
from .redact import redact

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Hata sınıfları
# ---------------------------------------------------------------------------


class LLMError(Exception):
    """Kullanıcıya gösterilebilecek, anlaşılır LLM hatası."""


class LLMConfigError(LLMError):
    """Eksik/geçersiz yapılandırma (anahtar yok vb.)."""


class LLMRequestError(LLMError):
    """Geçersiz istek — model/anahtar değiştirmek anlamsız."""


class LLMUnavailableError(LLMError):
    """Tüm model ve anahtarlar denendi, başarısız oldu."""


# ---------------------------------------------------------------------------
# Yapılandırma (ilk çağrıda lazy okunur — load_dotenv sonrası)
# ---------------------------------------------------------------------------

# Gemini API model kataloğu (ai.google.dev → aistudio.google.com/docs) ve
# ücretsiz katman tablosu doğrultusunda, ücretsiz kullanılabilen modeller
# güçlüden zayıfa sıralanmıştır. Ücretli modeller (gemini-4-carbon/argon/neon,
# gemini-3.1-pro-preview vb.) bu listede YOKTUR ve ücretli modele otomatik
# geçiş yapılmaz.
#   2026-12-01 doğrulaması: 2.0 Flash / 2.0 Flash-Lite kapatıldı; 2.5 Flash
#   deprecated ancak ücretsiz listede; eski uyumluluk için son sırada tutuldu.
FREE_GEMINI_MODELS = [
    "gemini-4-hydrogen",      # ücretsiz katmanda en güçlü / verimli frontier
    "gemini-3.8-flash",       # güçlü Flash
    "gemini-3.6-flash",       # önceki nesil Flash
    "gemini-3.5-flash-lite",  # hızlı/ekonomik
    "gemini-3.1-flash-lite",  # en hafif kararlı Flash-Lite
    "gemini-2.5-flash",       # legacy/deprecated — son çare
]

# Ücretli/erişimi kapalı bilinen modeller — yapılandırma bunları eklerse çıkarılır
PAID_GEMINI_MODELS = frozenset({
    "gemini-4-carbon", "gemini-4-argon", "gemini-4-neon",
    "gemini-3.1-pro-preview", "gemini-3.1-pro-preview-customtools",
    "gemini-3-pro-image", "gemini-3.1-flash-image", "gemini-nano-banana-2.1",
})

DEFAULT_MODELS = list(FREE_GEMINI_MODELS)

# Başarılı olunan modeli ajan bazında koru (fallback sonrası tekrar en üste dönme)
_preferred_model: dict[str, str] = {}
_global_preferred: Optional[str] = None
_server_fail_cooldown = 30.0
_agent_rotation = True
_AGENT_OFFSETS = {"bull": 0, "bear": 1, "technical": 2, "macro": 3}
# (model, key_idx) çiftleri: "new users" 404 gibi proje bazlı model erişim reddi
_denied_pairs: set[tuple[str, int]] = set()
# Son çağrı metası (agent raporlaması için; anahtar değeri içermez)
_last_call_info: dict[str, dict] = {}

_settings_lock = asyncio.Lock()
_pool: Optional["KeyPool"] = None
_models: list[str] = []
_max_retries_5xx = 2
_max_keys_per_model = 3
_max_retry_after = 60.0
_daily_cooldown_default = 3600.0
_model_not_found_cooldown = 3600.0
_attempt_timeout = 15.0  # tek LLM denemesi için üst sınır (sn) — takılan model analizi bekletmesin
_thinking_budget: Optional[int] = 0  # 0 = düşünmeyi kapat (hız), -1 = SDK varsayılanı
_thinking_off_models: set[str] = set()  # 0 bütçesini reddeden modeller
_sem: Optional[asyncio.Semaphore] = None

# model -> cooldown bitiş zamanı (epoch saniye)
_model_cooldown: dict[str, float] = {}


def _read_settings() -> None:
    global _pool, _models, _max_retries_5xx, _max_keys_per_model
    global _max_retry_after, _daily_cooldown_default, _sem
    global _model_not_found_cooldown, _thinking_budget, _server_fail_cooldown
    global _agent_rotation, _attempt_timeout

    if _pool is not None:
        return

    _models = _parse_models(os.getenv("GEMINI_MODELS"))
    _max_retries_5xx = _env_int("LLM_MAX_RETRIES_5XX", 2)
    _max_keys_per_model = max(1, _env_int("LLM_MAX_KEYS_PER_MODEL", 3))
    _max_retry_after = _env_float("LLM_MAX_RETRY_AFTER", 60.0)
    _daily_cooldown_default = _env_float("LLM_DAILY_COOLDOWN", 3600.0)
    _model_not_found_cooldown = _env_float("LLM_MODEL_NOT_FOUND_COOLDOWN", 3600.0)
    _server_fail_cooldown = _env_float("LLM_SERVER_ERROR_COOLDOWN", 30.0)
    _agent_rotation = _env_int("AGENT_MODEL_ROTATION", 1) == 1
    _attempt_timeout = _env_float("LLM_ATTEMPT_TIMEOUT", 15.0)

    budget = _env_int("GEMINI_THINKING_BUDGET", 0)
    _thinking_budget = None if budget < 0 else budget

    concurrency = max(1, _env_int("GEMINI_MAX_CONCURRENCY", 4))
    _sem = asyncio.Semaphore(concurrency)

    _pool = KeyPool(_read_keys())


def _parse_models(raw: Optional[str]) -> list[str]:
    models = [m.strip() for m in (raw or "").split(",") if m.strip()]
    if not models:
        return list(DEFAULT_MODELS)
    seen: set[str] = set()
    ordered = [m for m in models if not (m in seen or seen.add(m))]
    allowed = [m for m in ordered if m not in PAID_GEMINI_MODELS]
    if len(allowed) != len(ordered):
        logger.warning("GEMINI_MODELS içindeki ücretli modeller çıkarıldı.")
    return allowed or list(DEFAULT_MODELS)


def _read_keys() -> list[str]:
    keys: list[str] = []
    primary = os.getenv("GOOGLE_API_KEY", "").strip()
    if primary:
        keys.append(primary)
    for k in os.getenv("GOOGLE_API_KEYS", "").split(","):
        k = k.strip()
        if k and k not in keys:
            keys.append(k)
    return keys


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _base_tag(tag: str) -> str:
    return tag[7:] if tag.startswith("round2_") else tag


def _is_api_key_invalid(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(t in text for t in (
        "api_key_invalid", "api key not valid", "api key is invalid",
        "invalid api key", "api key expired", "api key has been",
    ))


def _record_last(tag: str, **info) -> None:
    info["tag"] = tag
    _last_call_info[_base_tag(tag)] = info


def get_last_call_info(tag: str) -> dict:
    return dict(_last_call_info.get(_base_tag(tag), {}))


def free_models() -> list[str]:
    _ensure_settings()
    return list(_models)


# ---------------------------------------------------------------------------
# Anahtar havuzu
# ---------------------------------------------------------------------------


class KeyPool:
    """Sırayla dönen, geçersiz anahtarları atlayan basit havuz."""

    def __init__(self, keys: list[str]):
        self._keys = keys
        self._index = 0
        self._invalid: set[int] = set()

    @property
    def size(self) -> int:
        return len(self._keys)

    def valid_count(self) -> int:
        return len(self._keys) - len(self._invalid)

    def next(self) -> Optional[tuple[int, str]]:
        """Sıradaki geçerli (indeks, anahtar) çiftini döndürür."""
        if not self._keys:
            return None
        for _ in range(len(self._keys)):
            idx = self._index % len(self._keys)
            self._index += 1
            if idx not in self._invalid:
                return idx, self._keys[idx]
        return None

    def mark_invalid(self, index: int) -> None:
        self._invalid.add(index)


# ---------------------------------------------------------------------------
# Hata sınıflandırma
# ---------------------------------------------------------------------------


@dataclass
class QuotaInfo:
    is_daily: bool
    retry_after: Optional[float]


_DAILY_HINTS = (
    "per day", "perday", "daily", "rpd",
    "per project per day", "requests per day",
)


def _status_code(exc: BaseException) -> Optional[int]:
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return code
    value = getattr(code, "value", None)
    if isinstance(value, int):
        return value
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if isinstance(status, int):
        return status
    m = re.search(r"\b(400|401|403|404|429|500|502|503|504)\b", str(exc))
    return int(m.group(1)) if m else None


def _parse_quota(exc: BaseException) -> QuotaInfo:
    text = str(exc)
    lowered = text.lower()

    retry_after: Optional[float] = None
    m = re.search(r"retry_delay\s*\{\s*seconds:\s*(\d+)", text)
    if m:
        retry_after = float(m.group(1))
    else:
        m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', text)
        if m:
            retry_after = float(m.group(1))

    # HTTP başlığı varsa
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if retry_after is None and headers is not None:
        header = headers.get("Retry-After") or headers.get("retry-after")
        try:
            if header is not None:
                retry_after = float(header)
        except (TypeError, ValueError):
            pass

    is_daily = any(h in lowered for h in _DAILY_HINTS)
    if retry_after is not None and retry_after > 600:
        is_daily = True

    return QuotaInfo(is_daily=is_daily, retry_after=retry_after)


def _model_in_cooldown(model: str) -> bool:
    until = _model_cooldown.get(model)
    if until is None:
        return False
    if time.monotonic() >= until:
        _model_cooldown.pop(model, None)
        return False
    return True


def _set_cooldown(model: str, seconds: float) -> None:
    _model_cooldown[model] = time.monotonic() + max(0.0, seconds)


# ---------------------------------------------------------------------------
# Genel API
# ---------------------------------------------------------------------------


def available_models() -> list[str]:
    _ensure_settings()
    return list(_models)


def _ensure_settings() -> None:
    if _pool is None:
        _read_settings()


async def ainvoke(
    messages: Any,
    *,
    temperature: float = 0.2,
    streaming: bool = False,
    config: Any = None,
    tag: str = "llm",
    max_output_tokens: Optional[int] = None,
) -> Any:
    """Mesajları Gemini'ye gönderir; model/anahtar fallback'ini yönetir.

    Dönen değer LangChain AIMessage'dir. Tüm yol denendiyse
    `LLMUnavailableError` (Türkçe, kullanıcıya gösterilebilir) fırlatır.
    """
    _ensure_settings()
    assert _pool is not None and _sem is not None

    if not _pool.size:
        raise LLMConfigError(
            "Gemini API anahtarı tanımlı değil. .env dosyasına "
            "GOOGLE_API_KEY veya GOOGLE_API_KEYS ekleyin."
        )

    async with _sem:
        response = await _invoke_with_fallback(
            messages,
            temperature=temperature,
            streaming=streaming,
            config=config,
            tag=tag,
            max_output_tokens=max_output_tokens,
        )
    _normalize_content(response)
    return response


def content_to_text(content: Any) -> str:
    """Gemini içeriği str ya da parça listesi olabilir; her zaman düz metin döndürür."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and part.get("type", "text") == "text":
                parts.append(str(part.get("text", "")))
        return "".join(parts)
    return str(content)


def _normalize_content(response: Any) -> None:
    """Ayrıştırıcılar düz metin bekler; liste içeriği metne çevrilir."""
    content = getattr(response, "content", None)
    if isinstance(content, list):
        try:
            response.content = content_to_text(content)
        except Exception:
            pass


async def _invoke_with_fallback(
    messages: Any,
    *,
    temperature: float,
    streaming: bool,
    config: Any,
    tag: str,
    max_output_tokens: Optional[int] = None,
) -> Any:
    assert _pool is not None

    global _global_preferred
    base = _base_tag(tag)
    models = list(_models)
    # Ajan bazlı model dağıtımı: free-tier dakikalık kota modele özgüdür.
    # Dört ajan aynı modele yüklenmesin diye ilk çağrıda farklı modellerden başlar.
    per_agent = _preferred_model.get(base)
    if per_agent:
        preferred = per_agent
    elif _agent_rotation and base in _AGENT_OFFSETS and len(models) > 1:
        offset = _AGENT_OFFSETS[base] % len(models)
        models = models[offset:] + models[:offset]
        preferred = None
    else:
        preferred = _global_preferred
    if preferred and preferred in models:
        models = [preferred] + [m for m in models if m != preferred]

    last_error: Optional[BaseException] = None
    attempts = 0
    fallback_used = False
    cooled_down = False
    started = time.monotonic()

    for model_pos, model in enumerate(models):
        if _model_in_cooldown(model):
            logger.info("llm.skip tag=%s model=%s reason=cooldown", tag, model)
            cooled_down = True
            continue

        if model_pos > 0:
            fallback_used = True
            logger.info(
                "llm.model_fallback tag=%s from=%s to=%s",
                tag, models[model_pos - 1], model,
            )

        keys_tried = 0
        model_unavailable = False
        model_5xx_failures = 0

        while not model_unavailable and keys_tried < min(
            _max_keys_per_model, _pool.valid_count()
        ):
            key_choice = _pool.next()
            if key_choice is None:
                break
            key_idx, api_key = key_choice
            keys_tried += 1
            if (model, key_idx) in _denied_pairs:
                logger.info(
                    "llm.skip_denied_pair tag=%s model=%s key=#%d",
                    tag, model, key_idx + 1,
                )
                continue

            server_retries = 0
            while True:
                attempts += 1
                attempt_started = time.monotonic()
                try:
                    response = await _call_gemini(
                        model, api_key, messages, temperature, streaming,
                        config, max_output_tokens,
                    )
                    duration_ms = int((time.monotonic() - attempt_started) * 1000)
                    _preferred_model[base] = model
                    _global_preferred = model
                    _record_last(
                        tag, model=model, key_index=key_idx + 1, attempts=attempts,
                        status="success", error_category=None,
                        fallback=fallback_used, duration_ms=duration_ms,
                    )
                    logger.info(
                        "llm.success tag=%s model=%s key=#%d attempts=%d "
                        "fallback=%s cooled_down=%s duration_ms=%d",
                        tag, model, key_idx + 1, attempts,
                        fallback_used, cooled_down, duration_ms,
                    )
                    return response

                except asyncio.TimeoutError:
                    # Model çok yavaş/takıldı: beklemek yerine bu modeli kısa
                    # süre atlayıp hızlıca sonraki modele geç.
                    logger.warning(
                        "llm.timeout tag=%s model=%s key=#%d timeout=%.0fs "
                        "— sonraki modele geçiliyor",
                        tag, model, key_idx + 1, _attempt_timeout,
                    )
                    _record_last(
                        tag, model=model, key_index=key_idx + 1,
                        attempts=attempts, status="failed",
                        error_category="timeout", fallback=fallback_used,
                        duration_ms=int(_attempt_timeout * 1000),
                    )
                    _set_cooldown(model, _server_fail_cooldown)
                    model_unavailable = True
                    cooled_down = True
                    break

                except Exception as exc:  # noqa: BLE001 — sınıflandırıyoruz
                    last_error = exc
                    status = _status_code(exc)
                    duration_ms = int((time.monotonic() - attempt_started) * 1000)

                    # API_KEY_INVALID: 400 olsa bile anahtar hatasıdır
                    if _is_api_key_invalid(exc):
                        _pool.mark_invalid(key_idx)
                        _record_last(
                            tag, model=model, key_index=key_idx + 1,
                            attempts=attempts, status="failed",
                            error_category="api_key_invalid",
                            fallback=fallback_used, duration_ms=duration_ms,
                        )
                        logger.error(
                            "llm.key_invalid tag=%s model=%s key=#%d — anahtar "
                            "havuzdan çıkarıldı, sonraki anahtar denenecek",
                            tag, model, key_idx + 1,
                        )
                        break  # sonraki anahtar

                    if status == 429:
                        quota = _parse_quota(exc)
                        category = "quota_daily" if quota.is_daily else "quota_rate"
                        _record_last(
                            tag, model=model, key_index=key_idx + 1,
                            attempts=attempts, status="failed",
                            error_category=category, fallback=fallback_used,
                            duration_ms=duration_ms,
                        )
                        if quota.is_daily:
                            wait = quota.retry_after or _daily_cooldown_default
                            _set_cooldown(model, wait)
                            model_unavailable = True
                            cooled_down = True
                            logger.warning(
                                "llm.quota_daily tag=%s model=%s key=#%d "
                                "cooldown=%.0fs attempts=%d",
                                tag, model, key_idx + 1, wait, attempts,
                            )
                            break  # alt modele geç

                        raw_wait = quota.retry_after or float(15 * keys_tried)
                        if raw_wait > _max_retry_after:
                            # Uzun bekleme: anahtar/model döndürmek yerine
                            # bu modeli kısa süre atlayıp hızlıca alt modele geç.
                            cooldown = min(raw_wait, 60.0)
                            _set_cooldown(model, cooldown)
                            model_unavailable = True
                            cooled_down = True
                            logger.warning(
                                "llm.quota_rate_model_switch tag=%s model=%s "
                                "key=#%d wait=%.0fs cooldown=%.0fs — alt model",
                                tag, model, key_idx + 1, raw_wait, cooldown,
                            )
                            break

                        wait = min(raw_wait, _max_retry_after)
                        logger.warning(
                            "llm.quota_rate tag=%s model=%s key=#%d wait=%.0fs "
                            "attempts=%d — sonraki anahtar denenecek",
                            tag, model, key_idx + 1, wait, attempts,
                        )
                        await asyncio.sleep(wait)
                        break  # anahtar değiştir

                    if status in (401, 403):
                        _pool.mark_invalid(key_idx)
                        _record_last(
                            tag, model=model, key_index=key_idx + 1,
                            attempts=attempts, status="failed",
                            error_category="auth", fallback=fallback_used,
                            duration_ms=duration_ms,
                        )
                        logger.error(
                            "llm.auth_failed tag=%s model=%s key=#%d status=%s "
                            "— anahtar devre dışı",
                            tag, model, key_idx + 1, status,
                        )
                        break  # sonraki anahtar

                    if status == 404:
                        text = str(exc).lower()
                        project_denied = (
                            "no longer available" in text
                            or "new users" in text
                            or "not available to new" in text
                        )
                        _record_last(
                            tag, model=model, key_index=key_idx + 1,
                            attempts=attempts, status="failed",
                            error_category="model_key_denied" if project_denied
                            else "model_not_found",
                            fallback=fallback_used, duration_ms=duration_ms,
                        )
                        if project_denied:
                            # 404 proje bazlı olabilir (ör. "no longer available
                            # to new users"); diğer anahtarlarda model çalışabilir.
                            _denied_pairs.add((model, key_idx))
                            logger.warning(
                                "llm.model_key_denied tag=%s model=%s key=#%d "
                                "— sonraki anahtar denenecek",
                                tag, model, key_idx + 1,
                            )
                            break  # sonraki anahtar
                        # Gerçek model-yok hatası: anahtar döndürmek anlamsız.
                        _set_cooldown(model, _model_not_found_cooldown)
                        model_unavailable = True
                        logger.warning(
                            "llm.model_not_found tag=%s model=%s key=#%d "
                            "— sonraki ücretsiz modele geçiliyor",
                            tag, model, key_idx + 1,
                        )
                        break

                    if status in (500, 502, 503, 504):
                        if server_retries < _max_retries_5xx:
                            server_retries += 1
                            backoff = min(2 ** server_retries, 10)
                            logger.warning(
                                "llm.server_error tag=%s model=%s key=#%d "
                                "status=%s retry=%d/%d backoff=%ds",
                                tag, model, key_idx + 1, status,
                                server_retries, _max_retries_5xx, backoff,
                            )
                            await asyncio.sleep(backoff)
                            continue
                        _record_last(
                            tag, model=model, key_index=key_idx + 1,
                            attempts=attempts, status="failed",
                            error_category="server_error", fallback=fallback_used,
                            duration_ms=duration_ms,
                        )
                        model_5xx_failures += 1
                        logger.error(
                            "llm.server_error_giveup tag=%s model=%s key=#%d "
                            "status=%s failures=%d",
                            tag, model, key_idx + 1, status, model_5xx_failures,
                        )
                        if model_5xx_failures >= 2:
                            # Aynı model birden çok anahtarda 5xx veriyorsa
                            # (aşırı yük), diğer anahtarları denemeden alt modele geç.
                            _set_cooldown(model, _server_fail_cooldown)
                            model_unavailable = True
                            cooled_down = True
                            logger.warning(
                                "llm.server_error_model_switch tag=%s model=%s "
                                "cooldown=%.0fs", tag, model, _server_fail_cooldown,
                            )
                        break  # sonraki anahtar/model

                    if status == 400 and _thinking_budget is not None \
                            and model not in _thinking_off_models:
                        # Bazı modeller 0 düşünme bütçesini "invalid argument" ile
                        # reddediyor. Bütçeyi kaldırıp aynı anahtarla bir kez daha dene.
                        _thinking_off_models.add(model)
                        logger.warning(
                            "llm.thinking_retry_without_budget tag=%s model=%s — "
                            "düşünme bütçesi kaldırılıp tekrar denenecek",
                            tag, model,
                        )
                        continue

                    if status == 400:
                        _record_last(
                            tag, model=model, key_index=key_idx + 1,
                            attempts=attempts, status="failed",
                            error_category="invalid_request",
                            fallback=fallback_used, duration_ms=duration_ms,
                        )
                        logger.error(
                            "llm.invalid_request tag=%s model=%s key=#%d: %s",
                            tag, model, key_idx + 1, redact(exc),
                        )
                        raise LLMRequestError(
                            "LLM isteği geçersiz. Model/anahtar değiştirmek "
                            "işe yaramaz; mesaj içeriğini kontrol edin."
                        ) from exc

                    _record_last(
                        tag, model=model, key_index=key_idx + 1,
                        attempts=attempts, status="failed",
                        error_category="unknown", fallback=fallback_used,
                        duration_ms=duration_ms,
                    )
                    logger.error(
                        "llm.unknown_error tag=%s model=%s key=#%d status=%s: %s",
                        tag, model, key_idx + 1, status, redact(exc),
                    )
                    break  # sonraki anahtar

        if model_unavailable:
            continue

        if _pool.valid_count() == 0:
            logger.error("llm.all_keys_invalid tag=%s", tag)
            break

    total_ms = int((time.monotonic() - started) * 1000)
    _record_last(
        tag, model=None, key_index=None, attempts=attempts, status="failed",
        error_category="all_models_failed", fallback=fallback_used,
        duration_ms=total_ms,
    )
    logger.error(
        "llm.exhausted tag=%s models=%s attempts=%d duration_ms=%d last_error=%s",
        tag, models, attempts, total_ms, redact(last_error),
    )
    raise LLMUnavailableError(
        "Ücretsiz Gemini modellerinin tümü ve kullanılabilir anahtarlar "
        "denendi ancak yanıt alınamadı. Anahtar erişimi veya kota durumu "
        "kontrol edilmeli; biraz sonra tekrar deneyin."
    ) from last_error


async def _call_gemini(
    model: str,
    api_key: str,
    messages: Any,
    temperature: float,
    streaming: bool,
    config: Any,
    max_output_tokens: Optional[int] = None,
) -> Any:
    kwargs = {
        "model": model,
        "temperature": temperature,
        "streaming": streaming,
        "google_api_key": api_key,
        # Yeniden deneme/fallback bu modülde yönetilir; LangChain'in iç
        # üstel retry'ı (401'de bile ~60 sn) devre dışı.
        "max_retries": 1,
    }
    if max_output_tokens:
        kwargs["max_output_tokens"] = max_output_tokens
    if _thinking_budget is not None and model not in _thinking_off_models:
        # Gemini 2.5+ düşünme bütçesi: 0 = kapalı (hız).
        kwargs["thinking_budget"] = _thinking_budget
    llm = ChatGoogleGenerativeAI(**kwargs)
    return await asyncio.wait_for(
        llm.ainvoke(messages, config=config), timeout=_attempt_timeout
    )
