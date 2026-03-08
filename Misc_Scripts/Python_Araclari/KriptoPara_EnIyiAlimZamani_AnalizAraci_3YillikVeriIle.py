"""
Kripto Para En İyi Alım Zamanı Analiz Aracı
=========================================

Bu program, belirtilen kripto para/USDT paritesinin geçmiş verilerini analiz ederek
en uygun alım zamanlarını tespit eder.

TEMEL ÖZELLİKLER:
----------------
1. Veri Toplama:
   - Binance borsasından son 3 yıllık saatlik OHLCV verisi çeker
   - Verileri Türkiye saatine (UTC+3) göre düzenler
   - Eksik veri kontrolü yapar ve uyarı verir

2. Analiz Yöntemi:
   - Her haftanın en düşük fiyat zamanını tespit eder
   - Haftalık dip noktalarının hangi gün ve saatte gerçekleştiğini analiz eder
   - Fiyatların haftalık en düşük seviyeye olan uzaklığını hesaplar
   - Aylık dağılımları inceler

3. Sonuçlar:
   - En iyi alım zamanlarını sıklık ve fiyat yakınlığına göre sıralar
   - Her zaman dilimi için:
     * Kaç hafta dip görüldüğü
     * Ortalama fiyat uzaklığı
     * Standart sapma
     * Toplam örnek sayısı
   - Aylara göre en sık dip görülen zamanları listeler

4. Skorlama Sistemi:
   - Sıklık (%60 ağırlık)
   - Fiyat uzaklığı (%40 ağırlık)
   - Bu iki faktörü birleştirerek dengeli bir skor hesaplar

KULLANIM:
--------
1. Program çalıştırıldığında:
   - Hangi coin/USDT paritesinin analiz edileceği sorulur
   - Varsayılan olarak BTC/USDT kullanılır

2. Analiz sonuçları:
   - En iyi 10 alım zamanı
   - Fiyatların en düşük seviyeye en yakın olduğu 10 zaman
   - Aylara göre dağılım raporu
   - Genel özet

GEREKSİNİMLER:
-------------
- Python 3.x
- Gerekli kütüphaneler:
  * ccxt (kripto borsa API'si)
  * pandas (veri analizi)
  * numpy (matematiksel işlemler)

NOT: Bu analiz geçmiş verilere dayanır ve gelecekteki fiyat hareketlerini
garanti etmez. Yatırım kararları için ek analizler yapılması önerilir.
"""

import ccxt
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
import datetime as dt

def fetch_binance_ohlcv(symbol="BTC/USDT", since_days=1095, interval='1h'):
    """Binance'ten saatlik OHLCV verisi çeker."""
    binance = ccxt.binance({'enableRateLimit': True})
    since = int((datetime.now(dt.UTC) - timedelta(days=since_days)).timestamp() * 1000)
    all_ohlcv = []
    while True:
        ohlcv = binance.fetch_ohlcv(symbol, timeframe=interval, since=since, limit=1000)
        if not ohlcv:
            break
        all_ohlcv += ohlcv
        if len(ohlcv) < 1000:
            break
        since = ohlcv[-1][0] + 1
        time.sleep(0.2)
    df = pd.DataFrame(all_ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    # Türkiye saati (UTC+3)
    df['timestamp'] = df['timestamp'] + pd.Timedelta(hours=3)
    # Eksik veri kontrolü
    df = df.dropna()
    expected_rows = since_days * 24
    if len(df) < expected_rows * 0.95:
        print(f"[UYARI] Eksik veri: {len(df)} satır, beklenen ~{expected_rows}, eksik: {expected_rows - len(df)} satır")
    return df

def analyze_lowest_price_times(df):
    """Haftanın en düşük fiyat zamanlarını analiz eder."""
    df['weekday'] = df['timestamp'].dt.dayofweek
    df['hour'] = df['timestamp'].dt.hour
    df['week'] = df['timestamp'].dt.isocalendar().week
    df['year'] = df['timestamp'].dt.year

    weekly_lows = df.groupby(['year', 'week'])['low'].min().reset_index()
    weekly_lows = weekly_lows.merge(
        df[['year', 'week', 'low', 'weekday', 'hour', 'timestamp']],
        on=['year', 'week', 'low'],
        how='left'
    )
    weekly_lows = weekly_lows.drop_duplicates(subset=['year', 'week'])

    # Aylık dağılım için ay bilgisini ekle
    weekly_lows['month'] = weekly_lows['timestamp'].dt.month
    monthly_counts = weekly_lows.groupby(['month', 'weekday', 'hour']).size().reset_index(name='count')

    low_counts = weekly_lows.groupby(['weekday', 'hour']).size().reset_index(name='count')
    total_weeks = len(weekly_lows[['year', 'week']].drop_duplicates())
    low_counts['frequency'] = low_counts['count'] / total_weeks * 100

    df = df.merge(
        weekly_lows[['year', 'week', 'low']].rename(columns={'low': 'weekly_low'}),
        on=['year', 'week'],
        how='left'
    )
    df['distance_to_low'] = (df['close'] - df['weekly_low']) / df['weekly_low'] * 100
    distance_stats = df.groupby(['weekday', 'hour'])['distance_to_low'].agg(['mean', 'std', 'count']).reset_index()

    low_counts = low_counts.merge(distance_stats[['weekday', 'hour', 'mean']], on=['weekday', 'hour'])
    # Dengeli skor: Sıklık ve uzaklık ters orantılı, ağırlık ayarı
    low_counts['score'] = (low_counts['frequency'] * 0.6) / (low_counts['mean'] * 0.4)
    low_counts = low_counts.sort_values('score', ascending=False)

    return low_counts, distance_stats, total_weeks, monthly_counts

def main():
    coin = input("Hangi coin/USDT paritesi analiz edilsin? (örn: BTC/USDT, varsayılan: BTC/USDT): ").strip().upper()
    if not coin:
        coin = "BTC/USDT"
    print(f"{coin} için Binance spot verisi çekiliyor...")
    df = fetch_binance_ohlcv(coin, since_days=1095, interval='1h')
    print(f"{len(df)} satır veri çekildi.")
    
    print("Haftanın en düşük fiyat zamanları analiz ediliyor...")
    low_counts, distance_stats, total_weeks, monthly_counts = analyze_lowest_price_times(df)
    
    gunler = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
    print("\nEn iyi alım zamanları (sıklık ve fiyat yakınlığı kombinasyonu):")
    for i, row in low_counts.head(10).iterrows():
        print(f"{gunler[int(row['weekday'])]} {int(row['hour']):02d}:00 - Sıklık: %{row['frequency']:.2f} ({int(row['count'])}/{total_weeks} hafta), Ortalama Uzaklık: %{row['mean']:.2f}")
    
    print("\nFiyatların haftanın en düşük seviyesine en yakın olduğu zamanlar:")
    for i, row in distance_stats.sort_values('mean').head(10).iterrows():
        print(f"{gunler[int(row['weekday'])]} {int(row['hour']):02d}:00 - Ortalama Uzaklık: %{row['mean']:.2f} ± {row['std']:.2f} (Örnek: {int(row['count'])})")
    
    top_time = low_counts.iloc[0]
    print(f"\nÖzet: En düşük fiyatlar genelde {gunler[int(top_time['weekday'])]} günleri {int(top_time['hour']):02d}:00 civarında gerçekleşmiş.")

    # Aylara göre dağılım raporu
    print("\nAylara göre haftanın en sık dip görülen zamanları:")
    for ay in range(1, 13):
        ay_df = monthly_counts[monthly_counts['month'] == ay]
        if ay_df.empty:
            continue
        en_sik = ay_df.sort_values('count', ascending=False).head(3)
        print(f"\n{ay}. Ay:")
        for _, row in en_sik.iterrows():
            print(f"  {gunler[int(row['weekday'])]} {int(row['hour']):02d}:00 - {int(row['count'])} hafta")

if __name__ == "__main__":
    main() 