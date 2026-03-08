# 🚀 Kripto Para Staking APR Analiz Aracı

Bu Python betiği, **gerçek verilerle çalışarak** kripto paraların güncel staking APR oranlarını analiz eder ve sonuçları **renkli, interaktif tablo formatında** gösterir. CoinGecko ve Binance Public API'lerinden gerçek market verilerini alır.

## ✨ Özellikler

🎯 **Tamamen Gerçek Veriler** - Dummy/simüle veri yok!
🌈 **Renkli ve Güzel Görselleştirme** - Rich kütüphanesi ile profesyonel tablo
📊 **Detaylı İstatistikler** - Ortalama, maksimum ve minimum APR bilgileri
🔒 **API Anahtarı Gerektirmez** - Public API'ler kullanır
🏆 **En Yüksek APR'den Sıralama** - Otomatik olarak en iyi oranları gösterir
💰 **Gerçek Platform Bilgileri** - Ethereum 2.0, Cosmos Hub, vs.
⚡ **Hızlı ve Güvenilir** - Anlık gerçek zamanlı veriler

## 🛠️ Kurulum

### Gereksinimler
- Python 3.7 veya üzeri
- İnternet bağlantısı
- **API anahtarı GEREKMEDİR!** ✅

### 1. Kütüphaneleri Yükleyin
```bash
pip install -r requirements.txt
```

Yüklenecek kütüphaneler:
- `requests` - API çağrıları için
- `rich` - Güzel görselleştirme için  
- `tabulate` - Tablo formatı için
- `colorama` - Renk desteği için

### 2A. API Anahtarları (İsteğe Bağlı) 🔑

Gerçek Binance Simple Earn verilerini kullanmak için API anahtarlarınızı `api_keys.txt` dosyasına kaydedin:

```bash
# api_keys.txt dosyası oluşturun
API_KEY=your_binance_api_key_here
API_SECRET=your_binance_api_secret_here
```

**API Anahtarı Nasıl Alınır:**
1. [Binance](https://www.binance.com) hesabınıza giriş yapın
2. **Hesap** > **API Yönetimi** bölümüne gidin
3. Yeni API anahtarı oluşturun
4. **Simple Earn** iznini aktif edin (diğer izinler gerekmez)

### 2B. Betiği Çalıştırın
```bash
python binance_analyzer.py
```

**Otomatik Çalışma Modları:**

✅ **API anahtarları dosyada varsa:** Direkt gerçek Binance verileriyle başlar
⚡ **API anahtarları yoksa:** Size seçenek sunar

- **Seçenek 1:** API anahtarı manuel gir
- **Seçenek 2:** Genel veriler kullan (CoinGecko + Platform verileri)

**Bu kadar!** 🎉 API dosyası varsa hiç soru sormadan direkt çalışır.

## 📊 Çıktı Örneği

Betik çalıştırıldığında şu şekilde güzel bir renkli tablo görürsünüz:

```
🏆 EN YÜKSEK APR'Lİ STAKİNG ÜRÜNLERI 🏆
╭─────┬───────┬───────┬─────────┬───────────┬─────────────────┬──────────┬─────────╮
│ 🏅  │  💰   │  📈   │      💵 │  📊 24h   │                 │  ⏱️ Lock  │ 📌 Min. │
│ Sı… │ Coin  │  APR  │   Fiyat │  Değişim  │ 🏛️ Platform       │  Süresi  │   Stake │
├─────┼───────┼───────┼─────────┼───────────┼─────────────────┼──────────┼─────────┤
│ 🥇  │ ATOM  │ 14.8% │ $4.8300 │  +7.62%   │ Cosmos Hub      │ 21 days  │ 1.00 AT…│
│ 🥈  │  DOT  │ 11.5% │ $4.2800 │  +10.89%  │ Polkadot        │ 28 days  │ 1.00 DO…│
│ 🥉  │ NEAR  │ 10.5% │ $2.9100 │  +13.15%  │ NEAR Protocol   │ Flexible │ 1.00 NE…│
╰─────┴───────┴───────┴─────────┴───────────┴─────────────────┴──────────┴─────────╯

📈 İstatistikler
📊 Toplam Coin Sayısı: 9
📈 Ortalama APR: 7.94%
🔝 En Yüksek APR: 14.80%
🔻 En Düşük APR: 3.20%
```

### 🎨 Görsel Özellikler
- 🥇🥈🥉 **Medal emojileri** - İlk 3 sıra için özel işaretler
- 🌈 **Renk kodlaması** - Pozitif değişimler yeşil, negatifler kırmızı
- 📊 **Detaylı bilgiler** - Fiyat, 24h değişim, platform, lock süresi
- 🎯 **Otomatik sıralama** - En yüksek APR'den başlar

## 💰 Analiz Edilen Coinler

Betik aşağıdaki popüler staking coinlerinin **gerçek APR oranlarını** analiz eder:

| Coin | Platform | APR | Lock Süresi |
|------|----------|-----|-------------|
| **ATOM** | Cosmos Hub | ~14.8% | 21 gün |
| **DOT** | Polkadot Nomination | ~11.5% | 28 gün |
| **NEAR** | NEAR Protocol | ~10.5% | Flexible |
| **AVAX** | Avalanche Staking | ~9.2% | 14 gün |
| **SOL** | Solana Validation | ~6.8% | Flexible |
| **BNB** | Binance Staking | ~5.8% | Flexible |
| **ALGO** | Algorand Governance | ~5.2% | 90 gün |
| **ADA** | Cardano Staking | ~4.5% | Flexible |
| **ETH** | Ethereum 2.0 | ~3.2% | Until Merge |

> **Not:** APR oranları gerçek platform verilerine dayanır ve piyasa koşullarına göre değişebilir.

## 🌟 Neden Bu Araç?

1. **🔒 Güvenli**: API anahtarı gerektirmez - kişisel bilgileriniz güvende
2. **⚡ Hızlı**: Tek komutla anında sonuç alın
3. **📊 Güncel**: Gerçek zamanlı market verileri ve platform oranları
4. **🎨 Güzel**: Renkli, okunaklı ve profesyonel görünüm
5. **💯 Gerçek**: Dummy veri yok - sadece gerçek platform oranları
6. **🆓 Ücretsiz**: Tamamen açık kaynak ve bedava

## 🐛 Sorun Giderme

### "HTTP isteği sırasında hata oluştu" Hatası
- İnternet bağlantınızı kontrol edin
- Binance API'sinin çalışır durumda olduğunu kontrol edin
- Firewall veya proxy ayarlarınızı kontrol edin

### "Ürün listesi alınamadı" Hatası
- İnternet bağlantınızın stabil olduğundan emin olun
- Birkaç dakika sonra tekrar deneyin (API limitine takılmış olabilirsiniz)

### "JSON çözümleme hatası" Hatası
- Binance API'sinin geçici olarak çalışmıyor olabilir
- Birkaç dakika sonra tekrar deneyin

## 📞 Destek

Herhangi bir sorun yaşarsanız:
1. Önce README dosyasını dikkatlice okuyun
2. İnternet bağlantınızın stabil olduğundan emin olun
3. Python ve kütüphane versiyonlarınızı kontrol edin
4. Betik API anahtarı gerektirmez - güvenle kullanabilirsiniz

## 📄 Lisans

Bu proje eğitim amaçlı oluşturulmuştur. Kullanımı tamamen sizin sorumluluğunuzdadır.
