"""
PAXG DCA Stratejisi Analiz Aracı - Risk ve ROI Hesaplayıcı

Bu program, PAXG (Pax Gold) için DCA (Dollar Cost Averaging) stratejilerini analiz eden
gelişmiş bir backtest ve analiz aracıdır.

Özellikler:
1. Çoklu Zaman Dilimi Analizi
   - Günlük, haftalık ve aylık alım stratejileri
   - Farklı düşüş ve yükseliş eşikleri
   - Otomatik en iyi strateji tespiti

2. Risk Analizi
   - Volatilite hesaplaması
   - Maximum drawdown analizi
   - Risk/getiri oranı hesaplaması

3. ROI Hesaplamaları
   - Net ve brüt kâr analizi
   - Komisyon dahil gerçek kâr hesaplaması
   - Farklı zaman dilimlerinde performans karşılaştırması

4. Fırsat Analizi
   - Kaçırılan alım fırsatlarının tespiti
   - En iyi alım noktalarının belirlenmesi
   - Fiyat ekstremlerinin analizi

5. Veri Yönetimi
   - Otomatik veri indirme ve önbellekleme
   - Paralel işlem desteği
   - Detaylı loglama

Kullanım:
1. Programı çalıştırın
2. Analiz edilecek zaman dilimini seçin
3. Sonuçları resultsabacus klasöründe bulabilirsiniz

Not: Bu program gerçek para ile işlem yapmaz, sadece geçmiş verileri analiz eder.
"""

import logging
import traceback
from datetime import datetime, timedelta, date
import os
import pandas as pd
import numpy as np
from concurrent.futures import ThreadPoolExecutor, as_completed
import multiprocessing
from functools import lru_cache
from binance.client import Client
import sys
try:
    from colorama import init, Fore, Style
except ImportError:
    print("colorama kütüphanesi bulunamadı. Renkli çıktı devre dışı.")
    class Dummy:
        def __getattr__(self, name): return ''
    init = lambda: None
    Fore = Style = Dummy()
try:
    from tabulate import tabulate
except ImportError:
    print("tabulate kütüphanesi bulunamadı. Tablo devre dışı.")
    tabulate = None
init(autoreset=True)

# Loglama ayarları
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("paxg_analyzer.log", encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("paxg_analyzer")

# Binance client başlatma
client = Client("", "")  # API key ve secret boş bırakıldı çünkü sadece public veriler kullanılıyor

# Test parametreleri
frequencies = ['daily', 'weekly', 'monthly']
down_percentages = [1, 2, 3, 4, 5, 6, 7 ,8, 9, 10]
up_percentages = [3, 4, 5, 6]

@lru_cache(maxsize=128)
def calculate_roi(initial_value, final_value):
    """ROI hesaplama fonksiyonu (önbellekli)"""
    return ((final_value - initial_value) / initial_value) * 100

def parallel_strategy_test(data, parite, freq, down, up, convert_to_usdt):
    """Strateji testini paralel olarak çalıştırır"""
    try:
        roi, net_roi, volatility, max_dd, max_dd_date, trades = test_strategy(
            data, parite, freq, down, up, convert_to_usdt
        )
        return {
            'parite': parite,
            'freq': freq,
            'down': down,
            'up': up,
            'roi': roi,
            'net_roi': net_roi,
            'volatility': volatility,
            'max_dd': max_dd,
            'max_dd_date': max_dd_date,
            'trades': trades
        }
    except Exception as e:
        logger.error(f"Strateji testi hatası: {str(e)}")
        return None

def format_duration(seconds):
    """Süreyi dakika:saniye formatına çevirir"""
    minutes = int(seconds // 60)
    seconds = int(seconds % 60)
    return f"{minutes:02d}:{seconds:02d}"

def analyze_price_extremes(data, parite):
    """Belirli bir parite için en yüksek ve en düşük fiyatları analiz eder"""
    df = data[parite]
    max_price = df['close'].max()
    min_price = df['close'].min()
    max_date = df.loc[df['close'] == max_price, 'date'].iloc[0]
    min_date = df.loc[df['close'] == min_price, 'date'].iloc[0]
    
    return {
        'max_price': max_price,
        'min_price': min_price,
        'max_date': max_date,
        'min_date': min_date,
        'price_range': max_price - min_price,
        'price_range_percentage': ((max_price - min_price) / min_price) * 100
    }

def analyze_missed_opportunities(data, trades, down_percentage, up_percentage):
    """Kaçırılan alım fırsatlarını analiz eder"""
    missed_opportunities = []
    
    for i in range(1, len(data)):
        current_price = data.iloc[i]['close']
        previous_price = data.iloc[i-1]['close']
        date = data.iloc[i]['date']
        
        # Düşüş analizi
        price_change = ((current_price - previous_price) / previous_price) * 100
        if price_change <= -down_percentage:
            # Bu tarihte düşüş alımı yapılmış mı kontrol et
            trade_on_date = any(t['date'] == date and t['type'] == 'down' for t in trades)
            if not trade_on_date:
                missed_opportunities.append({
                    'date': date,
                    'type': 'down',
                    'price': current_price,
                    'change': price_change,
                    'reason': 'Düşüş eşiği aşıldı ancak alım yapılmadı'
                })
        
        # Yükseliş analizi
        if price_change >= up_percentage:
            # Bu tarihte yükseliş alımı yapılmış mı kontrol et
            trade_on_date = any(t['date'] == date and t['type'] == 'up' for t in trades)
            if not trade_on_date:
                missed_opportunities.append({
                    'date': date,
                    'type': 'up',
                    'price': current_price,
                    'change': price_change,
                    'reason': 'Yükseliş eşiği aşıldı ancak alım yapılmadı'
                })
    
    return missed_opportunities

def download_historical_data(symbol, years):
    """Geçmiş verileri indirir ve önbelleğe alır"""
    try:
        # Önbellek klasörünü kontrol et
        cache_dir = "data_cache"
        if not os.path.exists(cache_dir):
            os.makedirs(cache_dir)
        
        cache_file = os.path.join(cache_dir, f"{symbol}_{years}y.pkl")
        
        # Önbellekte varsa yükle
        if os.path.exists(cache_file):
            logger.info(f"{symbol} için önbellekten veri yüklendi")
            df_cached = pd.read_pickle(cache_file)
            actual_start_date = df_cached['date'].min()
            actual_end_date = df_cached['date'].max()
            return df_cached, actual_start_date, actual_end_date
        
        # Binance'den veri indir
        end_date_dt = datetime.now()
        start_date_dt = end_date_dt - timedelta(days=years*365)
        
        logger.info(f"{symbol} için {start_date_dt.strftime('%Y-%m-%d')} ile {end_date_dt.strftime('%Y-%m-%d')} arası veri indiriliyor...")
        klines = client.get_historical_klines(
            symbol,
            Client.KLINE_INTERVAL_1DAY,
            start_date_dt.strftime("%d %b %Y %H:%M:%S"),
            end_date_dt.strftime("%d %b %Y %H:%M:%S")
        )
        
        if not klines:
            logger.warning(f"{symbol} için {years} yıllık periyotta veri bulunamadı.")
            # Veri bulunamazsa, Binance'in izin verdiği en erken tarihten itibaren çekmeyi dene
            # PAXGUSDT için bu tarih 28 Ağustos 2020 civarı olabilir.
            # Bu örnek için genel bir başlangıç tarihi belirliyoruz, spesifik coin için daha doğru bir tarih gerekebilir.
            earliest_possible_start = "1 Jan, 2019" # Genel bir erken tarih
            logger.info(f"{symbol} için {earliest_possible_start}'den itibaren veri indirilmeye çalışılıyor...")
            klines = client.get_historical_klines(
                symbol,
                Client.KLINE_INTERVAL_1DAY,
                earliest_possible_start,
                end_date_dt.strftime("%d %b %Y %H:%M:%S")
            )
            if not klines:
                logger.error(f"{symbol} için hiçbir veri indirilemedi.")
                return pd.DataFrame(), None, None


        # Veriyi DataFrame'e dönüştür
        df = pd.DataFrame(klines, columns=[
            'timestamp', 'open', 'high', 'low', 'close', 'volume',
            'close_time', 'quote_volume', 'trades', 'taker_buy_base',
            'taker_buy_quote', 'ignore'
        ])
        
        # Veri temizliği
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df['date'] = df['timestamp'].dt.date
        df = df.astype({
            'open': float, 'high': float, 'low': float,
            'close': float, 'volume': float
        })
        
        actual_start_date = df['date'].min()
        actual_end_date = df['date'].max()

        # Önbelleğe kaydet
        df.to_pickle(cache_file)
        logger.info(f"{symbol} için {len(df)} günlük veri ({actual_start_date.strftime('%Y-%m-%d')} - {actual_end_date.strftime('%Y-%m-%d')}) indirildi ve önbelleğe kaydedildi")
        
        return df, actual_start_date, actual_end_date
        
    except Exception as e:
        logger.error(f"{symbol} için veri indirme hatası: {str(e)}")
        raise

def test_strategy(data, parite, freq, down, up, convert_to_usdt=True):
    """Strateji testi yapar"""
    try:
        df = data[parite].copy()
        if df.empty:
            return 0, 0, 0, 0, None, []

        trades = []
        total_investment = 0
        total_coins = 0
        
        # Alım sıklığını belirle
        if freq == 'daily':
            interval = 1
        elif freq == 'weekly':
            interval = 7
        else:  # monthly
            interval = 30
        
        # Eğer df'de yeterli satır yoksa interval kontrolü
        if len(df) <= interval:
            logger.warning(f"{parite} için veri yetersiz ({len(df)} satır), strateji testi atlanıyor.")
            return 0, 0, 0, 0, None, []

        for i in range(interval, len(df)):
            current_price = df.iloc[i]['close']
            previous_price = df.iloc[i-1]['close']
            date = df.iloc[i]['date']
            
            # Fiyat değişimini hesapla
            price_change = ((current_price - previous_price) / previous_price) * 100 if previous_price != 0 else 0
            
            # Alım yapılacak mı kontrol et
            should_buy = False
            trade_type = None
            
            # Düzenli alım kontrolü
            if i % interval == 0:
                should_buy = True
                trade_type = freq # 'daily', 'weekly', 'monthly'
            
            # Düşüş alımı kontrolü
            elif price_change <= -down:
                should_buy = True
                trade_type = 'down'
            
            # Yükseliş alımı kontrolü
            elif price_change >= up:
                should_buy = True
                trade_type = 'up'
            
            if should_buy:
                # Alım miktarını belirle
                amount = 100  # USDT
                
                # Pariteye göre alım miktarını hesapla
                coin_amount = 0
                if current_price > 0: # Fiyat 0'dan büyükse işlem yap
                    if parite.endswith('USDT'):
                        coin_amount = amount / current_price
                    elif parite.endswith('TRY'):
                        if 'USDTTRY' in data and not data['USDTTRY'].empty and i < len(data['USDTTRY']):
                            try_rate = data['USDTTRY']['close'].iloc[i]
                            if try_rate > 0:
                                coin_amount = (amount * try_rate) / current_price
                        else:
                            logger.warning("USDTTRY verisi eksik veya hatalı, TRY bazlı alım atlandı.")
                            continue # Bu alımı atla
                    else:  # BTC
                        if 'BTCUSDT' in data and not data['BTCUSDT'].empty and i < len(data['BTCUSDT']):
                            btc_rate = data['BTCUSDT']['close'].iloc[i]
                            if btc_rate > 0:
                                coin_amount = (amount / btc_rate) / current_price
                        else:
                            logger.warning("BTCUSDT verisi eksik veya hatalı, BTC bazlı alım atlandı.")
                            continue # Bu alımı atla
                else:
                    logger.warning(f"{date} tarihinde {parite} fiyatı 0 veya negatif, alım atlandı.")
                    continue # Bu alımı atla

                if coin_amount <= 0: # Eğer coin miktarı hesaplanamadıysa veya 0 ise alımı atla
                    continue

                # İşlem detaylarını kaydet
                fee = amount * 0.001  # %0.1 işlem ücreti
                trade = {
                    'date': date,
                    'type': trade_type,
                    'price': current_price,
                    'amount': amount,
                    'parite': parite,
                    'coin_amount': coin_amount,
                    'fee': fee
                }
                
                trades.append(trade)
                total_investment += amount
                total_coins += coin_amount
        
        # Performans metriklerini hesapla
        if total_investment > 0 and not df.empty:
            final_price = df['close'].iloc[-1]
            final_value = total_coins * final_price
            roi = ((final_value - total_investment) / total_investment) * 100 if total_investment != 0 else 0
            
            # Volatilite hesapla
            returns = df['close'].pct_change().dropna()
            volatility = returns.std() * np.sqrt(365) * 100 if not returns.empty else 0 # Yıllık volatilite
            
            # Maximum drawdown hesapla
            max_dd = 0
            max_dd_date = None
            if not returns.empty:
                cumulative_returns = (1 + returns).cumprod()
                if not cumulative_returns.empty:
                    rolling_max = cumulative_returns.expanding().max()
                    drawdowns = (cumulative_returns - rolling_max) / rolling_max
                    if not drawdowns.empty:
                        min_drawdown_value = drawdowns.min()
                        if pd.notna(min_drawdown_value): # NaN değilse devam et
                           max_dd = abs(min_drawdown_value) * 100
                           # drawdowns serisinin indeksi df'in orijinal indeksiyle eşleşmeli
                           # Eğer df'in indeksi resetlenmişse ve 'date' sütunu varsa:
                           if not df.index.equals(drawdowns.index) and 'date' in df.columns:
                               # drawdowns.idxmin() df'in sayısal indeksini verebilir, bunu tarihe map etmeliyiz
                               try:
                                   # idxmin() 'den gelen indexin df.index içinde olup olmadığını kontrol et
                                   date_iloc_index = drawdowns.idxmin()
                                   if date_iloc_index in df.index:
                                       max_dd_date = df.loc[date_iloc_index, 'date']
                                   else: # Eğer drawdowns indeksi df indeksiyle eşleşmiyorsa, df'in tarihlerini kullan
                                       # Bu senaryo genellikle df'in yeniden indekslenmesi durumunda olur.
                                       # returns hesaplanırken df'in orijinal indeksi kullanıldığı için sorun olmamalı.
                                       # Güvenlik için df'in uzunluğunu kontrol edelim
                                       if date_iloc_index < len(df):
                                            max_dd_date = df['date'].iloc[date_iloc_index] # drawdowns'ın indeksi orijinal df'in satır numarası olmalı
                                       else:
                                           max_dd_date = None # İndeks dışı kalırsa tarih atanamaz
                               except (IndexError, KeyError) as e_idx:
                                   logger.warning(f"Max drawdown tarihi alınırken indeks hatası: {e_idx}. İndeksler: drawdowns: {drawdowns.index}, df: {df.index}")
                                   max_dd_date = None # Tarih alınamazsa None ata
                           else: # drawdowns indeksi zaten tarih ise (veya df.index ile aynı ise)
                               max_dd_date = drawdowns.idxmin() if pd.notna(drawdowns.idxmin()) else None
                               if isinstance(max_dd_date, pd.Timestamp): # Timestamp ise date objesine çevir
                                   max_dd_date = max_dd_date.date()
                        else: # min_drawdown_value NaN ise
                            max_dd_date = None


            # İşlem maliyetlerini hesapla
            total_fees = sum(t['fee'] for t in trades) # Daha doğru bir fee hesaplaması
            net_roi = ((final_value - total_investment - total_fees) / total_investment) * 100 if total_investment != 0 else 0
            
            return roi, net_roi, volatility, max_dd, max_dd_date, trades
        
        return 0, 0, 0, 0, None, []
        
    except Exception as e:
        logger.error(f"{parite} için strateji testi hatası: {str(e)}")
        logger.error(traceback.format_exc())
        return 0, 0, 0, 0, None, [] # Hata durumunda None max_dd_date

def analyze_all_combinations(coin, years=5, convert_to_usdt=True):
    try:
        start_time_analysis = datetime.now() # analyze_all_combinations başlangıç zamanı
        logger.info(f"[BAŞLANGIÇ] {coin} için analiz başlatılıyor...")
        
        # Pariteleri belirle
        parites = [f"{coin}USDT", f"{coin}TRY", f"{coin}BTC"]
        logger.info(f"[BİLGİ] Analiz edilecek pariteler: {', '.join(parites)}")
        
        # Verileri indir
        logger.info("[BİLGİ] Veriler indiriliyor...")
        data = {}
        actual_data_start_date = None
        actual_data_end_date = None

        for i, parite in enumerate(parites, 1):
            try:
                logger.info(f"[İLERLEME] {i}/{len(parites)} - {parite} için veri indiriliyor...")
                df_parite, s_date, e_date = download_historical_data(parite, years)
                data[parite] = df_parite
                if parite == f"{coin}USDT": # Ana parite için tarihleri al
                    actual_data_start_date = s_date
                    actual_data_end_date = e_date
            except Exception as e:
                logger.error(f"{parite} için veri indirme hatası: {str(e)}")
                logger.error(traceback.format_exc())
                data[parite] = pd.DataFrame() # Hata durumunda boş DataFrame
                continue
        
        # Dönüşüm verilerini indir
        logger.info("[BİLGİ] Dönüşüm verileri yükleniyor...")
        data['USDTTRY'], _, _ = download_historical_data('USDTTRY', years)
        data['BTCUSDT'], _, _ = download_historical_data('BTCUSDT', years)

        if not data.get(f"{coin}USDT") or data.get(f"{coin}USDT").empty:
            logger.error(f"{coin}USDT için veri indirilemedi. Analiz devam edemez.")
            return None, None, None, None, None, None, None, None, None, []


        logger.info("\n[ANALİZ] Stratejiler test ediliyor...")
        
        # Paralel işlem için ThreadPoolExecutor kullan
        num_workers = min(multiprocessing.cpu_count(), 8) # Max worker sayısını artırdım
        all_results_list = [] # 'results' ismi çakışmasın diye değiştirdim
        
        with ThreadPoolExecutor(max_workers=num_workers) as executor:
            futures = []
            
            # Ana parite (coinUSDT) için testler
            main_parite = f"{coin}USDT"
            if main_parite in data and not data[main_parite].empty:
                 for freq in frequencies:
                    for down in down_percentages:
                        for up in up_percentages: # Yükseliş alımlarını da dahil ediyoruz
                            futures.append(
                                executor.submit(
                                    parallel_strategy_test,
                                    data, main_parite, freq, down, up, convert_to_usdt
                                )
                            )
            else:
                logger.warning(f"{main_parite} için veri bulunamadığından strateji testleri atlanıyor.")

            # Diğer pariteler (coinTRY, coinBTC) için sadece varsayılan bir strateji (örneğin haftalık, %5 düşüş, %5 artış)
            # Ya da kullanıcıdan hangi paritelerin detaylı test edileceği bilgisi alınabilir.
            # Şimdilik sadece ana parite için tüm kombinasyonları test ediyoruz.
            # İstenirse diğer pariteler için de tüm kombinasyonlar eklenebilir.

            for future in as_completed(futures):
                result = future.result()
                if result:
                    all_results_list.append(result)
        
        if not all_results_list:
            logger.error(f"{coin} için hiçbir strateji testi sonucu üretilemedi.")
            return None, None, None, None, None, None, None, None, None, []


        best_result = max(all_results_list, key=lambda x: x['net_roi'])
        best_parite = best_result['parite']
        best_freq = best_result['freq']
        best_down = best_result['down']
        best_up = best_result['up']
        best_roi = best_result['roi']
        best_net_roi = best_result['net_roi']
        best_volatility = best_result['volatility']
        best_max_dd = best_result['max_dd']
        best_max_dd_date = best_result['max_dd_date']
        best_trades = best_result['trades']
        
        # Sonuçları formatla
        output_lines = [] # 'results' yerine 'output_lines'
        output_lines.append(f"\n{'='*80}")
        output_lines.append(f"{' '*20}PAXG DCA STRATEJİ ANALİZ RAPORU")
        output_lines.append(f"{'='*80}\n")
        
        output_lines.append(f"Analiz Başlangıç Zamanı: {start_time_analysis.strftime('%Y-%m-%d %H:%M:%S')}")
        output_lines.append(f"Analiz Süresi: {format_duration((datetime.now() - start_time_analysis).total_seconds())}")
        output_lines.append(f"Coin: {coin}")
        output_lines.append(f"İstenen Analiz Periyodu: {years} yıl")
        if actual_data_start_date and actual_data_end_date:
            output_lines.append(f"Kullanılan Veri Aralığı ({coin}USDT): {actual_data_start_date.strftime('%Y-%m-%d')} - {actual_data_end_date.strftime('%Y-%m-%d')}")
            days_of_data = (actual_data_end_date - actual_data_start_date).days
            output_lines.append(f"Toplam Veri Günü Sayısı: {days_of_data} gün")

        else:
            output_lines.append(f"Kullanılan Veri Aralığı ({coin}USDT): Belirlenemedi")
        output_lines.append("")


        # Yönetici Özeti
        output_lines.append("\nYÖNETİCİ ÖZETİ (En İyi Strateji):")
        output_lines.append("="*50)
        output_lines.append(f"1. Test Edilen Parite: {best_parite}")
        output_lines.append(f"2. Strateji Detayları:")
        output_lines.append(f"   - Alım Sıklığı: {best_freq.capitalize()}")
        output_lines.append(f"   - Düşüşte Alım Eşiği (Günlük % Değişim): %{best_down}")
        output_lines.append(f"   - Yükselişte Alım Eşiği (Günlük % Değişim): %{best_up}")
        output_lines.append(f"3. Performans Metrikleri:")
        output_lines.append(f"   - Net ROI: {best_net_roi:.2f}%")
        output_lines.append(f"   - Yıllık Volatilite: {best_volatility:.2f}%")
        output_lines.append(f"   - Maksimum Düşüş (Max Drawdown): {best_max_dd:.2f}%")
        if best_max_dd_date:
             output_lines.append(f"   - Maksimum Düşüş Tarihi: {best_max_dd_date.strftime('%Y-%m-%d') if isinstance(best_max_dd_date, (datetime, pd.Timestamp, date)) else best_max_dd_date}")
        else:
             output_lines.append(f"   - Maksimum Düşüş Tarihi: Belirlenemedi")

        
        # İşlem detayları
        total_trades = len(best_trades)
        regular_trades = sum(1 for t in best_trades if t['type'] not in ['down', 'up'])
        down_trades = sum(1 for t in best_trades if t['type'] == 'down')
        up_trades = sum(1 for t in best_trades if t['type'] == 'up')
        
        output_lines.append("\nİŞLEM DETAYLARI (EN İYİ STRATEJİ):")
        output_lines.append("="*50)
        output_lines.append(f"Toplam İşlem: {total_trades}")
        output_lines.append(f"Düzenli Alım ({best_freq.capitalize()}): {regular_trades} kez")
        output_lines.append(f"Düşüşte Ek Alım: {down_trades} kez")
        output_lines.append(f"Yükselişte Ek Alım: {up_trades} kez")
        
        # Finansal detaylar
        total_investment = sum(t['amount'] for t in best_trades) if best_trades else 0
        total_fees = sum(t['fee'] for t in best_trades) if best_trades else 0
        
        current_value = 0
        if best_trades and f"{coin}USDT" in data and not data[f"{coin}USDT"].empty:
            final_price_for_calc = data[f"{coin}USDT"]['close'].iloc[-1]
            total_coins_held = sum(t['coin_amount'] for t in best_trades)
            current_value = total_coins_held * final_price_for_calc
        
        output_lines.append("\nFİNANSAL DETAYLAR (EN İYİ STRATEJİ):")
        output_lines.append("="*50)
        output_lines.append(f"Toplam Yatırım: {total_investment:.2f} USDT")
        output_lines.append(f"Toplam İşlem Maliyetleri (Fee): {total_fees:.2f} USDT")
        output_lines.append(f"Yatırımın Güncel Değeri: {current_value:.2f} USDT")
        
        # Parite karşılaştırması (Bu bölüm, diğer pariteler için de veri varsa anlamlı olur)
        # Şimdilik ana parite üzerinden basit bir gösterim yapabiliriz veya bu bölümü kaldırabiliriz
        # Eğer sadece ana parite test ediliyorsa, bu bölümün çok anlamı olmayabilir.
        # output_lines.append("\nPARİTE BİLGİSİ (Güncel):")
        # output_lines.append("="*50)
        # if f"{coin}USDT" in data and not data[f"{coin}USDT"].empty:
        #     current_price_main = data[f"{coin}USDT"]['close'].iloc[-1]
        #     output_lines.append(f"{coin}USDT Güncel Fiyat: {current_price_main:.2f} USDT")
        #     output_lines.append(f"100 USDT ile alınabilecek {coin} miktarı: {(100/current_price_main):.6f} {coin}")
        
        # Sonuçları ekrana yazdır
        print("\n".join(output_lines))
        
        # Ek Alım Detaylarını Ekrana Yazdır
        if best_trades:
            extra_buys = [trade for trade in best_trades if trade['type'] in ['down', 'up']]
            if extra_buys:
                print(Fore.CYAN + Style.BRIGHT + "\nEK ALIM İŞLEM DETAYLARI (Düşüş/Yükseliş - En İyi Strateji):")
                print(Fore.CYAN + Style.BRIGHT + "="*70)
                header = [
                    "Tarih", "Alım Türü", "Fiyat (USDT)", 
                    "Yatırılan Tutar (USDT)", "Alınan Miktar (Coin)"
                ]
                
                table_data = []
                for trade in extra_buys:
                    trade_date_obj = trade['date']
                    # trade_date_obj'nin date objesi olduğundan emin olalım
                    if isinstance(trade_date_obj, datetime):
                        formatted_date = trade_date_obj.strftime('%Y-%m-%d')
                    elif isinstance(trade_date_obj, date): # Eğer zaten date objesi ise
                        formatted_date = trade_date_obj.strftime('%Y-%m-%d')
                    else: # Beklenmedik bir tip ise string'e çevir
                        formatted_date = str(trade_date_obj)

                    table_data.append([
                        formatted_date,
                        f"{trade['type'].upper()} Alımı",
                        f"{trade['price']:.2f}",
                        f"{trade['amount']:.2f}",
                        f"{trade['coin_amount']:.6f}"
                    ])
                
                if tabulate:
                    print(Fore.LIGHTWHITE_EX + tabulate(table_data, headers=header, tablefmt="fancy_grid", floatfmt=(".2f", ".2f", ".6f")))
                else:
                    print(Fore.LIGHTWHITE_EX + ", ".join(header))
                    for row in table_data:
                        print(Fore.LIGHTWHITE_EX + ", ".join(map(str,row)))
            else:
                print(Fore.YELLOW + "\nBu stratejide hiç ek alım (düşüş/yükseliş) yapılmamıştır.")

        return best_parite, best_freq, best_down, best_up, best_roi, best_net_roi, best_volatility, best_max_dd, best_max_dd_date, best_trades
        
    except Exception as e:
        logger.error(f"Genel analiz sırasında beklenmeyen hata: {str(e)}")
        logger.error(traceback.format_exc())
        return None, None, None, None, None, None, None, None, None, [] # Hata durumunda None max_dd_date

def main():
    print(Fore.CYAN + Style.BRIGHT + "\n╔═════════════════════════════════════════════════════╗")
    print(Fore.CYAN + Style.BRIGHT + "║           PAXG DCA STRATEJİ ANALİZÖRÜ v1.2.0        ║") # Versiyon güncellendi
    print(Fore.CYAN + Style.BRIGHT + "╚═════════════════════════════════════════════════════╝")
    start_main_time = datetime.now()
    print(Fore.YELLOW + f"⏱️  Program Başlangıç: {start_main_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(Fore.GREEN + "\nHoş geldiniz! Bu araç ile PAXG ve benzeri coinler için geçmiş verilere dayalı DCA strateji analizi yapabilirsiniz.")
    print(Fore.GREEN + "Sadece coin sembolünü girmeniz yeterli. Varsayılan olarak PAXG ve 5 yıllık periyot kullanılır.")
    print(Fore.GREEN + "Analiz, belirlediğiniz düşüş ve yükseliş yüzdelerine göre farklı stratejileri test eder.\n")
    
    # Coin sembolünü al
    coin = input(Fore.LIGHTYELLOW_EX + "🪙 Coin sembolünü girin (örn: PAXG, BTC, ETH) [Varsayılan: PAXG]: ").strip().upper()
    if not coin:
        coin = "PAXG"
        print(Fore.LIGHTBLUE_EX + f"[BİLGİ] Varsayılan olarak {coin} kullanılıyor.")
    
    years_str = input(Fore.LIGHTYELLOW_EX + f"🗓️ Kaç yıllık veri analiz edilsin? (örn: 5, 3, 1) [Varsayılan: 5 yıl]: ").strip()
    if not years_str.isdigit() or int(years_str) <= 0:
        years = 5
        print(Fore.LIGHTBLUE_EX + f"[BİLGİ] Varsayılan olarak {years} yıllık analiz yapılacak.")
    else:
        years = int(years_str)

    print(Fore.LIGHTMAGENTA_EX + f"\n🔍 {coin} için {years} yıllık analiz başlatılıyor...")
    print(Fore.LIGHTBLACK_EX + "─" * 60)
    
    best_trades_final = [] # best_trades'i main scope'ta tanımla
    try:
        # analyze_all_combinations'dan dönen değerleri al
        returned_values = analyze_all_combinations(coin, years=years)
        if returned_values[0] is not None : # Eğer ilk değer None değilse (yani analiz başarılıysa)
             # best_trades'i en sona koyduğumuz için -1. indeks ile alıyoruz
            best_parite, best_freq, best_down, best_up, best_roi, best_net_roi, best_volatility, best_max_dd, best_max_dd_date, best_trades_final = returned_values
            print(Fore.GREEN + "\n✅ Analiz tamamlandı!")
        else:
            print(Fore.RED + "\n❌ Analiz sırasında bir sorun oluştu veya sonuç üretilemedi. Logları kontrol edin.")
            return # Hata varsa main'den çık

    except Exception as e:
        print(Fore.RED + f"\n❌ Program çalışırken ana bir hata oluştu: {str(e)}")
        logger.error(f"Main fonksiyonunda hata: {str(e)}")
        logger.error(traceback.format_exc())
        return
    
    print(Fore.LIGHTBLACK_EX + "─" * 60)
    
    # Yönetici Özeti zaten analyze_all_combinations içinde yazdırılıyor. Burada tekrar yazdırmaya gerek yok.
    # Ek alım detayları da analyze_all_combinations içinde yazdırılıyor.

    if best_trades_final: # Sadece best_trades varsa bu soruyu sor
        detay = input(Fore.LIGHTYELLOW_EX + "\nDetaylı TÜM işlem tablosunu (en iyi strateji için) görmek ister misiniz? (E/h): ").strip().lower()
        if detay.startswith('e') or detay == '':
            if tabulate:
                # Tarih objelerini string'e çevir
                tablo_data = []
                for t in best_trades_final:
                    date_val = t['date']
                    if isinstance(date_val, (datetime, date)):
                        formatted_t_date = date_val.strftime('%Y-%m-%d')
                    else:
                        formatted_t_date = str(date_val)
                    tablo_data.append([formatted_t_date, t['type'], t['price'], t['amount'], t['coin_amount'], t['parite']])
                
                headers = ["Tarih", "Tür", "Fiyat", "Tutar (USDT)", "Coin Miktarı", "Parite"]
                print(Fore.LIGHTWHITE_EX + tabulate(tablo_data, headers, tablefmt="fancy_grid", floatfmt=(".2f", ".2f", ".6f")))
            else:
                print(Fore.LIGHTWHITE_EX + "Tabulate kütüphanesi bulunamadı, tablo metin olarak gösteriliyor:")
                print(Fore.LIGHTWHITE_EX + "Tarih, Tür, Fiyat, Tutar (USDT), Coin Miktarı, Parite")
                for t in best_trades_final:
                    date_val = t['date']
                    if isinstance(date_val, (datetime, date)):
                        formatted_t_date = date_val.strftime('%Y-%m-%d')
                    else:
                        formatted_t_date = str(date_val)
                    print(Fore.LIGHTWHITE_EX + f"{formatted_t_date}, {t['type']}, {t['price']:.2f}, {t['amount']:.2f}, {t['coin_amount']:.6f}, {t['parite']}")
    
    end_main_time = datetime.now()
    print(Fore.YELLOW + f"⏱️  Program Bitiş: {end_main_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(Fore.YELLOW + f"⏳ Toplam Çalışma Süresi: {format_duration((end_main_time - start_main_time).total_seconds())}")
    print(Fore.LIGHTBLACK_EX + "\nTeşekkürler! Program sonlandı.")

if __name__ == "__main__":
    main() 