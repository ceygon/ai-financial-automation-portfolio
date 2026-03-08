# Binance Dual Investment - En Yüksek APR Bulucu (API Anahtarı Gerektirmez)

Bu script, Binance Dual Investment ürünlerindeki **BTCUSDT** ve **ETHUSDT** pariteleri için en yüksek APR'li fırsatları tespit eder. **API anahtarı gerektirmez** - verileri Binance'in web sitesinden veya public API'den çeker.

## Özellikler

- ✅ BTCUSDT ve ETHUSDT pariteleri için Dual Investment ürünlerini çeker
- ✅ CALL (Yüksekten Sat) ve PUT (Düşükten Al) seçeneklerini analiz eder
- ✅ En yüksek APR'li fırsatları tespit eder
- ✅ Renkli terminal çıktısı
- ✅ Detaylı ürün bilgileri (strike fiyat, vade, min/maks yatırım)
- ✅ Excel export özelliği
- ✅ İstatistiksel analiz
- ✅ **API anahtarı gerektirmez** - web sitesinden otomatik veri çekme

## Kurulum

1. Gerekli kütüphaneleri yükleyin:
```bash
pip install -r requirements.txt
```

## Kullanım

```bash
python dual_investment_analyzer.py
```

Script otomatik olarak:
1. Binance'in public API endpoint'lerini dener
2. Çalışmazsa web sayfasından veri çeker
3. Alternatif yöntemler dener

## Çıktı

Script şunları gösterir:
- 🥇 Her parite için en yüksek APR
- 🏆 Genel en yüksek APR
- 📋 Tüm ürünlerin listesi (Top 10)
- 📊 İstatistiksel analiz
- 📄 Excel dosyası (detaylı liste)

## Dual Investment Nedir?

Dual Investment, Binance'in sunduğu bir yatırım ürünüdür. İki tür seçenek sunar:

1. **CALL (Yüksekten Sat / Sell High)**: 
   - Elimde BTC/ETH var, USDT'ye dönmek istiyorum
   - Strike fiyatına ulaşılırsa, BTC/ETH otomatik olarak USDT'ye dönüştürülür

2. **PUT (Düşükten Al / Buy Low)**:
   - Elimde USDT var, BTC/ETH almak istiyorum
   - Strike fiyatına ulaşılırsa, USDT otomatik olarak BTC/ETH'ye dönüştürülür

## Risk Uyarıları

⚠️ **ÖNEMLİ**: 
- Dual Investment ürünleri opsiyon benzeri yapıdadır ve risk içerir
- Strike fiyatına ulaşılırsa, varlığınız otomatik olarak dönüştürülür
- Yüksek APR'ler genellikle daha riskli strike fiyatlarına sahiptir
- Yatırım yapmadan önce ürün şartlarını ve riskleri detaylı inceleyin

## Notlar

- API anahtarlarınızın Dual Investment verilerine erişim izni olmalıdır
- Binance API rate limit'lerine dikkat edin
- Veriler gerçek zamanlıdır ve sürekli değişebilir

