# BorsaMeclisi

NASDAQ hisselerini dört yapay zekâ ajanının tartışmasıyla inceleyen bir yatırım
araştırması platformu. Ajanlar birbirinden bağımsız görüş üretir; moderatör
gerçek çelişkileri tespit eder; yalnızca gerektiğinde hedefli bir ikinci tur
yürütülür ve nihai araştırma raporu oluşturulur.



## Özellikler

- **NASDAQ analizi:** sembol çözümleme ve sağlayıcı yönlendirmesi
- **Kullanıcı itirazı:** analiz sırasında bir ajana itiraz yazılabilir; moderatör ve sentez değerlendirir
- **Portföy:** hisse ekleme, canlı fiyat, hızlı sinyal ve tek tıkla analiz
- **Dört ajan:** Bull (yükseliş), Bear (düşüş), Technical (teknik), Macro (makro)
- **Ortak veri snapshot'ı:** aynı analizde tüm ajanlar aynı veriyi kullanır
- **Moderatör:** yapılandırılmış çelişki tespiti; farklı zaman ufukları tek başına
  çelişki sayılmaz
- **Hedefli ikinci tur:** yalnızca çelişkiye dahil ajanlar çalışır
- **Sentez raporu:** karar, uzlaşılan/uzlaşılmayan noktalar, riskler, veri kalitesi
- **SEC 10-K finansal özeti:** işletme nakit akışı, capex ve serbest nakit akışı
  (FCF = OCF − capex), dönem ve bildirim tarihiyle birlikte
- **Güven skoru:** yalnızca nihai raporda; kalibre edilmiş olasılık değildir
- **WebSocket canlı akışı** ve bağlantı koparsa aynı oturumun replay'i
- **Telegram'dan rapor alma:** kullanıcı butona basmadan mesaj gönderilmez
- **Dark / Light / System** tema

## Mimari

```
frontend/               React + TypeScript + Vite + Tailwind
backend/                FastAPI + LangGraph
  app/agents.py         Dört ajan ve LLM çağrıları
  app/moderator.py      Çelişki tespiti, hedefli 2. tur, sentez
  app/graph.py          LangGraph akışı
  app/data_layer.py     Merkezi veri snapshot'ı (paralel sağlayıcı toplama)
  app/llm_manager.py    Gemini model/anahtar fallback yönetimi
  app/providers.py      Finnhub, SEC EDGAR, FRED, NewsAPI adaptörleri
  app/markets.py        Piyasa/sembol çözümleme
  app/debate_sessions.py WebSocket kopmalarına dayanıklı oturumlar
```

Akış:

```
Veri snapshot → 4 ajan (paralel) → Moderatör çelişki tespiti
→ (gerekiyorsa yalnız ilgili ajanlarla 2. tur) → Sentez raporu
```

## Kurulum

> **Python 3.11 veya 3.12 gerekir.** Python 3.13+ ile `pandas==2.2.3` ve
> `pydantic==2.9.2` kurulamaz. Node.js 18+ gerekir.

### Hızlı başlatma

- **macOS / Linux:** `./start.sh` — venv'i (gerekirse) kurar, backend ve frontend'i başlatır.
- **Windows:** `start.bat` — önce aşağıdaki backend kurulumunu bir kez yapın.

Her iki yol da önce `backend/.env` dosyasının doldurulmuş olmasını bekler.

### Backend (Windows)

```powershell
cd backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env
# .env içindeki anahtarları doldurun
uvicorn app.main:app --reload --port 8000
```

### Backend (macOS / Linux)

```bash
cd backend
python3.12 -m venv venv
./venv/bin/pip install -r requirements.txt
cp .env.example .env   # anahtarları doldurun
./venv/bin/uvicorn app.main:app --reload --port 8000
```

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

- Frontend: http://localhost:5174
- Backend: http://localhost:8000

Kök dizinden `start.bat` ile ikisi birlikte açılabilir.

## Ortam değişkenleri

`.env.example` dosyasını kopyalayın. Başlıca değişkenler:

| Değişken | Zorunlu | Açıklama |
|---|---|---|
| `GOOGLE_API_KEY` / `GOOGLE_API_KEYS` | Evet (en az biri) | Gemini anahtar havuzu |
| `GEMINI_MODELS` | Önerilir | Model öncelik listesi |
| `FINNHUB_API_KEY` | Önerilir | NASDAQ fiyat/profil/metrik |
| `SEC_EDGAR_USER_AGENT` | Önerilir | SEC EDGAR erişimi (iletişim bilgisi) |
| `FRED_API_KEY` | Opsiyonel | ABD makro verisi |
| `NEWS_API_KEY` | Opsiyonel | Haber akışı |
| `TELEGRAM_BOT_TOKEN` | Opsiyonel | Telegram botu |
| `TELEGRAM_CHAT_ID` | Opsiyonel | Varsayılan gönderim sohbeti |
| `CORS_ORIGINS` | Evet | İzinli frontend origin'leri |
| `TELEGRAM_WEBHOOK_SECRET` | Opsiyonel | Webhook modu için gizli anahtar; tanımlı değilse webhook kapalıdır (yerelde polling kullanılır) |
| `DATABASE_URL` | Opsiyonel | SQLite yolu |

> Gerçek anahtarları repoya eklemeyin. `.env` Git tarafından yok sayılır.

## Veri kaynakları

- **Finnhub:** NASDAQ fiyat, profil ve desteklenen metrikler
- **SEC EDGAR:** bildirimler (10-K / 10-Q / 8-K) ve 10-K XBRL'den FCF
- **FRED:** ABD makro göstergeleri
- **NewsAPI / Finnhub News:** haber akışı
- **yfinance:** tarihsel fiyat verisi (resmî olmayan kaynak)

Finnhub ücretsiz planında desteklenmeyen endpoint'ler (ör. `price-target`) 403
dönebilir; rapor bunu kısmi veri olarak işaretler, analiz durmaz. FCF Finnhub
metriğinde bulunmadığı için SEC 10-K verisinden hesaplanır.

## Testler

```powershell
cd backend
.\venv\Scripts\python.exe test_llm_hierarchy.py
.\venv\Scripts\python.exe test_agent_isolation.py
.\venv\Scripts\python.exe test_debate_engine.py
.\venv\Scripts\python.exe test_debate_sessions.py
.\venv\Scripts\python.exe test_data_layer.py
.\venv\Scripts\python.exe test_providers.py
.\venv\Scripts\python.exe test_markets.py
.\venv\Scripts\python.exe test_llm_manager.py
.\venv\Scripts\python.exe test_graph_routing.py
.\venv\Scripts\python.exe test_quote_fallback.py
.\venv\Scripts\python.exe test_connection.py
.\venv\Scripts\python.exe test_security.py
.\venv\Scripts\python.exe test_telegram.py
.\venv\Scripts\python.exe test_telegram_flow.py
.\venv\Scripts\python.exe test_telegram_report.py
.\venv\Scripts\python.exe test_final_fixes.py

cd ..\frontend
npx tsc -b
npm run build
```

## Gemini fallback

Ücretsiz model listesi öncelik sırasıyla denenir. `API_KEY_INVALID`, 401/403,
404 (proje bazlı erişim ayrımıyla), 429 ve 5xx hataları ayrı sınıflandırılır;
anahtar havuzu güvenli şekilde döner. Ücretli modele otomatik geçiş yapılmaz.
Ajan bazında başarılı model hatırlanır.

## Sınırlamalar

- Ücretsiz Gemini katmanında kota model/proje bazlıdır; yoğun kullanımda 429/503
  görülebilir.
- `gemini-2.5-flash` deprecated olabilir; model listesi `.env` üzerinden
  güncellenebilir.
- FCF, şirketin son yıllık 10-K dönemine aittir; TTM değildir.
- yfinance resmî olmayan bir kaynaktır; rate limit ve gecikme olabilir.
- Finnhub ücretsiz planında bazı endpoint'ler 403 döner.
- Güven skoru istatistiksel olasılık değildir.

## Yasal Uyarı

BorsaMeclisi eğitim amaçlıdır. Ürettiği çıktılar yatırım tavsiyesi değildir.
Yatırım kararlarınızı kendi araştırmanız ve lisanslı bir danışmanla
değerlendirin.
