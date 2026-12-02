"""Akıllı ücretsiz model hiyerarşisi ve anahtar rotasyonu testleri (mock)."""

import asyncio
import os

os.environ["GOOGLE_API_KEY"] = "k1"
os.environ["GOOGLE_API_KEYS"] = "k2,k3,k4,k5"
os.environ["GEMINI_MODELS"] = "model-top,model-mid,model-low"
os.environ["LLM_MAX_KEYS_PER_MODEL"] = "2"
os.environ["LLM_MAX_RETRY_AFTER"] = "5"
os.environ["GEMINI_MAX_CONCURRENCY"] = "4"

import app.llm_manager as lm


class E(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def reset():
    lm._pool = None
    lm._models = []
    lm._model_cooldown.clear()
    lm._preferred_model.clear()
    lm._global_preferred = None
    lm._last_call_info.clear()
    lm._sem = None


def fake_runner(behaviour):
    calls = []

    async def fake(model, key, *a, **k):
        calls.append((model, key))
        result = behaviour(model, key, len(calls))
        if isinstance(result, Exception):
            raise result
        return result

    return fake, calls


def run(tag, behaviour):
    reset()
    fake, calls = fake_runner(behaviour)
    lm._call_gemini = fake
    result = asyncio.get_event_loop().run_until_complete(
        lm.ainvoke([{"role": "user", "content": "x"}], tag=tag)
    )
    return result, calls


def test_strongest_success():
    result, calls = run("t1", lambda m, k, n: "OK")
    assert result == "OK"
    assert calls == [("model-top", "k1")], calls
    print("PASS strongest_model_success")


def test_404_skips_to_next_model():
    def behave(model, key, n):
        if model == "model-top":
            return E(404, "404 NOT_FOUND: model is not found for API version")
        return "OK-MID"

    result, calls = run("t2", behave)
    assert result == "OK-MID"
    assert [m for m, _ in calls] == ["model-top", "model-mid"], calls
    print("PASS 404_single_key_then_next_model")


def test_429_rate_rotates_key():
    def behave(model, key, n):
        if key == "k1":
            return E(429, "429 RESOURCE_EXHAUSTED retry_delay { seconds: 1 }")
        return "OK-K2"

    result, calls = run("t3", behave)
    assert result == "OK-K2"
    assert calls[:2] == [("model-top", "k1"), ("model-top", "k2")], calls
    print("PASS 429_key_rotation")


def test_429_daily_falls_to_next_model():
    def behave(model, key, n):
        if model == "model-top":
            return E(429, "Quota exceeded: requests per day. retry_delay { seconds: 0 }")
        return "OK-MID"

    result, calls = run("t4", behave)
    assert result == "OK-MID"
    assert [m for m, _ in calls] == ["model-top", "model-mid"], calls
    print("PASS 429_daily_model_fallback")


def test_api_key_invalid_rotates_key():
    def behave(model, key, n):
        if key == "k1":
            return E(400, "400 INVALID_ARGUMENT: API key not valid. [reason: API_KEY_INVALID]")
        return "OK-K2"

    result, calls = run("t5", behave)
    assert result == "OK-K2"
    assert calls == [("model-top", "k1"), ("model-top", "k2")], calls
    assert lm.get_last_call_info("t5")["key_index"] == 2
    print("PASS api_key_invalid_rotates_key")


def test_all_keys_fail_then_next_model():
    def behave(model, key, n):
        if model == "model-top":
            return E(403, "403 PERMISSION_DENIED")
        return "OK-MID"

    result, calls = run("t6", behave)
    assert result == "OK-MID"
    models = [m for m, _ in calls]
    assert models == ["model-top", "model-top", "model-mid"], calls
    assert len({k for _, k in calls}) == 3, calls
    print("PASS all_keys_fail_next_model")


def test_free_list_order_and_no_paid():
    assert lm.FREE_GEMINI_MODELS[0] == "gemini-4-hydrogen"
    assert "gemini-2.5-flash" in lm.FREE_GEMINI_MODELS
    assert not (set(lm.FREE_GEMINI_MODELS) & lm.PAID_GEMINI_MODELS)
    for paid in ("gemini-4-carbon", "gemini-4-argon", "gemini-4-neon",
                 "gemini-3.1-pro-preview"):
        assert paid in lm.PAID_GEMINI_MODELS

    # Env ücretli model eklerse filtrelenir
    old = os.environ["GEMINI_MODELS"]
    os.environ["GEMINI_MODELS"] = "gemini-4-carbon,model-x"
    reset()
    lm._ensure_settings()
    assert lm._models == ["model-x"], lm._models
    os.environ["GEMINI_MODELS"] = old
    reset()
    print("PASS free_list_no_paid_models")


def test_preferred_model_kept():
    def first(model, key, n):
        if model == "model-top":
            return E(500, "500 Internal error")
        return "OK-MID"

    result, calls = run("bull", first)
    assert result == "OK-MID"

    # top model cooldown yok; tercih edilen model mid olmalı
    def second(model, key, n):
        return f"OK-{model}"

    lm._pool = None
    lm._models = []
    lm._sem = None
    lm._call_gemini = fake_runner(second)[0]
    result2 = asyncio.get_event_loop().run_until_complete(
        lm.ainvoke([{"role": "user", "content": "x"}], tag="bull")
    )
    assert result2 == "OK-model-mid", result2
    print("PASS preferred_model_kept")


def test_all_models_fail_controlled():
    def behave(model, key, n):
        return E(404, "404 NOT_FOUND model not found")

    reset()
    fake, calls = fake_runner(behave)
    lm._call_gemini = fake
    try:
        asyncio.get_event_loop().run_until_complete(
            lm.ainvoke([{"role": "user", "content": "x"}], tag="t7")
        )
        raise AssertionError("LLMUnavailableError bekleniyordu")
    except lm.LLMUnavailableError as e:
        assert "denendi" in str(e)
    # her model için tek anahtar (404 sonrası anahtar dönmez)
    assert [m for m, _ in calls] == ["model-top", "model-mid", "model-low"], calls
    print("PASS all_models_fail_controlled")


def test_concurrent_agents_key_rotation():
    reset()
    fake, calls = fake_runner(lambda m, k, n: "OK")
    lm._call_gemini = fake

    async def go():
        return await asyncio.gather(*[
            lm.ainvoke([{"role": "user", "content": "x"}], tag=f"agent{i}")
            for i in range(4)
        ])

    results = asyncio.get_event_loop().run_until_complete(go())
    assert results == ["OK"] * 4
    indices = [c[1] for c in calls]
    assert len(indices) == 4
    assert len(set(indices)) == 4, indices  # aynı anahtar aynı anda iki kez seçilmedi
    print("PASS concurrent_keys_safe")


def main():
    test_strongest_success()
    test_404_skips_to_next_model()
    test_429_rate_rotates_key()
    test_429_daily_falls_to_next_model()
    test_api_key_invalid_rotates_key()
    test_all_keys_fail_then_next_model()
    test_free_list_order_and_no_paid()
    test_preferred_model_kept()
    test_all_models_fail_controlled()
    test_concurrent_agents_key_rotation()
    print("ALL LLM HIERARCHY TESTS PASSED")


if __name__ == "__main__":
    main()
