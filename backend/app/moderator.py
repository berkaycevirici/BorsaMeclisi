import json
import logging
import asyncio
import requests
from .state import DebateState
from .prompts import MODERATOR_SYSTEM_PROMPT, SYNTHESIS_SYSTEM_PROMPT
from . import llm_manager, data_layer

logger = logging.getLogger(__name__)

def parse_json_response(response, default_data):
    if hasattr(response, "content") and response.content:
        content = response.content.strip()
        if content.startswith("```json"):
            content = content[7:]
        elif content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            # Model JSON'un başına/sonuna metin eklemiş olabilir; ilk { ... son }
            start, end = content.find("{"), content.rfind("}")
            if start != -1 and end > start:
                try:
                    return json.loads(content[start:end + 1])
                except json.JSONDecodeError:
                    pass
            return default_data
    return default_data

from .tools import fh_info
from . import markets
from .agents import run_round2_agent
from .redact import redact
from . import debate_sessions


def _user_interrupts(state: DebateState) -> list:
    """Analiz sırasında kullanıcının ajanlara yönelttiği itirazlar (web oturumu)."""
    session = debate_sessions.get(state.get("session_id") or "")
    return list(session.interrupts) if session else []


def _interrupts_prompt(interrupts: list) -> str:
    if not interrupts:
        return ""
    lines = "\n".join(f"- [{i['target']}] {i['message']}" for i in interrupts)
    return (
        "\n\nKULLANICI İTİRAZLARI (analiz sırasında yazıldı; ilgili ajanın iddiasıyla "
        "karşılaştır, veriyle destekleniyorsa dikkate al, desteklenmiyorsa nedenini söyle):\n"
        + lines + "\n"
    )

ROUND2_ORDER = ["bull", "bear", "technical", "macro"]
VALID_AGENTS = set(ROUND2_ORDER)

_VALID_VERDICTS = {"BUY", "HOLD", "SELL", "WAIT"}
_VERDICT_ALIASES = {
    "AL": "BUY", "ALIM": "BUY", "ALIŞ": "BUY",
    "SAT": "SELL", "SATIM": "SELL", "SATIŞ": "SELL",
    "BEKLE": "WAIT", "BEKLEME": "WAIT", "KATALİZÖR-BEKLE": "WAIT",
    "TUT": "HOLD", "TUTMA": "HOLD",
}


def normalize_verdict(value) -> str:
    """LLM verdict'ini dört geçerli değerden birine indirger; geçersizse boş döner."""
    if not isinstance(value, str):
        return ""
    v = value.strip().upper().replace("_", "-").replace(" ", "-")
    if v in _VALID_VERDICTS:
        return v
    if v.startswith("WAIT"):
        return "WAIT"
    if v.startswith("BUY") or v.startswith("AL-"):
        return "BUY"
    if v.startswith("SELL") or v.startswith("SAT-"):
        return "SELL"
    if v.startswith("HOLD"):
        return "HOLD"
    return _VERDICT_ALIASES.get(v, "")


def _is_transient_error(exc: BaseException) -> bool:
    """429 / 5xx / timeout / bağlantı hatalarını geçici say (M7)."""
    status = getattr(getattr(exc, "response", None), "status_code", None)
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        status = status or code
    if status in (429, 500, 502, 503, 504):
        return True
    if isinstance(exc, (requests.Timeout, requests.ConnectionError)):
        return True
    text = str(exc).lower()
    return any(tok in text for tok in (
        "429", "503", "rate limit", "timed out", "timeout",
        "connection", "jsondecodeerror", "expecting value",
    ))

async def moderator_dispatch(state: DebateState) -> dict:
    raw_ticker = state["ticker"]
    try:
        ms = await asyncio.to_thread(markets.resolve, raw_ticker)
    except markets.UnsupportedSymbolError as e:
        return {"debate_status": "failed", "error": str(e)}

    ticker = ms.symbol  # kanonik sembol (BIST: THYAO.IS)

    try:
        info = await asyncio.to_thread(fh_info, ticker, ms.market)
        has_data = bool(info) and (
            info.get("regularMarketPrice") is not None
            or bool(info.get("marketCap"))
            or bool(info.get("shortName"))
        )
        if not has_data:
            # Profil verisi alınamadıysa fiyat geçmişiyle doğrula
            from .tools import fh_history
            df = await asyncio.to_thread(fh_history, ticker, "3mo")
            if df is None or df.empty:
                return {
                    "debate_status": "failed",
                    "error": f"'{ticker}' {ms.market} piyasasında tanınan bir hisse senedi değil."
                }
    except Exception as e:
        if _is_transient_error(e):
            logger.warning(
                "Geçici sağlayıcı hatası (%s): %s — snapshot ile devam ediliyor.",
                ticker, e,
            )
        else:
            return {
                "debate_status": "failed",
                "error": f"Veri alınamadı: {redact(e)}"
            }

    # Analiz boyunca ortak snapshot (round 2'de yeniden çekilmez)
    snapshot = state.get("market_snapshot") or await data_layer.get_snapshot_async(
        ticker, ms.market
    )

    result: dict = {
        "debate_status": "running",
        "ticker": ticker,
        "market_snapshot": snapshot,
    }
    if state.get("current_round", 0) == 0:
        result["current_round"] = 1
    return result

def _compact_claims(claims, limit: int = 3) -> list:
    out = []
    for c in (claims or [])[:limit]:
        if isinstance(c, dict):
            item = {k: c.get(k) for k in ("claim", "topic", "metric", "uncertainty") if c.get(k)}
            out.append(item or str(c)[:160])
        else:
            out.append(str(c)[:160])
    return out


def _compact_evidence(evidence, limit: int = 2) -> list:
    return [str(e)[:180] for e in (evidence or [])[:limit]]


def _compact_contradictions(contradictions) -> list:
    out = []
    for c in contradictions:
        if not isinstance(c, dict):
            continue
        out.append({
            "id": c.get("contradiction_id"),
            "topic": c.get("topic"),
            "agent_a": c.get("agent_a"), "claim_a": str(c.get("claim_a") or "")[:180],
            "agent_b": c.get("agent_b"), "claim_b": str(c.get("claim_b") or "")[:180],
            "reason": str(c.get("reason") or "")[:160],
            "severity": c.get("severity"),
            "requires_debate": c.get("requires_debate"),
        })
    return out


def _compact_responses(responses) -> list:
    out = []
    for r in responses:
        if not isinstance(r, dict):
            continue
        out.append({
            "agent": r.get("agent"),
            "contradiction_ids": r.get("contradiction_ids"),
            "position_changed": r.get("position_changed"),
            "revised_position": str(r.get("revised_position") or "")[:300],
            "reasoning": str(r.get("reasoning") or "")[:200],
        })
    return out


def normalize_contradictions(raw, max_items: int = 5) -> list:
    """LLM çıktısını güvenli, yapılandırılmış çelişki listesine çevirir.

    Eski/string formatındaki girdiler ikinci turu tetiklemez (requires_debate=False).
    """
    out: list = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if len(out) >= max_items:
            break
        if isinstance(item, str):
            text = item.strip()
            if not text:
                continue
            out.append({
                "contradiction_id": f"C{len(out) + 1}",
                "topic": text,
                "agent_a": None, "claim_a": text,
                "agent_b": None, "claim_b": "",
                "reason": "Yapılandırılmamış çelişki",
                "evidence_a": [], "evidence_b": [],
                "time_horizon_a": "unknown", "time_horizon_b": "unknown",
                "severity": "low", "requires_debate": False,
            })
            continue
        if not isinstance(item, dict):
            continue
        a = str(item.get("agent_a") or "").lower().strip()
        b = str(item.get("agent_b") or "").lower().strip()
        severity = str(item.get("severity") or "low").lower()
        if severity not in ("low", "medium", "high"):
            severity = "low"
        requires = bool(item.get("requires_debate", False))
        if a not in VALID_AGENTS or b not in VALID_AGENTS or a == b:
            # İlgili ajanlar belirsizse hedefli tartışma yapılamaz
            requires = False
        out.append({
            "contradiction_id": f"C{len(out) + 1}",
            "topic": str(item.get("topic") or item.get("claim_a") or ""),
            "agent_a": a or None,
            "claim_a": str(item.get("claim_a") or ""),
            "agent_b": b or None,
            "claim_b": str(item.get("claim_b") or ""),
            "reason": str(item.get("reason") or ""),
            "evidence_a": list(item.get("evidence_a") or []),
            "evidence_b": list(item.get("evidence_b") or []),
            "time_horizon_a": item.get("time_horizon_a") or "unknown",
            "time_horizon_b": item.get("time_horizon_b") or "unknown",
            "severity": severity,
            "requires_debate": requires,
        })
    return out


async def moderator_route(state: DebateState) -> dict:
    all_round1 = [a for a in state.get("arguments", []) if a.get("round") == 1]
    round1 = [a for a in all_round1 if a.get("status") != "failed"]
    failed = [a.get("agent_name") for a in all_round1 if a.get("status") == "failed"]
    if not round1:
        return {
            "contradictions": [],
            "moderator_error": "Dört ajan da yanıt üretemedi; çelişki analizi yapılamadı.",
            "debate_phase": "moderator_done",
        }

    question = (state.get("user_question") or "").strip()
    prompt = ""
    if question:
        prompt += (
            f"KULLANICI SORUSU: {question}\n"
            "(Çelişkileri değerlendirirken bu sorunun odağını ve zaman ufkunu dikkate al; "
            "yine de farklı zaman ufukları tek başına çelişki sayılmaz.)\n\n"
        )
    prompt += "İLK TUR AJAN ANALİZLERİ:\n"
    for arg in round1:
        prompt += json.dumps({
            "agent": arg.get("agent_name"),
            "stance": arg.get("stance"),
            "time_horizon": arg.get("time_horizon"),
            "main_thesis": str(arg.get("main_thesis") or "")[:400],
            "claims": _compact_claims(arg.get("claims", [])),
            "evidence": _compact_evidence(arg.get("evidence", [])),
        }, ensure_ascii=False) + "\n"

    if failed:
        prompt += (
            f"\nYanıt üretemeyen ajanlar: {', '.join(failed)}. "
            "Bu ajanlar için çelişki üretme.\n"
        )

    prompt += _interrupts_prompt(_user_interrupts(state))
    prompt += (
        "\nYukarıdaki iddiaları içerik ve kanıt düzeyinde karşılaştır. "
        "Farklı zaman ufukları veya farklı uzmanlık alanları tek başına çelişki "
        "değildir. Yalnızca gerçek, hedefli tartışma gerektiren çelişkileri "
        "requires_debate=true ile işaretle. Yoksa boş liste dön. SADECE JSON."
    )

    messages = [
        {"role": "system", "content": MODERATOR_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    try:
        response = await llm_manager.ainvoke(
            messages, temperature=0.2, tag="moderator_route",
            max_output_tokens=1500,
        )
        data = parse_json_response(response, {"contradictions": []})
        contradictions = normalize_contradictions(data.get("contradictions", []))
        moderator_error = ""
    except Exception as e:
        logger.error("moderator contradiction detection failed: %s", e)
        contradictions = []
        moderator_error = f"Moderatör çelişki tespiti başarısız: {redact(e)}"

    return {
        "contradictions": contradictions,
        "moderator_error": moderator_error,
        "debate_phase": "moderator_done",
    }


async def targeted_round2(state: DebateState, config=None) -> dict:
    """Sadece çelişkiye dahil ajanları çalıştırır; diğerlerini çalıştırmaz."""
    contradictions = [
        c for c in state.get("contradictions", [])
        if isinstance(c, dict) and c.get("requires_debate")
    ]
    targets = [
        agent for agent in ROUND2_ORDER
        if any(agent in (c.get("agent_a"), c.get("agent_b")) for c in contradictions)
    ]
    if not targets:
        return {
            "round2_agents": [], "second_round_responses": [],
            "round2_status": "skipped", "round2_errors": [],
            "debate_phase": "round2_done",
        }

    results = await asyncio.gather(
        *(run_round2_agent(a, state, contradictions, config) for a in targets),
        return_exceptions=True,
    )

    responses, errors = [], []
    for agent, res in zip(targets, results):
        if isinstance(res, Exception):
            logger.error("round2 agent failed [%s]: %s", agent, res)
            errors.append(f"{agent}: {res}")
        else:
            responses.append(res)

    status = "completed" if not errors else ("partial" if responses else "failed")
    return {
        "round2_agents": targets,
        "second_round_responses": responses,
        "round2_status": status,
        "round2_errors": errors,
        "debate_phase": "round2_done",
    }

def _contradiction_resolution(state: DebateState) -> tuple[list, list]:
    """Her çelişkiye second-round durumunu ekler; çözülmemişleri döndürür."""
    responses = state.get("second_round_responses", []) or []
    out, unresolved = [], []
    for c in state.get("contradictions", []) or []:
        if not isinstance(c, dict):
            continue
        cid = c.get("contradiction_id")
        refs = [r for r in responses if cid in (r.get("contradiction_ids") or [])]
        if refs:
            status = "position_updated" if any(r.get("position_changed") for r in refs) else "maintained"
        else:
            status = "not_debated"
        enriched = {**c, "resolution_status": status}
        out.append(enriched)
        if c.get("requires_debate") and status != "position_updated":
            unresolved.append(enriched)
    return out, unresolved


def compute_confidence_breakdown(state: DebateState) -> dict:
    """0-100 güven skoru + bileşenler. Kalibre edilmiş olasılık DEĞİLDİR."""
    all_args = [a for a in state.get("arguments", []) if a.get("round") == 1]
    args = [a for a in all_args if a.get("status") != "failed"]
    failed_count = len(all_args) - len(args)
    n = len(args)
    if n == 0:
        return {
            "score": 0.0, "components": {},
            "note": "Başarılı ajan çıktısı yok.",
        }

    responses = state.get("second_round_responses", []) or []
    evidence_units = sum(len(a.get("evidence", [])) + len(a.get("claims", [])) for a in args)
    evidence_units += sum(len(r.get("supporting_evidence", []) or []) for r in responses)
    evidence = min(evidence_units / (n * 6), 1.0)

    stances = [a.get("stance", "neutral") for a in args]
    majority = max(stances.count("bullish"), stances.count("bearish"),
                   stances.count("neutral"), stances.count("mixed")) / n
    agreement = 0.5 + (majority - 0.5) * 0.5  # tek başına en fazla 0.75

    dq = (state.get("market_snapshot") or {}).get("data_quality") or {}
    if dq:
        quality = 1.0
        quality -= min(len(dq.get("missing_fields", [])) * 0.08, 0.40)
        if dq.get("fallback_used"):
            quality -= 0.15
        if (dq.get("price") or {}).get("is_stale"):
            quality -= 0.10
        quality -= min(len(dq.get("errors", [])) * 0.05, 0.15)
        quality = max(0.0, min(1.0, quality))
    else:
        quality = 0.4  # veri kalitesi bilinmiyor

    debatable = [c for c in state.get("contradictions", [])
                 if isinstance(c, dict) and c.get("requires_debate")]
    responses = state.get("second_round_responses", []) or []
    if debatable:
        updated = sum(
            1 for c in debatable
            if any(c.get("contradiction_id") in (r.get("contradiction_ids") or [])
                   and r.get("position_changed") for r in responses)
        )
        resolution = updated / len(debatable)
    else:
        resolution = 1.0

    if state.get("round2_status") == "failed":
        quality = max(0.0, quality - 0.10)
    if failed_count:
        quality = max(0.0, quality - min(0.10 * failed_count, 0.40))

    score = (
        evidence * 0.45 + quality * 0.30 + agreement * 0.15 + resolution * 0.10
    ) * 100
    score = round(max(0.0, min(100.0, score)), 1)

    return {
        "score": score,
        "components": {
            "evidence_strength": round(evidence * 100, 1),
            "data_quality": round(quality * 100, 1),
            "agreement": round(agreement * 100, 1),
            "contradiction_resolution": round(resolution * 100, 1),
        },
        "method": "0-100 güven skoru; istatistiksel olasılık değildir.",
        "note": "Fikir birliği tek başına yüksek güven üretmez; veri kalitesi ve "
                "çözülmemiş çelişkiler skoru etkiler.",
    }


def compute_confidence_score(state: DebateState) -> float:
    return compute_confidence_breakdown(state)["score"]

async def synthesize(state: DebateState) -> dict:
    all_round1 = [a for a in state.get("arguments", []) if a.get("round") == 1]
    round1 = [a for a in all_round1 if a.get("status") != "failed"]
    failed_agents = [a.get("agent_name") for a in all_round1 if a.get("status") == "failed"]
    agent_status = {
        a.get("agent_name"): (a.get("status") or "success") for a in all_round1
    }
    snapshot = state.get("market_snapshot") or {}
    data_quality = snapshot.get("data_quality") or {}

    if not round1:
        # Sahte rapor üretme
        return {
            "synthesis": {
                "no_report": True,
                "error": "Hiçbir ajan gerçek yanıt üretemedi; sahte rapor oluşturulmadı.",
                "agent_status": agent_status,
                "data_quality": data_quality,
            },
            "debate_status": "failed",
        }
    responses = state.get("second_round_responses", []) or []
    round2_status = state.get("round2_status") or "skipped"
    contradictions, unresolved = _contradiction_resolution(state)
    round2_performed = round2_status in ("completed", "partial") and bool(responses)

    prompt = "İLK TUR ANALİZLERİ:\n"
    for arg in round1:
        prompt += json.dumps({
            "agent": arg.get("agent_name"),
            "stance": arg.get("stance"),
            "time_horizon": arg.get("time_horizon"),
            "main_thesis": str(arg.get("main_thesis") or "")[:400],
            "claims": _compact_claims(arg.get("claims", [])),
            "evidence": _compact_evidence(arg.get("evidence", [])),
            "risks": [str(r)[:160] for r in (arg.get("risks") or [])[:2]],
        }, ensure_ascii=False) + "\n"

    prompt += "\nMODERATÖR ÇELİŞKİLERİ:\n" + json.dumps(
        _compact_contradictions(contradictions), ensure_ascii=False)
    prompt += f"\n\nİKİNCİ TUR DURUMU: {round2_status}\n"
    prompt += json.dumps(_compact_responses(responses), ensure_ascii=False)
    if not round2_performed:
        prompt += "\n(İkinci tur yapılmadı; yapılmış gibi anlatma.)"
    interrupts = _user_interrupts(state)
    if interrupts:
        prompt += _interrupts_prompt(interrupts)
        prompt += (
            "Raporda `user_objections_response` alanında her itiraza kısa, "
            "veriye dayalı bir yanıt ver.\n"
        )
    question = (state.get("user_question") or "").strip()
    if question:
        prompt += (
            f"\n\nKULLANICI SORUSU: {question}\n"
            "Kararını ve summary_one_line'ı bu soruya doğrudan yanıt verecek şekilde ver; "
            "sorudaki zaman ufkunu dikkate al ve verdict'i o ufka göre gerekçelendir."
        )
    prompt += (
        "\n\nBu verilerle 12 bölümlük nihai raporu üret. Uzlaşılan ve "
        "uzlaşılamayan noktaları ayır; çözülmemiş çelişkileri gizleme. SADECE JSON."
    )

    messages = [
        {"role": "system", "content": SYNTHESIS_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    synthesis_failed = ""
    try:
        response = await llm_manager.ainvoke(
            messages, temperature=0.3, streaming=True, tag="synthesize",
            max_output_tokens=4000,
        )
        synthesis_data = parse_json_response(response, None)
        verdict = normalize_verdict(synthesis_data.get("verdict")) if isinstance(synthesis_data, dict) else ""
        if not verdict:
            synthesis_failed = "Sentez yanıtı ayrıştırılamadı."
        else:
            synthesis_data["verdict"] = verdict
    except Exception as e:  # ajanların emeği kaybolmasın
        logger.error("synthesis_llm_failed: %s", redact(e))
        synthesis_failed = f"Sentez modeli yanıt vermedi: {redact(e)}"

    if synthesis_failed:
        synthesis_data = _fallback_synthesis(round1, synthesis_failed)

    snapshot = state.get("market_snapshot") or {}
    data_quality = snapshot.get("data_quality") or {}
    breakdown = compute_confidence_breakdown(state)

    if round2_performed:
        round2_note = synthesis_data.get("round2_note") or (
            f"İkinci tur {', '.join(r.get('agent', '') for r in responses)} "
            "ajanlarıyla gerçekleştirildi."
        )
    elif state.get("moderator_error"):
        round2_note = state["moderator_error"]
    elif round2_status == "failed":
        round2_note = "İkinci tur denendi ancak ajan yanıtı alınamadı: " + "; ".join(
            state.get("round2_errors", [])
        )
    elif any(c.get("requires_debate") for c in contradictions):
        round2_note = "İkinci tur gerekiyordu ancak çalıştırılmadı."
    else:
        round2_note = (
            "Anlamlı bir çelişki tespit edilmediği için ikinci tur yapılmadı."
        )

    first_round_summary = [{
        "agent": a.get("agent_name"),
        "stance": a.get("stance"),
        "time_horizon": a.get("time_horizon"),
        "main_thesis": a.get("main_thesis"),
        "claims": a.get("claims", []),
        "evidence": a.get("evidence", []),
        "risks": a.get("risks", []),
        "data_limitations": a.get("data_limitations", []),
    } for a in round1]

    # Ajan görünümleri LLM çıktısında istenmez; başarılı ajan tezinden doldurulur
    for key, agent in (("bull_case", "bull"), ("bear_case", "bear"),
                       ("technical_view", "technical"), ("macro_view", "macro")):
        if not synthesis_data.get(key):
            synthesis_data[key] = _agent_thesis(round1, agent)

    synthesis_data.update({
        "confidence_score": breakdown["score"],
        "confidence_breakdown": breakdown,
        "confidence_note": "Kalibre edilmiş olasılık değildir; 0-100 güven skoru.",
        "data_quality": data_quality,
        "data_sources": data_quality.get("sources", []),
        "price_info": data_quality.get("price", {}),
        "financial_metrics": snapshot.get("financial_metrics"),
        "filings": (snapshot.get("filings") or {}).get("items", []),
        "filings_meta": {
            "available": (snapshot.get("filings") or {}).get("available", False),
            "source": (snapshot.get("filings") or {}).get("source"),
            "reason": (snapshot.get("filings") or {}).get("reason"),
            "as_of": (snapshot.get("filings") or {}).get("as_of"),
            "errors": (snapshot.get("filings") or {}).get("errors", []),
        },
        "market": snapshot.get("market") or data_quality.get("market"),
        "first_round_arguments": first_round_summary,
        "second_round_responses": responses,
        "round2_performed": round2_performed,
        "round2_status": round2_status,
        "round2_errors": state.get("round2_errors", []),
        "round2_note": round2_note,
        "contradictions": contradictions,
        "unresolved_contradictions": unresolved,
        "agent_status": agent_status,
        "failed_agents": failed_agents,
        "user_interrupts": interrupts,
        "no_report": False,
    })

    synthesis_data["report_sections"] = {
        "overall": synthesis_data.get("summary_one_line", ""),
        "bull_case": synthesis_data.get("bull_case") or _agent_thesis(round1, "bull"),
        "bear_case": synthesis_data.get("bear_case") or _agent_thesis(round1, "bear"),
        "technical_view": synthesis_data.get("technical_view") or _agent_thesis(round1, "technical"),
        "macro_view": synthesis_data.get("macro_view") or _agent_thesis(round1, "macro"),
        "contradictions": contradictions,
        "second_round": responses,
        "convergence": synthesis_data.get("convergence_points", []),
        "divergence": synthesis_data.get("divergence_points", []),
        "risks": synthesis_data.get("key_risk_factors", []),
        "data_quality": data_quality,
        "conclusion": {
            "verdict": synthesis_data.get("verdict"),
            "summary": synthesis_data.get("summary_one_line"),
        },
    }

    return {
        "synthesis": synthesis_data,
        "debate_status": "completed"
    }


def _agent_thesis(round1: list, agent: str) -> str:
    for a in round1:
        if a.get("agent_name") == agent:
            return a.get("main_thesis", "")
    return ""


def _fallback_synthesis(round1: list, reason: str) -> dict:
    """Sentez LLM'i başarısız olursa raporu ajan çıktılarından kural tabanlı derler."""
    stances = [a.get("stance") for a in round1]
    bull = stances.count("bullish")
    bear = stances.count("bearish")
    if bull > bear and bull >= 2:
        verdict = "BUY" if bull >= 3 else "HOLD"
    elif bear > bull and bear >= 2:
        verdict = "SELL" if bear >= 3 else "HOLD"
    else:
        verdict = "WAIT"
    risks = []
    for a in round1:
        for r in (a.get("risks") or [])[:2]:
            risks.append({"agent": a.get("agent_name"), "point": str(r)})
    supporting = [
        {"agent": a.get("agent_name"), "point": a.get("main_thesis")}
        for a in round1 if a.get("main_thesis")
    ]
    limitations = [reason, "Bu rapor ajan çıktılarından otomatik derlenmiştir; "
                   "uzlaşma/ayrışma analizi yapılamadı."]
    for a in round1:
        limitations.extend(str(x) for x in (a.get("data_limitations") or [])[:1])
    return {
        "verdict": verdict,
        "summary_one_line": (
            f"Otomatik derleme: {bull} ajan yükseliş, {bear} ajan düşüş yönünde "
            f"görüş bildirdi ({len(round1)} başarılı ajan)."
        ),
        "convergence_points": [],
        "divergence_points": [],
        "key_supporting_arguments": supporting,
        "key_risk_factors": risks[:6],
        "what_to_watch": [],
        "resolved_points": [],
        "unresolved_points": [],
        "data_limitations": limitations,
        "round2_note": "",
        "disclaimer": "Bu eğitim amaçlıdır, yatırım tavsiyesi değildir.",
        "synthesis_fallback": True,
    }
