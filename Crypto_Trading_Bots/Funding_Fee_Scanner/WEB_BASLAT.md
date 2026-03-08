# 🚀 Funding Fee Scanner Web Uygulaması

## 📱 Web Versiyonunu Başlatma

### 1. Gerekli Kurulumlar
```bash
pip install Flask
pip install requests
```

### 2. Uygulamayı Başlatma
```bash
python app.py
```

### 3. Tarayıcıdan Erişim
Tarayıcınızda şu adresi açın:
```
http://localhost:5000
```

## 🌟 Özellikler

### ✅ Ana Sayfa
- **Real-time Funding Rate Listesi**: En iyi 20 fırsat
- **Otomatik Yenileme**: 30 saniyede bir güncelleme
- **Hızlı Pozisyon Açma**: Tek tıkla işlem
- **Portföy Özeti**: Bakiye, açık pozisyonlar, toplam P&L

### ✅ Portföy Sayfası
- **Açık Pozisyonlar**: Kaldıraç, P&L, fonlama bilgileri
- **İşlem Geçmişi**: Tamamlanmış işlemlerin detayları
- **Real-time P&L**: Güncel kar/zarar hesaplaması
- **Pozisyon Kapatma**: Tek tıkla pozisyon kapatma

### ✅ Pozisyon Açma
- **Manuel Form**: Tüm parametreleri manuel girebilme
- **Hızlı Seçenekler**: En iyi fırsatlardan direkt seçim
- **Kaldıraç Desteği**: 1x-10x kaldıraç seçimi
- **Real-time Hesaplamalar**: Margin, fonlama, P&L hesaplaması

### ✅ Modern Arayüz
- **Responsive Design**: Tüm cihazlarda çalışır
- **Bootstrap 5**: Modern ve güzel tasarım
- **Real-time Updates**: AJAX ile dinamik güncelleme
- **Toast Bildirimleri**: Kullanıcı dostu mesajlar

## 🎯 Kullanım Rehberi

### 1. Ana Sayfa
- En iyi funding rate fırsatları otomatik listelenir
- Yeşil oranlar: LONG pozisyon önerilir
- Kırmızı oranlar: SHORT pozisyon önerilir
- "Pozisyon Aç" butonu ile hızlı işlem

### 2. Pozisyon Açma
- **Otomatik**: Ana sayfadan "Pozisyon Aç" tıkla
- **Manuel**: Pozisyon Aç sayfasından manuel giriş
- **Hızlı**: Sağdaki en iyi fırsatlardan seç

### 3. Portföy Yönetimi
- Açık pozisyonları takip et
- P&L'i real-time izle
- Pozisyonları tek tıkla kapat
- Fonlama ödemelerini topla

## ⚠️ Önemli Notlar

- **Simülasyon**: Bu sadece sanal ticaret sistemi
- **Eğitim Amaçlı**: Gerçek yatırım tavsiyesi değildir
- **Backup**: portfolio.json dosyası otomatik kaydedilir
- **Güvenlik**: Sadece local erişim (localhost)

## 🛠️ Teknik Detaylar

### Dosya Yapısı
```
Funding_Fee_Scanner/
├── app.py              # Flask web uygulaması
├── Funding.py          # CLI versiyonu (değişmeden kalır)
├── requirements.txt    # Gerekli kütüphaneler
├── templates/          # HTML şablonları
│   ├── base.html
│   ├── index.html
│   ├── portfolio.html
│   ├── open_position.html
│   └── error.html
└── static/            # CSS/JS dosyaları (opsiyonel)
```

### API Endpoints
- `GET /` - Ana sayfa
- `GET /portfolio` - Portföy sayfası
- `GET /open_position` - Pozisyon açma sayfası
- `POST /api/open_position` - Pozisyon açma API
- `POST /api/close_position` - Pozisyon kapatma API
- `GET /api/funding_rates` - Funding rate verilerini getir

## 🔄 CLI vs Web Karşılaştırması

| Özellik | CLI | Web |
|---------|-----|-----|
| Kullanım | Terminal | Tarayıcı |
| Arayüz | Metin tabanlı | Görsel/Modern |
| Erişim | Tek kullanıcı | Çoklu cihaz |
| Güncellemeler | Manuel | Otomatik |
| Mobil Uyumluluk | ❌ | ✅ |
| Real-time | ❌ | ✅ |

## 🚀 Sonraki Adımlar

1. **Database**: SQLite veya PostgreSQL entegrasyonu
2. **User System**: Çoklu kullanıcı desteği
3. **Charts**: Grafik ve analiz araçları
4. **Alerts**: Email/SMS uyarı sistemi
5. **API**: RESTful API dokumentasyonu
