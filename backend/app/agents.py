import json
import re
import logging

from .state import DebateState, AgentArgument
from .tools import bull_tools, bear_tools, technical_tools, macro_tools
from .prompts import (
    BULL_SYSTEM_PROMPT, BEAR_SYSTEM_PROMPT,
    TECHNICAL_SYSTEM_PROMPT, MACRO_SYSTEM_PROMPT,
    ROUND2_INSTRUCTION,
)
from . import llm_manager
from .redact import redact

import asyncio

logger = logging.getLogger(__name__)

async def gather_tool_data_async(tools, ticker, snapshot=None):
    """Veriyi ortak snapshot'tan al; snapshot yoksa merkezi araç katmanına sor."""
    precomputed = (snapshot or {}).get("tool_outputs") or {}

    async def run_tool(t):
        if t.name in precomputed:
            return t.name, precomputed[t.name]
        try:
            print(f"[{ticker}] {t.name} verisi çekiliyor...")
            if t.name == "get_macro_indicators":
                res = await asyncio.to_thread(t.invoke, {})
            else:
                res = await asyncio.to_thread(t.invoke, {"ticker": ticker})
            return t.name, res
        except Exception as e:
            return t.name, {"error": str(e)}

    tasks = [run_tool(t) for t in tools]
    results_list = await asyncio.gather(*tasks)
    return {name: res for name, res in results_list}

_TRAILING_COMMA = re.compile(r",\s*([}\]])")
_STANCE_RE = re.compile(r'"stance"\s*:\s*"(bullish|bearish|neutral|mixed)"')
_FIELD_RE = r'"{field}"\s*:\s*"((?:[^"\\]|\\.)*)"'


def _load_json_lenient(text: str) -> dict | None:
    """Modelin JSON'unu kod çiti, baş/son metin ve sondaki virgüllere rağmen yükler."""
    text = text.strip()
    if "```" in text:
        fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
        if fenced:
            text = fenced.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    candidate = text[start:end + 1]
    for attempt in (candidate, _TRAILING_COMMA.sub(r"\1", candidate)):
        try:
            data = json.loads(attempt)
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            continue
    return None


def _salvage_fields(text: str) -> dict:
    """JSON tamamen bozuksa en azından tutum ve ana tezi kurtar."""
    data = {}
    m = _STANCE_RE.search(text)
    if m:
        data["stance"] = m.group(1)
    for field in ("main_thesis", "time_horizon"):
        m = re.search(_FIELD_RE.format(field=field), text)
        if m:
            data[field] = m.group(1).replace('\\"', '"')
    return data


def parse_agent_response(response, agent_name: str, round_num: int) -> AgentArgument:
    data = {}
    content = (getattr(response, "content", "") or "").strip()
    json_part = ""
    if content:
        if "---METADATA---" in content:
            spoken_part, json_part = content.split("---METADATA---", 1)
            spoken_part = spoken_part.strip()
            data = _load_json_lenient(json_part) or _salvage_fields(json_part)
            if not data.get("spoken_text"):
                data["spoken_text"] = spoken_part
        else:
            data = _load_json_lenient(content) or {"spoken_text": content}

    if not data or not data.get("main_thesis"):
        meta = getattr(response, "response_metadata", {}) or {}
        logger.warning(
            "agent_parse_incomplete agent=%s round=%s finish_reason=%s has_separator=%s "
            "salvaged=%s json_head=%r",
            agent_name, round_num, meta.get("finish_reason"),
            "---METADATA---" in content, sorted(k for k in data if k != "spoken_text"),
            json_part.strip()[:300],
        )
    if not data:
        return AgentArgument(
            agent_name=agent_name,
            round=round_num,
            stance="neutral",
            time_horizon="unknown",
            main_thesis="Analiz tamamlandı.",
            claims=[],
            evidence=[],
            risks=[],
            confidence_self=0.5,
            data_limitations=["Yanıt ayrıştırılamadı."],
            tool_calls_made=[],
            spoken_text=response.content if hasattr(response, "content") else "",
            response_to_opposing=""
        )

    return AgentArgument(
        agent_name=agent_name,
        round=round_num,
        stance=data.get("stance", "neutral"),
        time_horizon=data.get("time_horizon", "unknown"),
        main_thesis=data.get("main_thesis", ""),
        claims=data.get("claims", []),
        evidence=data.get("evidence", []),
        risks=data.get("risks", []),
        confidence_self=float(data.get("confidence_self", 0.5)),
        data_limitations=data.get("data_limitations", []),
        tool_calls_made=[],
        spoken_text=data.get("spoken_text", ""),
        response_to_opposing=data.get("response_to_opposing", ""),
        status="success",
        error="",
    )


async def create_agent_prompt(agent_name, prompt_template, tools, temperature, state: DebateState):
    snapshot = state.get("market_snapshot") or {}
    tool_data = await gather_tool_data_async(tools, state['ticker'], snapshot)
    
    history_context = ""
    if state["current_round"] > 1:
        last_round_args = [a for a in state["arguments"] if a["round"] == state["current_round"] - 1]
        opposing_args = [a for a in last_round_args if a["agent_name"] != agent_name]
        if opposing_args:
            history_context = "\n\nDiğer ajanların önceki argümanları:\n"
            for opp in opposing_args:
                history_context += f"- {opp['agent_name'].upper()}: {opp['main_thesis']}\n"
            history_context += "\nBunlara doğrudan yanıt ver."
            
    user_context = ""
    user_interrupts = [u for u in state.get("user_interrupts", []) if u.get("target") in (agent_name, "all")]
    if user_interrupts:
        user_context = "\n\nKullanıcı uyarıları (BUNU KESİNLİKLE DİKKATE AL):\n"
        for interrupt in user_interrupts:
            user_context += f"- {interrupt['message']}\n"
            
    tool_context = "\n\nARAÇLARDAN GELEN GERÇEK ZAMANLI VERİLER:\n" + json.dumps(tool_data, indent=2, ensure_ascii=False)

    data_quality = snapshot.get("data_quality")
    if data_quality:
        tool_context += (
            "\n\nVERİ KALİTESİ (source/as_of/is_fallback/eksik alanlar):\n"
            + json.dumps(data_quality, indent=2, ensure_ascii=False)
        )
        if data_quality.get("price", {}).get("is_fallback"):
            tool_context += (
                "\nDİKKAT: Fiyat canlı değil, son kapanıştır. Canlı fiyat gibi sunma."
            )
        if data_quality.get("fallback_used"):
            tool_context += (
                "\nDİKKAT: Bazı veriler fallback/statik kaynaktan geliyor; "
                "güncel veri gibi sunma ve raporda belirt."
            )
        if data_quality.get("missing_fields"):
            tool_context += (
                "\nEKSİK VERİ: " + ", ".join(data_quality["missing_fields"]) +
                " — bu alanlar hakkında kesin iddia kurma."
            )
            
    question_note = ""
    if state.get("user_question"):
        question_note = (
            "Kullanıcının sorusu analizin odağıdır: time_horizon alanını ve argümanının "
            "vurgusunu sorudaki zaman ufkuna göre seç; soruya doğrudan yanıt ver."
        )

    user_message = f"""
    Hisse Senedi: {state['ticker']}
    Soru: {state.get('user_question', '')}
    {question_note}
    Round: {state['current_round']}
    {tool_context}
    {history_context}
    {user_context}
    Argümanını verilerle destekle. Önce doğal Türkçe konuşmanı yaz (max 200 kelime), ardından tam olarak ---METADATA--- yaz ve altına JSON ekle.
    KURAL: Yukarıdaki verilerde ve haber başlıklarında geçmeyen şirket, kişi, olay ya da
    tarihsel kıyaslama (ör. başka şirketlerin skandalları) UYDURMA. Değeri null/eksik olan
    alanları "null geldi" diye anma; yalnızca "bu metrik için veri yok" de.
    """
    
    messages = [
        {"role": "system", "content": prompt_template},
        {"role": "user", "content": user_message}
    ]
    
    return messages, list(tool_data.keys())

from langchain_core.runnables import RunnableConfig

def _failed_agent_result(agent: str, round_num: int, exc: BaseException) -> dict:
    """Bir ajanın hatası diğer ajanları iptal etmesin; açık failed kaydı döndür."""
    info = llm_manager.get_last_call_info(agent)
    error_text = redact(exc)
    argument = AgentArgument(
        agent_name=agent,
        round=round_num,
        stance="neutral",
        time_horizon="unknown",
        main_thesis="",
        claims=[],
        evidence=[],
        risks=[],
        confidence_self=0.0,
        data_limitations=[error_text],
        tool_calls_made=[],
        spoken_text=f"Bu ajan yanıt üretemedi: {error_text}",
        response_to_opposing="",
        status="failed",
        error=error_text,
        llm_meta=info,
    )
    return {
        "arguments": [argument],
        "agent_errors": [{
            "agent": agent,
            "round": round_num,
            "error_type": type(exc).__name__,
            "error": error_text,
            "llm_meta": info,
        }],
    }


async def _run_agent(agent: str, system_prompt: str, tools, temperature: float,
                     state: DebateState, config: RunnableConfig) -> dict:
    messages, tools_used = await create_agent_prompt(
        agent, system_prompt, tools, temperature, state
    )
    try:
        response = await llm_manager.ainvoke(
            messages, temperature=temperature, streaming=True,
            config=config, tag=agent, max_output_tokens=3000,
        )
    except Exception as exc:  # ajan izolasyonu — graph devam eder
        logger.error("agent_failed agent=%s: %s", agent, redact(exc))
        return _failed_agent_result(agent, state["current_round"], exc)

    argument = parse_agent_response(response, agent, state["current_round"])
    argument["tool_calls_made"] = tools_used
    argument["status"] = "success"
    argument["llm_meta"] = llm_manager.get_last_call_info(agent)
    return {"arguments": [argument]}


async def bull_agent(state: DebateState, config: RunnableConfig) -> dict:
    print("[Bull] Gemini yanıtı bekleniyor...")
    return await _run_agent("bull", BULL_SYSTEM_PROMPT, bull_tools, 0.7, state, config)

async def bear_agent(state: DebateState, config: RunnableConfig) -> dict:
    print("[Bear] Gemini yanıtı bekleniyor...")
    return await _run_agent("bear", BEAR_SYSTEM_PROMPT, bear_tools, 0.5, state, config)

async def technical_agent(state: DebateState, config: RunnableConfig) -> dict:
    print("[Technical] Gemini yanıtı bekleniyor...")
    return await _run_agent("technical", TECHNICAL_SYSTEM_PROMPT, technical_tools, 0.3, state, config)

AGENT_SPECS = {
    "bull": (BULL_SYSTEM_PROMPT, bull_tools, 0.7),
    "bear": (BEAR_SYSTEM_PROMPT, bear_tools, 0.5),
    "technical": (TECHNICAL_SYSTEM_PROMPT, technical_tools, 0.3),
    "macro": (MACRO_SYSTEM_PROMPT, macro_tools, 0.4),
}


def _extract_json(response) -> dict:
    content = getattr(response, "content", "") or ""
    if "---METADATA---" not in content:
        raise ValueError("round2: ---METADATA--- ayırıcısı yok")
    part = content.split("---METADATA---", 1)[1]
    data = _load_json_lenient(part)
    if data is None:
        raise ValueError("round2: JSON ayrıştırılamadı")
    return data


async def run_round2_agent(agent_name: str, state: DebateState,
                           contradictions: list, config=None) -> dict:
    """Tek bir ajan için hedefli ikinci tur yanıtı üretir.

    Sahte çıktı üretmez: LLM hatası / ayrıştırma hatası yukarı fırlatılır.
    """
    if agent_name not in AGENT_SPECS:
        raise ValueError(f"bilinmeyen ajan: {agent_name}")

    own = next(
        (a for a in state.get("arguments", [])
         if a.get("round") == 1 and a.get("agent_name") == agent_name),
        None,
    )
    relevant = [
        c for c in contradictions
        if agent_name in (c.get("agent_a"), c.get("agent_b"))
    ]
    if not relevant:
        raise ValueError(f"{agent_name} için ilgili çelişki yok")

    opponent_view = []
    for c in relevant:
        is_a = c.get("agent_a") == agent_name
        opponent_view.append({
            "contradiction_id": c.get("contradiction_id"),
            "topic": c.get("topic"),
            "my_claim": c.get("claim_a") if is_a else c.get("claim_b"),
            "opponent": c.get("agent_b") if is_a else c.get("agent_a"),
            "opponent_claim": c.get("claim_b") if is_a else c.get("claim_a"),
            "opponent_evidence": c.get("evidence_b") if is_a else c.get("evidence_a"),
            "reason": c.get("reason"),
            "severity": c.get("severity"),
        })

    snapshot = state.get("market_snapshot") or {}
    sys_prompt, tool_set, temperature = AGENT_SPECS[agent_name]
    tool_data = await gather_tool_data_async(tool_set, state["ticker"], snapshot)
    data_quality = snapshot.get("data_quality") or {}

    user_message = (
        f"Hisse Senedi: {state['ticker']}\n"
        f"Soru: {state.get('user_question', '')}\n"
        "(Yanıtında kullanıcının sorusunu ve zaman ufkunu gözet.)\n\n"
        "SENİN İLK TUR POZİSYONUN:\n"
        + json.dumps({
            "stance": (own or {}).get("stance"),
            "time_horizon": (own or {}).get("time_horizon"),
            "main_thesis": (own or {}).get("main_thesis"),
            "claims": (own or {}).get("claims", []),
            "evidence": (own or {}).get("evidence", []),
            "data_limitations": (own or {}).get("data_limitations", []),
        }, indent=2, ensure_ascii=False)
        + "\n\nSANA YÖNELTİLEN ÇELİŞKİLER:\n"
        + json.dumps(opponent_view, indent=2, ensure_ascii=False)
        + "\n\nORTAK VERİ SNAPSHOT'I (aynı analiz, aynı veri):\n"
        + json.dumps(tool_data, indent=2, ensure_ascii=False)
        + "\n\nVERİ KALİTESİ:\n"
        + json.dumps(data_quality, indent=2, ensure_ascii=False)
    )

    messages = [
        {"role": "system", "content": sys_prompt + "\n" + ROUND2_INSTRUCTION},
        {"role": "user", "content": user_message},
    ]
    response = await llm_manager.ainvoke(
        messages, temperature=temperature, streaming=False,
        config=config, tag=f"round2_{agent_name}", max_output_tokens=2500,
    )

    data = _extract_json(response)
    responding_to = sorted({
        (c.get("agent_b") if c.get("agent_a") == agent_name else c.get("agent_a"))
        for c in relevant
    } - {None, agent_name})

    return {
        "agent": agent_name,
        "round": 2,
        "responding_to": data.get("responding_to") or responding_to,
        "contradiction_ids": data.get("contradiction_ids")
        or [c.get("contradiction_id") for c in relevant],
        "original_position": data.get("original_position")
        or (own or {}).get("main_thesis", ""),
        "counter_argument": data.get("counter_argument", ""),
        "supporting_evidence": data.get("supporting_evidence", []),
        "revised_position": data.get("revised_position")
        or (own or {}).get("main_thesis", ""),
        "position_changed": bool(data.get("position_changed", False)),
        "reasoning": data.get("reasoning", ""),
        "confidence": float(data.get("confidence_self", (own or {}).get("confidence_self", 0.5))),
        "data_limitations": data.get("data_limitations", []),
        "spoken_text": data.get("spoken_text", ""),
        "llm_meta": llm_manager.get_last_call_info(agent_name),
    }


async def macro_agent(state: DebateState, config: RunnableConfig) -> dict:
    print("[Macro] Gemini yanıtı bekleniyor...")
    return await _run_agent("macro", MACRO_SYSTEM_PROMPT, macro_tools, 0.4, state, config)
