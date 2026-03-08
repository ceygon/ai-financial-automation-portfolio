# 🚀 Binance Funding Fee Scanner - Gerçek Veri Modu

Bu araç Binance Futures'un **gerçek verilerini** kullanarak en iyi fonlama oranı fırsatlarını tarar ve analiz eder. **API anahtarı gerekmez!**

## ✨ Özellikler

- 🔓 **API Anahtarı Gerektirmez** - Public endpoint'leri kullanır
- 📊 **Gerçek Veriler** - Canlı Binance Futures verilerini çeker
- 🎯 **Top 10 Fırsatlar** - En iyi fonlama oranlarını listeler
- 💰 **Kar Hesaplaması** - Potansiyel karları simüle eder
- ⏰ **Fonlama Zamanları** - Bir sonraki fonlama saatlerini gösterir
- 📈 **Detaylı Analiz** - Strateji ve risk analizi sunar
- 🛡️ **Güvenli** - Sadece veri okur, işlem yapmaz

## 🔧 Kurulum

1. **Kütüphaneleri yükleyin:**
```bash
pip install -r requirements.txt
```

2. **Programı çalıştırın:**
```bash
python Funding.py
```

**O kadar! API anahtarı gerekmez.**

## 📊 Nasıl Çalışır?

1. **Veri Toplama**: Binance public API'den tüm USDT çiftlerinin fonlama oranlarını çeker
2. **Sıralama**: Fonlama oranlarını mutlak değere göre sıralar
3. **Analiz**: En iyi 10 fırsatı detaylarıyla listeler
4. **Simülasyon**: En iyi fırsat için kar hesaplaması yapar

## 🎯 Örnek Çıktı

```
EN İYİ FONLAMA ORANI FIRSATLARI (TOP 10)
================================================================================
 1. GALAUSDT     | Rate: +0.3750% | Direction: SHORT (SATIŞ) | Price: $0.04
     Next Funding: 2025-09-12 16:00:00
--------------------------------------------------------------------------------
 2. FLOKIUSDT    | Rate: -0.2100% | Direction: LONG (ALIŞ)   | Price: $0.00
     Next Funding: 2025-09-12 16:00:00
```

## 💡 Fonlama Oranı Stratejisi

- **Pozitif Oran** → SHORT pozisyon alın (ödeme alırsınız)
- **Negatif Oran** → LONG pozisyon alın (ödeme alırsınız)
- **Zamanlama** → Fonlama saatinden 2 dk önce girin, 1 dk sonra çıkın

## ⚠️ Önemli Notlar

- 🚨 **Bu sadece simülasyondur** - Gerçek işlem yapmaz
- 📉 Fonlama oranları sürekli değişir
- ⏱️ Zamanlama kritiktir
- 💡 Küçük miktarlarla başlayın
- 🔍 Her zaman kendi araştırmanızı yapın

## 📋 Log Dosyaları

Program `funding_scanner.log` dosyasında detaylı kayıt tutar.
