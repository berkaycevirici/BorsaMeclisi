# BorsaMeclisi

NASDAQ ve BIST hisselerini dört yapay zekâ ajanının tartışmasıyla inceleyen bir
yatırım araştırması platformu. Ajanlar birbirinden bağımsız görüş üretir;
moderatör gerçek çelişkileri tespit eder; yalnızca gerektiğinde hedefli bir
ikinci tur yürütülür ve nihai araştırma raporu oluşturulur.

## Özellikler

- **İki piyasa:** NASDAQ ve BIST (sembol çözümleme ve `.IS` uzantısı otomatik)
- **Dört ajan:** Bull (yükseliş), Bear (düşüş), Technical (teknik), Macro (makro)
- **Ortak veri snapshot'ı:** aynı analizde tüm ajanlar aynı veriyi kullanır
- **Moderatör:** yapılandırılmış çelişki tespiti; farklı zaman ufukları tek başına
  çelişki sayılmaz
- **Hedefli ikinci tur:** yalnızca çelişkiye dahil ajanlar çalışır
- **Sentez raporu:** karar, uzlaşılan/uzlaşılmayan noktalar, riskler, veri kalitesi
- **Güven skoru:** 0–100; kalibre edilmiş olasılık değildir
- **WebSocket ile canlı akış** ve bağlantı koparsa oturum replay'i
- **Telegram'dan rapor alma:** kullanıcı butona basmadan mesaj gönderilmez
- **Dark / Light / System** tema
- NASDAQ/BIST için ayrı veri sağlayıcı yönlendirmesi

## Mimari

frontend/          React + TypeScript + Vite + Tailwind
backend/           FastAPI + LangGraph
  app/agents.py         Dört ajan ve LLM çağrıları
  app/moderator.py      Çelişki tespiti, hedefli 2. tur, sentez
  app/graph.py          LangGraph akışı
  app/data_layer.py     Merkezi veri snapshot'ı
  app/llm_manager.py    Gemini model/anahtar fallback yönetimi
  app/providers.py      SEC/KAP/EVDS/FRED/haber adaptörleri
  app/markets.py        NASDAQ/BIST sembol çözümleme
  app/debate_sessions.py WebSocket kopmalarına dayanıklı oturumlar

Akış:

Veri snapshot → 4 ajan (paralel) → Moderatör çelişki tespiti
→ (gerekiyorsa yalnız ilgili ajanlarla 2. tur) → Sentez raporu

## Kurulum

### Backend

```powershell
cd backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env
# .env içindeki anahtarları doldurun
uvicorn app.main:app --reload --port 8000

Frontend

cd frontend
npm install
npm run dev

Frontend: http://localhost:5174
Backend: http://localhost:8000

Kök dizinden start.bat ile ikisi birlikte açılabilir.

Ortam değişkenleri

.env.example dosyasını kopyalayın. Başlıca değişkenler:

┌──────────────────────────────────┬───────────────────┬───────────────────────────────────┐
│             Değişken             │      Zorunlu      │             Açıklama              │
├──────────────────────────────────┼───────────────────┼───────────────────────────────────┤
│ GOOGLE_API_KEY / GOOGLE_API_KEYS │ Evet (en az biri) │ Gemini anahtar havuzu             │
├──────────────────────────────────┼───────────────────┼───────────────────────────────────┤
│ GEMINI_MODELS                    │ Önerilir          │ Model öncelik listesi             │
├──────────────────────────────────┼───────────────────┼───────────────────────────────────┤
│ FINNHUB_API_KEY                  │ Önerilir          │ NASDAQ fiyat/profil               │
├──────────────────────────────────┼───────────────────┼───────────────────────────────────┤
│ FRED_API_KEY                     │ Opsiyonel         │ ABD makro verisi                  │
├──────────────────────────────────┼───────────────────┼───────────────────────────────────┤
│ NEWS_API_KEY                     │ Opsiyonel         │ Haber akışı                       │
├──────────────────────────────────┼───────────────────┼───────────────────────────────────┤
│ SEC_EDGAR_USER_AGENT             │ Opsiyonel         │ SEC erişimi için iletişim bilgisi │
├──────────────────────────────────┼───────────────────┼───────────────────────────────────┤
│ TELEGRAM_BOT_TOKEN               │ Opsiyonel         │ Telegram botu                     │
├──────────────────────────────────┼───────────────────┼───────────────────────────────────┤
│ TELEGRAM_CHAT_ID                 │ Opsiyonel         │ Varsayılan gönderim sohbeti       │
├──────────────────────────────────┼───────────────────┼───────────────────────────────────┤
│ KAP_API_URL                      │ Opsiyonel         │ KAP adaptörü (varsa)              │
├──────────────────────────────────┼───────────────────┼───────────────────────────────────┤
│ EVDS_API_KEY / EVDS_SERIES       │ Opsiyonel         │ TCMB EVDS                         │
├──────────────────────────────────┼───────────────────┼───────────────────────────────────┤
│ CORS_ORIGINS                     │ Evet              │ İzinli frontend origin'leri       │
├──────────────────────────────────┼───────────────────┼───────────────────────────────────┤
│ DATABASE_URL                     │ Opsiyonel         │ SQLite yolu                       │
└──────────────────────────────────┴───────────────────┴───────────────────────────────────┘

Gerçek anahtarları repoya eklemeyin. .env git tarafından yok sayılır.

Veri kaynakları

- NASDAQ: Finnhub (fiyat/profil/metrik), SEC EDGAR (bildirimler), FRED
  (makro), NewsAPI / Finnhub News
- BIST: yfinance (resmî olmayan; fiyat/geçmiş), KAP (yapılandırılırsa),
  TCMB EVDS (anahtar gerekir), haberler
- KAP ve EVDS aktif değilse rapor bunu "eksik veri" olarak işaretler;
  sahte veri üretilmez.

Testler

cd backend
.\venv\Scripts\python.exe test_llm_hierarchy.py
.\venv\Scripts\python.exe test_agent_isolation.py
.\venv\Scripts\python.exe test_debate_engine.py
.\venv\Scripts\python.exe test_data_layer.py
.\venv\Scripts\python.exe test_connection.py
# ... backend/test_*.py

cd ..\frontend
npx tsc -b
npm run build

Gemini fallback

Ücretsiz model listesi güçlüden zayıfa denenir. 404 (proje bazlı erişim),
API_KEY_INVALID, 401/403, 429 ve 5xx hataları ayrı sınıflandırılır; anahtar
havuzu güvenli şekilde döner. Ücretli modele otomatik geçiş yapılmaz.

Sınırlamalar

- Ücretsiz Gemini katmanında dakikalık kot lar model/proje bazlıdır; yoğun
  kullanımda 429/503 görülebilir.
- gemini-2.5-flash deprecated olabilir; model listesi .env üzerinden
  güncellenebilir.
- yfinance resmî olmayan bir kaynaktır; rate limit ve gecikme olabilir.
- KAP için genel erişimli resmî API bulunmuyor; adaptör yapılandırma gerektirir.
- Finnhub ücretsiz planında bazı endpoint'ler 403 döner; rapor bunu kısmi veri
  olarak işaretler.
- Güven skoru istatistiksel olasılık değildir.

Yasal Uyarı

BorsaMeclisi eğitim amaçlıdır. Ürettiği çıktılar yatırım tavsiyesi değildir.
Yatırım kararlarınızı kendi araştırmanız ve lisanslı bir danışmanla
değerlendirin.
