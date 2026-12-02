"""llm_manager için hızlı davranış testleri (gerçek API çağrısı yok)."""

import asyncio
import os

os.environ["GOOGLE_API_KEY"] = "key-1"
os.environ["GOOGLE_API_KEYS"] = "key-2,key-3"
os.environ["GEMINI_MODELS"] = "model-a,model-b"
os.environ["LLM_MAX_KEYS_PER_MODEL"] = "2"
os.environ["LLM_MAX_RETRY_AFTER"] = "0"

from app import llm_manager as lm


class FakeError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def reset():
    lm._pool = None
    lm._models = []
    lm._model_cooldown.clear()
    lm._preferred_model.clear()
    lm._global_preferred = None
    lm._sem = None


async def case_success_first():
    reset()
    calls = []

    async def fake(model, key, *a, **k):
        calls.append((model, key))
        return "OK"

    lm._call_gemini = fake
    r = await lm.ainvoke([{"role": "user", "content": "x"}], tag="t1")
    assert r == "OK"
    assert calls == [("model-a", "key-1")], calls
    print("PASS success_first")


async def case_daily_quota_fallback_model():
    reset()
    calls = []

    async def fake(model, key, *a, **k):
        calls.append((model, key))
        if model == "model-a":
            raise FakeError(429, "Quota exceeded: requests per day limit. retry_delay { seconds: 0 }")
        return "OK-B"

    lm._call_gemini = fake
    r = await lm.ainvoke([{"role": "user", "content": "x"}], tag="t2")
    assert r == "OK-B"
    # model-a için SADECE bir anahtar denenmeli (günlük kota paylaşılır)
    assert [c for c in calls if c[0] == "model-a"] == [("model-a", "key-1")], calls
    assert any(c[0] == "model-b" for c in calls), calls
    print("PASS daily_quota_fallback_model")


async def case_auth_failure_switches_key():
    reset()
    calls = []

    async def fake(model, key, *a, **k):
        calls.append((model, key))
        if key == "key-1":
            raise FakeError(401, "API key not valid")
        return "OK"

    lm._call_gemini = fake
    r = await lm.ainvoke([{"role": "user", "content": "x"}], tag="t3")
    assert r == "OK"
    assert calls == [("model-a", "key-1"), ("model-a", "key-2")], calls
    assert lm._pool.valid_count() == 2
    print("PASS auth_failure_switches_key")


async def case_invalid_request_no_switch():
    reset()
    calls = []

    async def fake(model, key, *a, **k):
        calls.append((model, key))
        raise FakeError(400, "Invalid request payload")

    lm._call_gemini = fake
    try:
        await lm.ainvoke([{"role": "user", "content": "x"}], tag="t4")
        raise AssertionError("LLMRequestError bekleniyordu")
    except lm.LLMRequestError:
        pass
    # İlk 400 "thinking bütçesi" olabilir: aynı model/anahtarla bir kez
    # bütçesiz deneme yapılır; model/anahtar değişmemeli.
    assert len(calls) == 2, calls
    assert calls[0] == calls[1] == ("model-a", "key-1"), calls
    print("PASS invalid_request_no_switch")


async def case_all_fail_unavailable():
    os.environ["LLM_MAX_KEYS_PER_MODEL"] = "1"
    reset()

    async def fake(model, key, *a, **k):
        raise FakeError(503, "Service unavailable")

    lm._call_gemini = fake
    try:
        await lm.ainvoke([{"role": "user", "content": "x"}], tag="t5")
        raise AssertionError("LLMUnavailableError bekleniyordu")
    except lm.LLMUnavailableError as e:
        assert "denendi" in str(e)
    print("PASS all_fail_unavailable")


async def main():
    await case_success_first()
    await case_daily_quota_fallback_model()
    await case_auth_failure_switches_key()
    await case_invalid_request_no_switch()
    await case_all_fail_unavailable()
    print("ALL TESTS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
