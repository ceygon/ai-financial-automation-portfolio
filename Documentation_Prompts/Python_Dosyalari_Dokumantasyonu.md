# 📚 Python Dosyaları Dokümantasyonu

Bu dokümanda workspace'inizdeki tüm Python dosyalarının ne iş yaptığı açıklanmaktadır.

---

## 📂 ANA KLASÖR

### 🔹 `app.py`
**Ne İşe Yarar:** Flask web uygulaması. Pairs trading verilerini web arayüzünde görselleştirmek için dashboard sağlar.
- Veritabanından pairs verilerini çeker
- `/api/pairs` endpoint'i ile JSON formatında veri sunar
- HTML template'leri kullanarak web arayüzü oluşturur

### 🔹 `stable_router.py`
**Ne İşe Yarar:** USDC, USDT ve USDE gibi stabil coinler arasında en iyi dönüşüm rotasını bulur.
- Binance'ten gerçek zamanlı bid/ask fiyatları çeker
- Doğrudan ve iki adımlı rotalar karşılaştırır
- İşlem ücretlerini hesaba katar (%0.1 varsayılan)
- USDE için 0 fee promosyonu uygular
- Komut satırında interaktif kullanım sunar

### 🔹 `manual_arbitrage.py`
**Ne İşe Yarar:** Manuel arbitraj hesaplayıcı - gerçek Binance fiyatlarıyla çalışır.
- BTC, ETH, USDT, USDC, PAXG, BNB gibi coinler arası arbitraj hesaplar
- 2'li ve 3'lü arbitraj döngüleri test eder (örn: USDT → BTC → ETH → USDT)
- Portföy dosyalarından eldeki coinleri otomatik algılar
- Her döngü için kar/zarar analizi yapar
- %0.075 komisyon oranı kullanır (BNB indirimli)

### 🔹 `fast_arbitrage.py`
**Ne İşe Yarar:** Hızlı arbitraj analizi - en hacimli 20 coin ile üçlü arbitraj testi.
- Binance'ten en yüksek hacimli coinleri otomatik seçer
- Tüm 3'lü kombinasyonları test eder
- 100 USDT test miktarı ile simülasyon yapar
- En karlı ve en zararlı kombinasyonları raporlar
- İstatistiksel analiz sunar (karlılık oranı, ortalama kar vb.)

### 🔹 `test_arbitrage.py`
**Ne İşe Yarar:** Basit arbitraj testi - gerçek bakiyelerinizle.
- Binance API ile hesap bakiyelerinizi çeker
- Büyük bakiyeler arasında arbitraj döngüsü test eder (>50 USDT)
- İki varlık arası dönüşüm analizi yapar
- Kar/zarar hesaplama yapar

### 🔹 `run_script.py`
**Ne İşe Yarar:** Pairs Trading uygulamasını başlatmak için ana menü scripti.
- CLI'da tek seferlik analiz veya web panosu seçimi sunar
- 3 saniye geri sayımı ile otomatik web panosu başlatır
- Flask web sunucusu ve scheduler'ı multiprocessing ile çalıştırır
- Renkli menü arayüzü

### 🔹 `scheduler.py`
**Ne İşe Yarar:** Otomatik zamanlayıcı - pairs trading analizini periyodik olarak çalıştırır.
- Her 15 dakikada bir analiz yapar
- Veritabanını kontrol eder ve gerekirse oluşturur
- Analiz scriptinin çıktısını real-time gösterir
- APScheduler kütüphanesi kullanır

---

## 📂 BINANCE_CARRYTRADE

### 🔹 `BinanceCarry.py`
**Ne İşe Yarar:** USDC carry trade arbitraj simülasyonu.
- Binance'dan düşük faizle USDC borç alıp Türkiye'de PPF'ye yatırma stratejisini analiz eder
- Farklı vade senaryoları test eder (7, 30, 90, 180, 365 gün)
- En iyi, en kötü ve başabaş senaryoları hesaplar
- Kur riski analizi yapar
- USDC/TRY kur değişimlerini simüle eder
- Ayarlar JSON dosyasına kaydedilir

---

## 📂 binance_best_pair

### 🔹 `binance_best_pair_v2.py`
**Ne İşe Yarar:** Hesap bakiyesine göre en karlı parite tavsiyesi.
- Binance API ile hesabınıza bağlanır (read-only)
- Tüm bakiyelerinizi çeker ve analiz eder
- Her varlık için en karlı spot paritesini bulur
- Stabil coinler hariç tutulur
- Renkli konsol çıktısı ile sonuçlar gösterilir

### 🔹 `binance_best_pair.py`
**Ne İşe Yarar:** `binance_best_pair_v2.py` dosyasının eski versiyonu. Benzer işlevlere sahiptir.

---

## 📂 Binance_Margin_Rate_Notifier

### 🔹 `binance_margin_rate_notifier.py`
**Ne İşe Yarar:** Binance margin faiz oranı bildirici.
- Belirli bir varlık (örn: USDC) için margin faiz oranını takip eder
- Faiz eşik değere ulaşınca Telegram bildirimi gönderir
- config.ini dosyasından ayarları okur
- Asenkron çalışır (asyncio)
- Periyodik kontrol yapar

---

## 📂 binance_locked_products_analyzer

### 🔹 `binance_analyzer.py`
**Ne İşe Yarar:** Kripto staking APR analiz aracı.
- Multiple API kullanarak gerçek staking verilerini toplar
- Binance, CoinGecko ve DeFiLlama verilerini birleştirir
- Public API kullanır (API anahtarı opsiyonel)
- Renkli ve tablolu terminal çıktıları
- Staking oranlarını karşılaştırır
- En iyi staking fırsatlarını raporlar

---

## 📂 BINANCE_VERI_CEKME_ANALIZ

### 🔹 `BinanceVeriCekme.py`
**Ne İşe Yarar:** Binance portföy analiz ve transfer takip aracı.
- Spot ve margin hesaplarındaki tüm coinleri listeler
- Her coinin USDT ve TRY karşılığını gösterir
- Portföy dağılımı yüzdesel hesaplar
- Kar/zarar analizi yapar (ortalama alış maliyeti)
- Son 5 yıllık transfer geçmişini listeler
- Yatırma/çekme işlemlerini raporlar
- Pasta grafik ile görselleştirme yapar

---

## 📂 DCA

### 🔹 `Binance_DCA_Yatirim_Analizcisi.py`
**Ne İşe Yarar:** Binance DCA (Dollar Cost Averaging) yatırım analiz aracı.
- Farklı DCA stratejilerini test eder (günlük, haftalık, aylık)
- Fiyat bazlı stratejiler (düşüşlerde alım, %1, %2, %3)
- Karma stratejiler test eder
- Risk metrikleri hesaplar (Sharpe oranı, max drawdown, win rate)
- Backtest sonuçları ile geçmiş performans analizi
- CSV ve PNG raporları oluşturur
- Akıllı önbellekleme sistemi (24 saat cache)
- Renkli konsol çıktıları

---

## 📂 DEfi

### 🔹 `defi.py`
**Ne İşe Yarar:** DeFi arbitraj fırsatları bulucu.
- Binance ile DeFi platformları arasında arbitraj fırsatları arar
- İki yönlü analiz: Binance'ten borçlan → DeFi'ye yatır veya tam tersi
- DeFiLlama'dan tüm havuz verilerini çeker
- Stablecoin havuzlarını analiz eder (USDC, USDT)
- Minimum TVL kontrolü ($1,000,000)
- Güvenlik marjı uygular (%2.5)
- Net kar eşikleri kontrol eder
- Platform URL'leri gösterir (Aave, Compound vb.)
- Risk uyarıları verir

---

## 📂 Funding_Fee_Scanner

### 🔹 `app.py`
**Ne İşe Yarar:** Binance Funding Fee Scanner web uygulaması.
- Perpetual futures pozisyonlarında fonlama ücreti fırsatlarını analiz eder
- Real-time funding rate analizi
- Demo mod: 10,000 USDT sanal bakiye ile pratik
- Gerçek mod: Binance API ile gerçek işlemler
- Otomatik trading: En iyi 20 fırsata pozisyon açar
- Manuel trading: Seçili coinlere pozisyon açma
- Kaldıraçlı trading desteği (1x-10x)
- Kar/zarar takibi
- Flask web framework kullanır

### 🔹 `Funding.py`
**Ne İşe Yarar:** Funding Fee Scanner'ın konsol versiyonu.
- 500+ USDT paritesini tarar
- En yüksek funding rate'leri bulur (hem pozitif hem negatif)
- TOP 10 fırsatı listeler
- Geri sayım ile fonlama saatlerini gösterir
- Detaylı kar simülasyonu yapar
- İlk 3 fırsat için adım adım işlem rehberi
- API anahtarı gerektirmez (Public API)
- Renkli terminal arayüzü

---

## 📂 Forex

### 🔹 `PPF_Coklu_Varlik_ENAG_Analizi.py`
**Ne İşe Yarar:** PPF vs çoklu varlık performans analizi (ENAG enflasyonlu).
- 10 farklı varlık karşılaştırması (USD, EUR, Altın, Gümüş, Petrol, BTC, ETH, S&P500, NASDAQ, XU100)
- ENAG gerçek aylık enflasyon verileri (2023 Ocak - 2025 Mayıs)
- PPF performans modelleri (muhafazakar, orta, agresif, gerçekçi)
- İki analiz modu: geçmişten günümüze / günümüzden geçmişe
- Enflasyon ayarlı satın alma gücü analizi
- Vergi hesaplaması (%15 PPF vergisi)
- Yahoo Finance ve Binance API'den veri çeker
- Excel raporları oluşturur
- Volatilite ve kriz simülasyonu

### 🔹 `TL_Kur_Analizi_Enflasyon.py`
**Ne İşe Yarar:** TL kur analizi - enflasyon ayarlı.
- PPF performansını enflasyon ayarlı hesaplar
- Nominal vs reel performans analizi
- TCMB enflasyon verileri (manuel giriş seçeneği)
- Satın alma gücü bazında karşılaştırma
- Değişken PPF oranları
- Default değerleri JSON dosyasına kaydeder

### 🔹 `TL_Kur_Analizi_Enflasyon_Update.py`
**Ne İşe Yarar:** `TL_Kur_Analizi_Enflasyon.py` dosyasının güncellenmiş versiyonu.

### 🔹 `Fx pozisyon hesaplayıcı.py`
**Ne İşe Yarar:** Forex pozisyon büyüklüğü hesaplayıcı (dosya adından tahmin).

### 🔹 `test_historical_limits.py`
**Ne İşe Yarar:** Test scripti - tarihsel limit kontrolleri için.

---

## 📂 PAXG (Altın Token)

### 🔹 `PAXG_DCA_Optimizasyon_Stratejisi.py`
**Ne İşe Yarar:** PAXG (altın token) için DCA optimizasyon stratejisi.
- Haftalık düzenli alımlar (her Pazartesi)
- Dip alımları: düşüş eşiklerinde ek alım
- Momentum alımları: yükselişlerde ek alım
- Farklı zaman periyotları analizi (1, 3, 5 yıl)
- Geçmiş veri üzerinden backtest
- Performans metrikleri: ROI, volatilite, max drawdown
- Strateji karşılaştırması
- CSV raporları
- Paralel işlem desteği (ThreadPoolExecutor)

### 🔹 `PAXG_DCA_Stratejisi_BacktestAraci_RiskVeROIAnalizi.py`
**Ne İşe Yarar:** PAXG DCA stratejisi backtest aracı - risk ve ROI analizi.

### 🔹 `PAXG_FiyatTakipVeDonusumHesaplamaAraci.py`
**Ne İşe Yarar:** PAXG fiyat takip ve dönüşüm hesaplama aracı.

### 🔹 `PAXG_OtomatikAlimBotu_BinanceAPIEntegrasyonlu.py`
**Ne İşe Yarar:** PAXG otomatik alım botu - Binance API entegrasyonlu.

### 🔹 `Conversion_Advisor/conversion_advisor.py`
**Ne İşe Yarar:** PAXG dönüşüm danışmanı - en iyi alım/satım zamanı tavsiyesi.

---

## 📂 Pattern_Bulucu

### 🔹 `ultimate_pattern_analyzer.py`
**Ne İşe Yarar:** Kapsamlı kripto para patern analiz aracı.
- Genel istatistiksel analizler (aylık, mevsimsel, trend)
- Hipotez testi: "Eğer X olursa, sonra Y olur mu?"
- ccxt ile doğrudan Binance'ten veri çeker
- Veri önbellekleme (API çağrılarını azaltır)
- İnteraktif hipotez seçimi
- Renkli ve tablolu terminal çıktıları
- 1-5 yıllık veri analizi

### 🔹 `pattern_analyzer.py`
**Ne İşe Yarar:** `ultimate_pattern_analyzer.py` dosyasının basit versiyonu.

---

## 📂 PAIRS_TRADE (Ana Pairs Trading Klasörü)

### 🔹 `main.py`
**Ne İşe Yarar:** Enhanced Pairs Trading Simulator - ana çalıştırıcı.
- Modüler yapıyı bir araya getirir
- Futures piyasasından en iyi pairs bulur
- Korelasyon ve kointegrasyou analizi
- Backtest yapar
- Veritabanına sonuçları kaydeder
- Detaylı raporlar oluşturur
- Trading profilleri (strict, balanced, aggressive)

### 🔹 `database.py`
**Ne İşe Yarar:** SQLite veritabanı işlemleri.
- Pairs verilerini saklar
- Analiz sonuçlarını kaydeder
- Veritabanı oluşturma ve sorgulama

### 🔹 `analysis.py`
**Ne İşe Yarar:** Pair analiz fonksiyonları.
- İstatistiksel analiz (korelasyon, kointegrasyon)
- Z-score hesaplama
- Backtest metrikleri

### 🔹 `data_handler.py`
**Ne İşe Yarar:** Veri çekme ve işleme.
- Binance futures verileri
- Önbellekleme
- En yüksek hacimli coinler

### 🔹 `config.py`
**Ne İşe Yarar:** Konfigürasyon ayarları.
- Trading profilleri tanımları
- Parametreler ve eşik değerleri

### 🔹 `V9_Enhanced_Pairs_Trading.py`
**Ne İşe Yarar:** V9 versiyonu - Enhanced pairs trading botu.
- Asenkron veri çekme
- Telegram entegrasyonu
- Gerçek Binance API ile işlem yapma
- Risk yönetimi
- Dinamik kaldıraç
- GARCH volatilite hesaplama
- Korelasyon geçmişi takibi
- Çoklu profil desteği
- Görsel grafikler

### 🔹 `V9_Enhanced_Pairs_Trading_DEMO.py`
**Ne İşe Yarar:** V9 demo versiyonu - gerçek para kullanmadan test.

### 🔹 `backtester.py`
**Ne İşe Yarar:** Backtest motoru - geçmiş verilerle strateji testi.

### 🔹 `monitoring_only.py`
**Ne İşe Yarar:** Sadece izleme modu - işlem yapmadan analiz.

### 🔹 `V10-ABACUS.py`
**Ne İşe Yarar:** V10 Abacus versiyonu.

### Diğer V9/V10 Versiyonları
- `V9_Enhanced_Pairs_Trading1MAYSON.py`
- `V9_Enhanced_Pairs_Trading-1MAYIS-EN MÜKO ÇALIŞAN.py`
- `V5TEST_POZISYON_KONTROLLU_BINANCE_GERCEK_APILI.py`
- `V3TEST_POZISYON_KONTROLLU_BINANCE_GERCEK_APILI.py`
- `V2TEST_BINANCE_GERCEK_APILI.py`
- `BINANCE_GERCEK_APILI.py`
- `TEST-Birleşme_Futurspair yerine.py`

Bu dosyalar pairs trading botunun farklı test ve geliştirme versiyonlarıdır.

### 🔹 `FuturesPairsTradingAnalyzer.py`
**Ne İşe Yarar:** Futures pairs trading analizörü.

### 🔹 `Ultimate_Pairs_Trading_Simulator.py`
**Ne İşe Yarar:** Ultimate pairs trading simülatörü.

### 🔹 `monitor.py`
**Ne İşe Yarar:** Monitoring scripti.

---

## 📂 VX

### 🔹 `V10_Enhanced_Pairs_Trading.py`
**Ne İşe Yarar:** V10 Enhanced Pairs Trading - en gelişmiş versiyon.
- V9'daki tüm özellikler artı:
  - Gelişmiş korelasyon analizi (çoklu zaman dilimleri)
  - Dinamik korelasyon eşikleri
  - Korelasyon geçmişi takibi
  - İyileştirilmiş risk yönetimi
  - Dinamik pozisyon boyutlandırma
  - Çoklu stop-loss stratejileri
  - GARCH volatilite
  - Batch işlem desteği
  - Hata toleransı
  - Mean reversion hızı analizi
  - Hedge oranı stabilite kontrolü

---

## 📂 Coin_News_Analyzer

### 🔹 `news_analyzer.py`
**Ne İşe Yarar:** Kripto para haber analizörü.
- CoinGecko API ile coin listesi çeker
- Kullanıcıdan coin seçimi ister
- Coin hakkında haberler toplar (web scraping)
- Google Gemini AI ile haber analizi yapar
- Sentiment analizi
- Türkçe çıktı

---

## 📂 ETKİNLİK TEST

### 🔹 `app.py`
**Ne İşe Yarar:** Etkinlik yönetim sistemi web uygulaması.
- Flask web framework
- SQLite veritabanı
- Alıcı-satıcı sistemi
- E-posta bildirimleri (Flask-Mail)
- Onay kodu oluşturma
- Dashboard'lar (alıcı ve satıcı için)

### 🔹 `event_app_v2/app.py`
**Ne İşe Yarar:** Etkinlik uygulamasının v2 versiyonu.

---

## 📂 Tablo yapan

### 🔹 `tablo.py`
**Ne İşe Yarar:** TL mevduat vs USDC arbitraj hesaplayıcı.
- TL mevduat getirisi hesaplama (bileşik faiz, %17.5 stopaj)
- USDC arbitraj getirisi hesaplama
- Farklı faiz ve kur senaryoları karşılaştırması
- Tablo formatında sonuç gösterimi
- Ayarları JSON dosyasına kaydetme
- Hangi yatırımın avantajlı olduğunu raporlama

---

## 📂 UCAK BILETI BUL

### 🔹 `antalya_kibris_bilet_takip.py`
**Ne İşe Yarar:** Antalya-Kıbrıs ucuz uçak bileti takip sistemi.
- Antalya → Lefkoşa (ECN) ve Larnaka (LCA) rotalarını takip eder
- Desteklenen havayolları: Turkish Airlines, Pegasus, AtlasGlobal, Corendon, SunExpress
- Telegram bot bildirimleri
- Asenkron programlama (async/await)
- HTTP/HTTPS API çağrıları
- Kullanıcı tanımlı kontrol sıklığı (1-60 dakika)
- Fiyat geçmişi takibi
- Fiyat analizi ve trend takibi

---

## 📂 Python_Araclari (Çeşitli Yardımcı Araçlar)

### 🔹 `Futures_Pairs_Trading_AnalizAraci_KorelasyonMatrisiVeYuksekHacimliCoinler.py`
**Ne İşe Yarar:** Futures pairs trading analiz aracı - korelasyon matrisi ve yüksek hacimli coinler.
- En hacimli futures coinlerini seçer
- Korelasyon matrisi oluşturur
- Heatmap görselleştirme
- Kointegrasyon testi
- Z-score hesaplama
- Backtest
- Threading ile paralel işlem

### 🔹 `Binance_OKX_Arbitraj_Firsatlari_AnalizAraci_MinimumKarEsigiAyarlanabilir.py`
**Ne İşe Yarar:** Binance ve OKX borsaları arası arbitraj fırsatları.
- Her iki borsada ortak pariteleri bulur
- Fiyat farklarını karşılaştırır
- Minimum kar eşiği ayarlanabilir (varsayılan %1)
- İşlem ücretlerini hesaba katar
- Real-time analiz
- ccxt kütüphanesi kullanır

### 🔹 `Ucgen_Arbitraj_Firsatlari_AnalizAraci_CokluCoinCiftleri.py`
**Ne İşe Yarar:** Üçgen arbitraj fırsatları analiz aracı.
- Çoklu coin çiftleri test eder
- Üçlü arbitraj döngüleri bulur
- Minimum kar eşiği kontrolü

### 🔹 `Iki_Borsa_Fiyat_Farki_AnalizAraci_IstatistikselHesaplamalar.py`
**Ne İşe Yarar:** İki borsa fiyat farkı analiz aracı.
- İstatistiksel hesaplamalar
- Fiyat farkı dağılımı
- Arbitraj potansiyeli analizi

### 🔹 `KriptoPara_EnIyiAlimZamani_AnalizAraci_3YillikVeriIle.py`
**Ne İşe Yarar:** Kripto para en iyi alım zamanı analiz aracı.
- 3 yıllık veri analizi
- Aylık ortalama performans
- En iyi gün/ay analizi
- Backtest

### 🔹 `KriptoPara_FiyatEndeksi_HesaplamaAraci_DegisimAnaliziVeRaporlama.py`
**Ne İşe Yarar:** Kripto para fiyat endeksi hesaplama aracı.
- Çoklu coin endeksi
- Değişim analizi
- Raporlama

### 🔹 `Gunluk_Kazanc_HesaplamaAraci_IstatistiklerVeRaporlama.py`
**Ne İşe Yarar:** Günlük kazanç hesaplama aracı.
- Portföy kazanç takibi
- İstatistikler
- Günlük raporlar

### 🔹 `YatirimFonlari_VeriKopyalamaAraci_DisaAktarmaVeRaporlama.py`
**Ne İşe Yarar:** Yatırım fonları veri kopyalama aracı.
- Fon verilerini dışa aktarma
- Raporlama

### 🔹 `YatirimFonlari_AnalizAraci_PerformansKarsilastirmaVeRaporlama.py`
**Ne İşe Yarar:** Yatırım fonları analiz aracı.
- Performans karşılaştırma
- Raporlama

### 🔹 `Windows_SilinenDosyalari_ListelemeAraci_TemelBilgilerVeDetaylar.py`
**Ne İşe Yarar:** Windows silinen dosyaları listeleme aracı.
- Geri dönüşüm kutusu taraması
- Dosya bilgileri

### 🔹 `Windows_GeriDonusumKutusu_IzlemeAraci_DosyaYonetimiVeGeriYukleme.py`
**Ne İşe Yarar:** Windows geri dönüşüm kutusu izleme aracı.
- Dosya yönetimi
- Geri yükleme

### 🔹 `YouTube_KanalLinkleri_KopyalamaAraci_TopluLinkYonetimi.py`
**Ne İşe Yarar:** YouTube kanal linkleri kopyalama aracı.
- Toplu link yönetimi

### 🔹 `PowerPoint_Sunumlari_AktarmaAraci_FormatDonusturmeVeDuzeltme.py`
**Ne İşe Yarar:** PowerPoint sunumları aktarma aracı.
- Format dönüştürme
- Düzeltme

### 🔹 `Keenetic_Router_VLAN_TestAraci_AgBaglantilariVeAyarlar.py`
**Ne İşe Yarar:** Keenetic router VLAN test aracı.
- Ağ bağlantıları test
- Ayarlar kontrolü

### 🔹 `V9_Enhanced_Pairs_Trading_Unified.py`
**Ne İşe Yarar:** V9 Enhanced Pairs Trading - birleştirilmiş versiyon.

---

## 📂 schengen-visa-appointment-bot

### 🔹 `check_appointment.py`
**Ne İşe Yarar:** Schengen vize randevu kontrol botu.
- Otomatik randevu kontrolü
- Bildirim sistemi

### 🔹 `demo.py`
**Ne İşe Yarar:** Demo scripti.

---

## 📂 verify-lawyer-main

### 🔹 `verify_lawyer/core.py`
**Ne İşe Yarar:** Avukat doğrulama sistemi - ana modül.

### 🔹 `verify_lawyer/cli.py`
**Ne İşe Yarar:** Avukat doğrulama - komut satırı arayüzü.

### 🔹 `test_script.py`
**Ne İşe Yarar:** Test scripti.

### 🔹 `setup.py`
**Ne İşe Yarar:** Paket kurulum dosyası.

---

## 📊 ÖZET

**Toplam:** ~87 Python dosyası

**Ana Kategoriler:**
1. **Arbitraj & Trading Botları** (Manual/Fast/Test Arbitrage, Funding Fee, Pairs Trading V9/V10)
2. **Portföy Yönetimi** (Binance Analyzer, Balance Checker, DCA Analyzer)
3. **Finansal Analiz** (PPF Analizi, Enflasyon Analizi, Forex Hesaplayıcı)
4. **Kripto Para Analizi** (Pattern Finder, News Analyzer, Staking APR)
5. **Web Uygulamaları** (Dashboard, Funding Fee Scanner, Event Manager)
6. **Yardımcı Araçlar** (Stable Router, Bilet Takip, Tablo Yapıcı)

**Ortak Özellikler:**
- Binance API entegrasyonu
- Real-time veri çekme
- Backtest özellikleri
- Risk yönetimi
- Renkli konsol çıktıları
- Telegram bildirimleri
- CSV/Excel raporları
- Önbellekleme sistemleri
- Asenkron programlama

---

**Not:** Bu döküman workspace'inizdeki Python dosyalarının genel bir özetini içermektedir. Her dosyanın detaylı kullanımı için dosya içindeki docstring'lere ve yorumlara bakabilirsiniz.

**Son Güncelleme:** 27 Ekim 2025

