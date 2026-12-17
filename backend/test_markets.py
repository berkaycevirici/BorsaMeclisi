"""markets.py davranış testleri (ağ erişimi gerekmez)."""

from app import markets, cache_utils


def det(market=None, *, crypto=False, error=False, found=None):
    m = frozenset({market}) if market else frozenset()
    if found is None:
        found = bool(m) or crypto
    return markets.Detection(
        markets=m, crypto=crypto, provider_error=error, found=found
    )


def expect_error(raw, **kw):
    try:
        markets.resolve(raw, **kw)
        raise AssertionError(f"{raw} için hata bekleniyordu")
    except markets.UnsupportedSymbolError:
        pass


def test_resolution():
    # NASDAQ
    ms = markets.resolve("NVDA", detect=lambda s: det(markets.NASDAQ))
    assert ms.market == markets.NASDAQ and ms.symbol == "NVDA", ms
    assert ms.provider == "finnhub"
    print("PASS nasdaq_resolve")

    # BIST (uzantılı)
    ms = markets.resolve("THYAO.IS", detect=lambda s: det(markets.BIST))
    assert ms.market == markets.BIST and ms.symbol == "THYAO.IS", ms
    assert ms.provider == "yfinance"
    print("PASS bist_suffix")

    # BIST (uzantısız, tespit ile) -> .IS eklenir
    ms = markets.resolve("EREGL", detect=lambda s: det(markets.BIST))
    assert ms.market == markets.BIST and ms.symbol == "EREGL.IS", ms
    print("PASS bist_auto_suffix")

    # Açık önekler + seçilen piyasada doğrulama
    assert markets.resolve("NASDAQ:AAPL", detect=lambda s: det(markets.NASDAQ)).symbol == "AAPL"
    assert markets.resolve("BIST:ASELS", detect=lambda s: det(markets.BIST)).symbol == "ASELS.IS"
    print("PASS prefixes")

    # NASDAQ sembolü .IS taşımaz
    ms = markets.resolve("AAPL", detect=lambda s: det(markets.NASDAQ))
    assert not ms.symbol.endswith(".IS"), ms
    print("PASS nasdaq_no_is")

    # NASDAQ sembolü .IS ile BIST'e kaçamaz
    expect_error("MSFT.IS", detect=lambda s: det(markets.NASDAQ))
    print("PASS nasdaq_is_rejected")

    # .IS açık piyasa bilgisidir: sağlayıcı hatasında BIST kabul edilir
    ms = markets.resolve("THYAO.IS", detect=lambda s: det(error=True))
    assert ms.market == markets.BIST and ms.symbol == "THYAO.IS"
    print("PASS bist_suffix_on_provider_error")

    # H3: açık önek, tek kelime kripto yanlış pozitifini aşar
    ms = markets.resolve("NASDAQ:LINK", detect=lambda s: det(markets.NASDAQ, crypto=True))
    assert ms.market == markets.NASDAQ and ms.symbol == "LINK", ms
    ms = markets.resolve("NASDAQ:COMP", detect=lambda s: det(markets.NASDAQ, crypto=True))
    assert ms.market == markets.NASDAQ and ms.symbol == "COMP", ms
    print("PASS explicit_prefix_beats_crypto_wordlist")

    # Yanlış piyasa öneki reddedilir
    expect_error("NASDAQ:THYAO", detect=lambda s: det(markets.BIST))
    print("PASS explicit_wrong_market_rejected")

    # Önek + sembol bulunamadı
    expect_error("NASDAQ:ZZZZ", detect=lambda s: det())
    print("PASS explicit_not_found")

    # Geçersiz semboller
    for raw in ["", "!!!", "TOOLONGSYMBOL", "1234"]:
        expect_error(raw)
    print("PASS invalid_symbols")

    # Kripto reddi (çift formatı - ağ gerekmez)
    for raw in ["BTCUSDT", "BTC-USD", "ETH/USDT", "SOLTRY", "BTC/TRY"]:
        expect_error(raw)
    # Tek kelime kripto: tespit sonucu kripto ise
    expect_error("BTC", detect=lambda s: det(crypto=True))
    # Sağlayıcı hatasında bilinen kripto tabanı reddedilir
    expect_error("BTC", detect=lambda s: det(error=True))
    print("PASS crypto_rejected")


def test_no_default_market():
    # H1: tespit başarısızsa NASDAQ/BIST varsayılmaz
    try:
        markets.resolve("THYAO", detect=lambda s: det(error=True))
        raise AssertionError("sağlayıcı hatasında hata bekleniyordu")
    except markets.UnsupportedSymbolError as e:
        assert "doğrulanamıyor" in str(e), str(e)

    try:
        markets.resolve("THYAO", detect=lambda s: det())
        raise AssertionError("tanınmayan sembolde hata bekleniyordu")
    except markets.UnsupportedSymbolError as e:
        assert "tanınan" in str(e), str(e)

    # Ambiguous (iki piyasada da var)
    two = markets.Detection(
        markets=frozenset({markets.NASDAQ, markets.BIST}), found=True
    )
    try:
        markets.resolve("XYZ", detect=lambda s: two)
        raise AssertionError("belirsiz sembolde hata bekleniyordu")
    except markets.UnsupportedSymbolError as e:
        assert "hem NASDAQ hem BIST" in str(e), str(e)
    print("PASS no_default_market")


class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def test_detection_cache():
    cache_utils._cache.clear()
    calls = {"n": 0}

    def fake_get(*a, **k):
        calls["n"] += 1
        return _FakeResp({"quotes": [
            {"symbol": "NVDA", "quoteType": "EQUITY", "exchange": "NMS"}
        ]})

    orig = markets.requests.get
    markets.requests.get = fake_get
    try:
        d1 = markets._detect_market("NVDA")
        d2 = markets._detect_market("NVDA")
        assert d1.markets == d2.markets == frozenset({markets.NASDAQ})
        assert calls["n"] == 1, f"cache çalışmadı: {calls}"
    finally:
        markets.requests.get = orig
    print("PASS success_detection_cached")

    # Geçici hata negatif cache'lenmemeli
    cache_utils._cache.clear()
    calls["n"] = 0

    def bad_get(*a, **k):
        calls["n"] += 1
        raise ConnectionError("boom")

    markets.requests.get = bad_get
    try:
        e1 = markets._detect_market("NVDA")
        e2 = markets._detect_market("NVDA")
        assert e1.provider_error and e2.provider_error
        assert calls["n"] == 2, f"geçici hata cache'lenmiş olabilir: {calls}"
    finally:
        markets.requests.get = orig
    print("PASS provider_error_not_negative_cached")

    # Bulunamadı kısa süre cache'lenir
    cache_utils._cache.clear()
    calls["n"] = 0

    def empty_get(url, *a, **k):
        # Yalnızca arama isteklerini say; boş aramadan sonra chart yedeği de
        # sorgulanır (o da boş döner), ikinci çağrı tamamen cache'ten gelmeli.
        if "search" in url:
            calls["n"] += 1
        return _FakeResp({"quotes": []})

    markets.requests.get = empty_get
    try:
        n1 = markets._detect_market("ZZZZ")
        n2 = markets._detect_market("ZZZZ")
        assert not n1.found and not n2.found
        assert calls["n"] == 1, f"not-found cache çalışmadı: {calls}"
    finally:
        markets.requests.get = orig
        cache_utils._cache.clear()
    print("PASS not_found_short_cached")


def main():
    test_resolution()
    test_no_default_market()
    test_detection_cache()
    print("ALL MARKET TESTS PASSED")


if __name__ == "__main__":
    main()
