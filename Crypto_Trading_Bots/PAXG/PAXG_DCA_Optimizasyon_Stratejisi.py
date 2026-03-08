"""
Kripto Para DCA Optimizasyon Stratejisi Aracı

Bu program, kullanıcı tarafından belirlenen bir kripto para birimi için 
optimize edilmiş bir DCA (Dollar Cost Averaging) stratejisi geliştirir ve backtest eder. 
Strateji, düzenli haftalık alımların yanı sıra, piyasadaki belirli fiyat hareketlerine 
(düşüşlerde dip alımı veya yükselişlerde momentum alımı) göre ek alımlar yapmayı hedefler.
Kullanıcı, farklı alım eşikleri ve ek alım miktarları (haftalık alımın çarpanı olarak) 
gibi parametrelerin çeşitli kombinasyonlarını test edebilir.

Amaç, farklı strateji parametrelerinin çeşitli kombinasyonlarını, 
kullanıcının seçtiği farklı zaman periyotları (örn: 1, 3, 5 yıl) için test ederek, 
en iyi risk/getiri oranını sunan yapılandırmayı bulmaktır. 
Ayrıca, sadece haftalık alım stratejisi ile karşılaştırmalı analiz de sunulur.

Temel Özellikler:
1. Kullanıcı Tarafından Seçilebilir Coin Sembolü (örn: BTC, ETH, PAXG).
2. Düzenli Haftalık Alımlar (Her Pazartesi).
3. Dip Alımları (Fırsat Alımları):
    - Son yapılan GERÇEK alım fiyatına göre düşüş referansı.
    - Optimize edilebilir düşüş eşiği (%).
    - Optimize edilebilir ek alım miktarı (haftalık alımın çarpanı).
4. Momentum Alımları (Yükselen Trende Katılım):
    - Son yapılan GERÇEK alım fiyatına göre yükseliş referansı.
    - Optimize edilebilir yükseliş eşiği (%).
    - Optimize edilebilir ek alım miktarı (haftalık alımın çarpanı).
5. Ek Alım Kuralı: Bir gün içinde en fazla bir tür ek alım (dip VEYA momentum) yapılır.
6. Farklı Zaman Periyotları İçin Analiz (örn: 1, 3, 5 yıl).
7. Geçmiş Veri Üzerinden Backtest.
8. Detaylı Performans Metrikleri:
    - Net ROI (Return on Investment).
    - Ortalama Yıllık ve Aylık ROI.
    - Yıllık Volatilite (Coin bazlı).
    - Maksimum Düşüş (Max Drawdown - Coin bazlı).
9. Strateji Karşılaştırması:
    - En iyi optimize stratejinin detayları.
    - Sadece haftalık düzenli alım stratejisinin sonuçları ile karşılaştırma.
10. Aylık Ortalama Fiyat Değişim İstatistikleri.
11. Kullanıcı Dostu Konsol Çıktısı ve Öneri Sistemi.
12. İşlem Detaylarının CSV Dosyasına Kaydedilmesi (en iyi strateji için).
"""

import logging
import traceback
from datetime import datetime, timedelta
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
        logging.FileHandler("paxg_optimizer_v2.log", encoding='utf-8'), # Log dosyası adı güncellendi
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("paxg_optimizer_v2") # Logger adı güncellendi

# Binance client başlatma
client = Client("", "")


@lru_cache(maxsize=128)
def calculate_roi(initial_value, final_value):
    """ROI hesaplama fonksiyonu (önbellekli)"""
    if initial_value == 0:
        return 0
    return ((final_value - initial_value) / initial_value) * 100

def format_duration(seconds):
    """Süreyi dakika:saniye formatına çevirir"""
    minutes = int(seconds // 60)
    seconds = int(seconds % 60)
    return f"{minutes:02d}:{seconds:02d}"

def analyze_price_extremes(data_df, parite_name_for_logging=''):
    """Belirli bir parite için en yüksek ve en düşük fiyatları analiz eder"""
    max_price = data_df['close'].max()
    min_price = data_df['close'].min()
    max_date = data_df.loc[data_df['close'] == max_price, 'date'].iloc[0]
    min_date = data_df.loc[data_df['close'] == min_price, 'date'].iloc[0]
    
    logger.info(f"{parite_name_for_logging} Fiyat Ekstremleri: En Yüksek {max_price} ({max_date}), En Düşük {min_price} ({min_date})")
    return {
        'max_price': max_price,
        'min_price': min_price,
        'max_date': max_date,
        'min_date': min_date,
        'price_range': max_price - min_price,
        'price_range_percentage': ((max_price - min_price) / min_price) * 100 if min_price > 0 else 0
    }

def download_historical_data(symbol, years):
    """Geçmiş verileri indirir ve önbelleğe alır"""
    try:
        cache_dir = "data_cache"
        if not os.path.exists(cache_dir):
            os.makedirs(cache_dir)
        
        # Önbellek dosya adını daha spesifik yapalım ki eski scriptlerle karışmasın
        cache_file = os.path.join(cache_dir, f"{symbol}_{years}y_optimized_v2.pkl") 
        
        if os.path.exists(cache_file):
            logger.info(f"{symbol} için v2 optimize edilmiş önbellekten veri yüklendi")
            return pd.read_pickle(cache_file)
        
        end_date = datetime.now()
        start_date = end_date - timedelta(days=years*365)
        
        klines = client.get_historical_klines(
            symbol,
            Client.KLINE_INTERVAL_1DAY,
            start_date.strftime("%d %b %Y %H:%M:%S"),
            end_date.strftime("%d %b %Y %H:%M:%S")
        )
        
        df = pd.DataFrame(klines, columns=[
            'timestamp', 'open', 'high', 'low', 'close', 'volume',
            'close_time', 'quote_volume', 'trades', 'taker_buy_base',
            'taker_buy_quote', 'ignore'
        ])
        
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df['date'] = df['timestamp'].dt.date 
        df = df[['date', 'open', 'high', 'low', 'close', 'volume']].copy()
        for col in ['open', 'high', 'low', 'close', 'volume']:
            df[col] = pd.to_numeric(df[col], errors='coerce')
        
        df.dropna(inplace=True) 
        
        # Tarih sütununun datetime.date objeleri içerdiğinden emin olalım
        if not df.empty and not isinstance(df['date'].iloc[0], pd.Timestamp) and not isinstance(df['date'].iloc[0], type(datetime.now().date())):
             df['date'] = pd.to_datetime(df['date']).dt.date

        df.to_pickle(cache_file)
        logger.info(f"{symbol} için {len(df)} günlük veri indirildi ve v2 optimize önbelleğe kaydedildi")
        
        return df
        
    except Exception as e:
        logger.error(f"{symbol} için veri indirme hatası: {str(e)}")
        logger.error(traceback.format_exc())
        raise

def test_new_dca_strategy(df_historical_data, weekly_investment_usd, 
                            dip_buy_threshold_percent, dip_buy_investment_multiplier,
                            momentum_buy_threshold_percent, momentum_buy_investment_multiplier):
    """
    Optimize edilmiş DCA stratejisini (v2.3 - Dip Alımı + Momentum Alımı) test eder.
    - Her Pazartesi düzenli alım yapar.
    - Güncel fiyat, son yapılan alım fiyatına göre belirlenen eşik kadar düşerse ek alım yapar.
    - Güncel fiyat, son yapılan alım fiyatına göre belirlenen eşik kadar yükselirse ek (momentum) alım yapar.
    - Bir günde en fazla bir tür ek alım (dip veya momentum) yapılır.

    Args:
        df_historical_data (pd.DataFrame): 'date', 'close' sütunlarını içeren DataFrame.
        weekly_investment_usd (float): Haftalık yatırım miktarı.
        dip_buy_threshold_percent (float): Dip alım için düşüş eşiği.
        dip_buy_investment_multiplier (float): Dip alım için yatırım çarpanı.
        momentum_buy_threshold_percent (float): Momentum alımı için yükseliş eşiği.
        momentum_buy_investment_multiplier (float): Momentum alımı için yatırım çarpanı.
    Returns:
        tuple: (net_roi, volatility, max_dd, trades_list)
    """
    trades = []
    total_investment_usd = 0
    total_coins_held = 0
    commission_rate = 0.001 
    
    df = df_historical_data.copy()
    if df.empty or 'date' not in df.columns or 'close' not in df.columns:
        logger.warning("Geçmiş veri eksik veya hatalı (test_new_dca_strategy), test yapılamıyor.")
        return 0, 0, 0, []

    if not isinstance(df['date'].iloc[0], type(datetime.now().date())):
        try:
            df['date'] = pd.to_datetime(df['date']).dt.date
        except Exception as e:
            logger.error(f"Tarih formatı dönüştürme hatası (test_new_dca_strategy): {e}. Veri tipi: {type(df['date'].iloc[0])}")
            return 0, 0, 0, []

    df.sort_values(by='date', inplace=True)
    df.reset_index(drop=True, inplace=True)

    last_actual_buy_price = None # En son yapılan ALIMIN fiyatı (Pazartesi, dip, veya momentum)
    made_extra_buy_today = False # O gün dip veya momentum alımı yapıldı mı?

    for i in range(len(df)):
        current_date_obj = df.loc[i, 'date']
        current_price = df.loc[i, 'close']

        if current_price <= 0: 
            logger.warning(f"{current_date_obj}: Fiyat {current_price} geçersiz, işlem atlandı.")
            continue
        
        if i > 0 and df.loc[i, 'date'] != df.loc[i-1, 'date']:
            made_extra_buy_today = False # Günlük bayrağı sıfırla

        # 1. Düzenli Haftalık Alım (Her Pazartesi)
        if current_date_obj.weekday() == 0: 
            amount_to_invest_usd = weekly_investment_usd
            coins_bought_gross = amount_to_invest_usd / current_price
            fee = amount_to_invest_usd * commission_rate
            coins_bought_net = coins_bought_gross - (fee / current_price if current_price > 0 else 0)
            
            if coins_bought_net > 0:
                trades.append({
                    'date': current_date_obj,
                    'type': 'regular_weekly',
                    'price': current_price,
                    'amount_usd': amount_to_invest_usd,
                    'coin_amount': coins_bought_net,
                    'fee_usd': fee,
                    'parite': 'PAXGUSDT'
                })
                total_investment_usd += amount_to_invest_usd
                total_coins_held += coins_bought_net
                last_actual_buy_price = current_price 
                # Pazartesi alımı sonrası, o gün için ek alım bayrağını etkilemeyebiliriz,
                # çünkü Pazartesi günü hem düzenli alım hem de (eğer koşullar uyarsa ve henüz ek alım yapılmadıysa) dip/momentum alımı olabilir.
                # Ancak, kuralımız "bir günde en fazla bir tür ek alım" ise, Pazartesi alımı bir "ek alım" sayılmaz.
                # Bayrak (made_extra_buy_today) sadece dip veya momentum alımları için kullanılacak.
                logger.debug(f"{current_date_obj}: Düzenli haftalık alım {amount_to_invest_usd:.2f} USDT @ {current_price:.2f}")

        # Ek Alım Mantığı (Dip veya Momentum - Günde sadece biri)
        if not made_extra_buy_today and last_actual_buy_price is not None:
            # 2. Düşüşte Ek Alım (Dip Alımı)
            if dip_buy_threshold_percent > 0 and current_price < last_actual_buy_price * (1 - dip_buy_threshold_percent / 100):
                extra_amount_to_invest_usd = weekly_investment_usd * dip_buy_investment_multiplier
                extra_coins_bought_gross = extra_amount_to_invest_usd / current_price
                extra_fee = extra_amount_to_invest_usd * commission_rate
                extra_coins_bought_net = extra_coins_bought_gross - (extra_fee / current_price if current_price > 0 else 0)

                if extra_coins_bought_net > 0:
                    trades.append({
                        'date': current_date_obj,
                        'type': 'dip_buy',
                        'price': current_price,
                        'amount_usd': extra_amount_to_invest_usd,
                        'coin_amount': extra_coins_bought_net,
                        'fee_usd': extra_fee,
                        'parite': 'PAXGUSDT'
                    })
                    total_investment_usd += extra_amount_to_invest_usd
                    total_coins_held += extra_coins_bought_net
                    last_actual_buy_price = current_price 
                    made_extra_buy_today = True 
                    logger.debug(f"{current_date_obj}: Ek DİP alımı {extra_amount_to_invest_usd:.2f} USDT @ {current_price:.2f} (Ref: {last_actual_buy_price:.2f})")
            
            # 3. Yükselişte Ek Alım (Momentum Alımı)
            # Önemli: Eğer bir dip alımı zaten yapıldıysa (made_extra_buy_today = True ise), bu blok çalışmayacak.
            elif not made_extra_buy_today and momentum_buy_threshold_percent > 0 and current_price > last_actual_buy_price * (1 + momentum_buy_threshold_percent / 100):
                extra_amount_to_invest_usd = weekly_investment_usd * momentum_buy_investment_multiplier
                extra_coins_bought_gross = extra_amount_to_invest_usd / current_price
                extra_fee = extra_amount_to_invest_usd * commission_rate
                extra_coins_bought_net = extra_coins_bought_gross - (extra_fee / current_price if current_price > 0 else 0)

                if extra_coins_bought_net > 0:
                    trades.append({
                        'date': current_date_obj,
                        'type': 'momentum_buy',
                        'price': current_price,
                        'amount_usd': extra_amount_to_invest_usd,
                        'coin_amount': extra_coins_bought_net,
                        'fee_usd': extra_fee,
                        'parite': 'PAXGUSDT'
                    })
                    total_investment_usd += extra_amount_to_invest_usd
                    total_coins_held += extra_coins_bought_net
                    last_actual_buy_price = current_price 
                    made_extra_buy_today = True 
                    logger.debug(f"{current_date_obj}: Ek MOMENTUM alımı {extra_amount_to_invest_usd:.2f} USDT @ {current_price:.2f} (Ref: {last_actual_buy_price:.2f})")
    
    if total_investment_usd > 0 and not df.empty:
        final_value_of_remaining_coins = total_coins_held * df['close'].iloc[-1]
        total_portfolio_value_usd = final_value_of_remaining_coins
        
        net_roi = ((total_portfolio_value_usd - total_investment_usd) / total_investment_usd) * 100 if total_investment_usd != 0 else 0

        returns = df['close'].pct_change().dropna()
        volatility = returns.std() * np.sqrt(365) * 100 if not returns.empty else 0
        
        max_dd = 0
        if not returns.empty:
            cumulative_returns = (1 + returns).cumprod()
            if not cumulative_returns.empty:
                peak = cumulative_returns.expanding(min_periods=1).max()
                drawdown = (cumulative_returns - peak) / peak
                if not drawdown.empty and pd.notna(drawdown.min()):
                     max_dd = abs(drawdown.min()) * 100
            
        return net_roi, volatility, max_dd, trades
    
    return 0, 0, 0, []


def analyze_all_combinations(coin, years=5):
    """
    Farklı DCA optimizasyon parametre kombinasyonlarını (v2.3 - Dip + Momentum Alımı) analiz eder.
    """
    try:
        start_time = datetime.now()
        logger.info(f"[BAŞLANGIÇ] {coin} için v2.3 Dip+Momentum Alım DCA strateji analizi başlatılıyor ({years} yıllık veri)...")
        
        target_parite_symbol = f"{coin}USDT"
        
        logger.info(f"[BİLGİ] {target_parite_symbol} için geçmiş veriler indiriliyor...")
        historical_data_df = download_historical_data(target_parite_symbol, years)
        
        if historical_data_df is None or historical_data_df.empty:
            logger.error(f"{target_parite_symbol} için veri indirilemedi veya boş. Analiz durduruldu.")
            return None
        
        analyze_price_extremes(historical_data_df, target_parite_symbol)

        logger.info("\n[ANALİZ] v2.3 Dip+Momentum Alım DCA stratejileri test ediliyor...")
        
        weekly_buy_amount_usd = 100 
        
        dip_thresholds_config = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10] # 0: Dip alımı yok
        extra_buy_multipliers_config = [0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0] # 0: Dip alım miktarı sıfır (dip_thresh > 0 ise)
        
        momentum_thresholds_config = [0, 3, 5, 7, 10, 15] # 0: Momentum alımı yok
        momentum_multipliers_config = [0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5] # 0: Momentum alım miktarı sıfır (momentum_thresh > 0 ise)

        all_results = []
        param_combinations = []

        for dip_thresh in dip_thresholds_config:
            for dip_multi in extra_buy_multipliers_config:
                if dip_thresh == 0 and dip_multi != 0: continue # Dip alımı yoksa çarpanın anlamı yok
                if dip_thresh > 0 and dip_multi == 0: continue # Dip eşiği var ama çarpan 0 ise anlamsız
                
                for mom_thresh in momentum_thresholds_config:
                    for mom_multi in momentum_multipliers_config:
                        if mom_thresh == 0 and mom_multi != 0: continue # Momentum alımı yoksa çarpan anlamsız
                        if mom_thresh > 0 and mom_multi == 0: continue # Momentum eşiği var ama çarpan 0 ise anlamsız
                        
                        # En az bir tür ek alım aktif olmalı (ya da hiçbiri)
                        # Bu filtreleme, dip_thresh=0, dip_multi=0, mom_thresh=0, mom_multi=0 gibi sadece haftalık alım senaryosunu da kapsar.

                        param_combinations.append(
                            (historical_data_df, weekly_buy_amount_usd, 
                             dip_thresh, dip_multi, 
                             mom_thresh, mom_multi)
                        )
        
        actual_param_combinations = []
        # Tekrarlayan "sadece haftalık alım" senaryolarını (dip ve momentum eşikleri 0 ise) elemek için
        # ya da dip_thresh=0 ise dip_multi'nin sadece bir değeri (örn 0) ile, mom_thresh=0 ise mom_multi'nin sadece bir değeri (örn 0) ile test et
        seen_base_scenarios = set()

        for params in param_combinations:
            _, _, dt, dm, mt, mm = params
            # Eğer hem dip hem momentum alımı yoksa (sadece haftalık alım), bu senaryoyu sadece bir kez ekle
            if dt == 0 and mt == 0:
                scenario_key = (0,0,0,0) # dt, dm, mt, mm
                if scenario_key not in seen_base_scenarios:
                    actual_param_combinations.append(params)
                    seen_base_scenarios.add(scenario_key)
            # Eğer sadece dip alımı varsa, momentum parametreleri 0 olmalı
            elif dt > 0 and mt == 0:
                actual_param_combinations.append(params)
            # Eğer sadece momentum alımı varsa, dip parametreleri 0 olmalı
            elif dt == 0 and mt > 0:
                 actual_param_combinations.append(params)
            # Hem dip hem momentum alımı varsa
            elif dt > 0 and mt > 0:
                 actual_param_combinations.append(params)
        
        param_combinations = actual_param_combinations # Filtrelenmiş listeyi kullan

        logger.info(f"Toplam {len(param_combinations)} farklı strateji kombinasyonu test edilecek (anlamsız kombinasyonlar filtrelendi).")
        
        # Sıralı test
        for i, params_tuple in enumerate(param_combinations):
            df_data, week_inv, dip_th, dip_m, mom_th, mom_m = params_tuple
            current_params_dict = {
                'dip_thresh': dip_th, 'dip_multi': dip_m,
                'mom_thresh': mom_th, 'mom_multi': mom_m
            }
            if (i+1) % 50 == 0 or i == 0 or (i+1) == len(param_combinations) : # Loglama sıklığı ayarlandı
                 logger.info(f"Test {i+1}/{len(param_combinations)}: {current_params_dict}")

            try:
                net_roi, volatility, max_dd, trades = test_new_dca_strategy(
                    df_historical_data=df_data, 
                    weekly_investment_usd=week_inv,
                    dip_buy_threshold_percent=dip_th,
                    dip_buy_investment_multiplier=dip_m,
                    momentum_buy_threshold_percent=mom_th,
                    momentum_buy_investment_multiplier=mom_m
                )
                
                all_results.append({
                    'params': current_params_dict,
                    'net_roi': net_roi, 
                    'volatility': volatility, 
                    'max_dd': max_dd, 
                    'trades_count': len(trades),
                    'trades': trades 
                })
            except Exception as e:
                logger.error(f"Strateji testi sırasında hata (Parametreler: {current_params_dict}): {str(e)}")
                logger.error(traceback.format_exc())
                all_results.append({ 
                    'params': current_params_dict,
                    'net_roi': -999, 'volatility': -999, 'max_dd': 999, 
                    'trades_count': 0, 'trades': [], 'error': str(e)
                })

        if not all_results:
            logger.warning("Hiçbir strateji sonucu üretilemedi.")
            return None

        valid_results = [res for res in all_results if 'error' not in res and res['net_roi'] != -999]
        if not valid_results:
            logger.error("Tüm strateji testleri hatalı sonuçlandı veya geçerli sonuç üretmedi.")
            return None
            
        best_result = max(valid_results, key=lambda x: x['net_roi'])
        
        output_lines = []
        output_lines.append(f"\n{'='*90}")
        output_lines.append(f"{' '*5}PAXG OPTİMİZE DCA (Dip+Momentum Alım v2.3) ({coin} - {years} Yıl)")
        output_lines.append(f"{'='*90}\n")
        
        output_lines.append(f"Analiz Tarihi: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        output_lines.append(f"Analiz Süresi: {format_duration((datetime.now() - start_time).total_seconds())}")
        output_lines.append(f"Haftalık Düzenli Alım: {weekly_buy_amount_usd} USDT")
        output_lines.append(f"Test Edilen Kombinasyon Sayısı: {len(param_combinations)}\n")
        
        output_lines.append("EN İYİ OPTİMİZASYON PARAMETRELERİ VE SONUÇLARI (v2.3 - Dip+Momentum Alım):")
        output_lines.append("-"*80)
        bp = best_result['params']
        output_lines.append(f"  Dip Alım Eşiği (Son Alıma Göre): {bp['dip_thresh']}% ")
        output_lines.append(f"  Dip Alım Miktarı (Haftalık Alımın x Çarpanı): {bp['dip_multi']:.2f}x ({bp['dip_multi']*100:.0f}%)")
        output_lines.append(f"  Momentum Alım Eşiği (Son Alıma Göre): {bp['mom_thresh']}% ")
        output_lines.append(f"  Momentum Alım Miktarı (Haftalık Alımın x Çarpanı): {bp['mom_multi']:.2f}x ({bp['mom_multi']*100:.0f}%)")
        output_lines.append("  Performans Metrikleri:")
        output_lines.append(f"    Net ROI: {best_result['net_roi']:.2f}%")
        output_lines.append(f"    Yıllık Volatilite (Coin): {best_result['volatility']:.2f}%")
        output_lines.append(f"    Maksimum Düşüş (Coin): {best_result['max_dd']:.2f}%")
        
        baseline_strategy_params = {'dip_thresh': 0, 'dip_multi': 0, 'mom_thresh': 0, 'mom_multi': 0}
        baseline_result = next((res for res in valid_results if res['params'] == baseline_strategy_params), None)

        if baseline_result and baseline_result['params'] != best_result['params']:
            output_lines.append(Fore.LIGHTCYAN_EX + "\n  KARŞILAŞTIRMA: SADECE HAFTALIK DÜZENLİ ALIM STRATEJİSİ (Aynı Periyot İçin):")
            output_lines.append(Fore.LIGHTCYAN_EX + f"    (Parametreler: Dip Eşik %{baseline_result['params']['dip_thresh']}, Dip Çarpan {baseline_result['params']['dip_multi']:.2f}x, " +
                                f"Momentum Eşik %{baseline_result['params']['mom_thresh']}, Momentum Çarpan {baseline_result['params']['mom_multi']:.2f}x)")
            output_lines.append(Fore.LIGHTCYAN_EX + f"    Net ROI: {baseline_result['net_roi']:.2f}%")
            
            baseline_total_investment = sum(t['amount_usd'] for t in baseline_result.get('trades', []) if t.get('type') in ['regular_weekly', 'dip_buy', 'momentum_buy'])
            
            output_lines.append(Fore.LIGHTCYAN_EX + f"    Toplam Yatırılan Miktar: {baseline_total_investment:.2f} USDT")
            output_lines.append(Fore.LIGHTCYAN_EX + f"    Yıllık Volatilite (Coin): {baseline_result['volatility']:.2f}%")
            output_lines.append(Fore.LIGHTCYAN_EX + f"    Maksimum Düşüş (Coin): {baseline_result['max_dd']:.2f}%")
            output_lines.append(Fore.LIGHTCYAN_EX + f"    Toplam İşlem Sayısı: {baseline_result['trades_count']}")
        elif baseline_result and baseline_result['params'] == best_result['params']:
             output_lines.append(Fore.LIGHTGREEN_EX + "\n  (Not: Bu periyot için en iyi strateji zaten 'Sadece Haftalık Düzenli Alım' stratejisidir.)")
        
        total_trades = best_result['trades_count']
        regular_trades = sum(1 for t in best_result['trades'] if t['type'] == 'regular_weekly') if best_result['trades'] else 0
        dip_trades = sum(1 for t in best_result['trades'] if t['type'] == 'dip_buy') if best_result['trades'] else 0
        momentum_trades = sum(1 for t in best_result['trades'] if t['type'] == 'momentum_buy') if best_result['trades'] else 0

        output_lines.append("\n  İŞLEM DETAYLARI (En İyi Strateji):")
        output_lines.append(f"    Toplam İşlem Sayısı: {total_trades}")
        output_lines.append(f"    Düzenli Haftalık Alım Sayısı: {regular_trades} kez")
        output_lines.append(f"    Ek Düşüş Alımı Sayısı: {dip_trades} kez")
        output_lines.append(f"    Ek Momentum Alımı Sayısı: {momentum_trades} kez")
                
        total_investment = sum(t['amount_usd'] for t in best_result['trades'] if t['type'] in ['regular_weekly', 'dip_buy', 'momentum_buy']) if best_result['trades'] else 0
        total_fees_on_buy = sum(t['fee_usd'] for t in best_result['trades'] if t['type'] in ['regular_weekly', 'dip_buy', 'momentum_buy']) if best_result['trades'] else 0

        output_lines.append("\n  FİNANSAL ÖZET (En İyi Strateji):")
        output_lines.append(f"    Toplam Yatırılan Miktar (Alımlar İçin Brüt): {total_investment:.2f} USDT")
        output_lines.append(f"    Toplam Ödenen Komisyon (Alım): {total_fees_on_buy:.2f} USDT")

        if tabulate:
            output_lines.append("\n\nTÜM STRATEJİ KOMBİNASYONLARI (v2.3 - Dip+Momentum - Net ROI sıralı ilk 20):")
            headers = ["DipE(%)", "DipX(%)", "MomE(%)", "MomX(%)", "NetROI(%)", "MaxDD(%)", "Vol(%)", "İşlem#"]
            table_data = []
            sorted_results = sorted(valid_results, key=lambda x: x['net_roi'], reverse=True)
            for res in sorted_results[:20]: 
                p = res['params']
                table_data.append([
                    p['dip_thresh'], f"{p['dip_multi']*100:.0f}",
                    p['mom_thresh'], f"{p['mom_multi']*100:.0f}",
                    f"{res['net_roi']:.2f}", f"{res['max_dd']:.2f}",
                    f"{res['volatility']:.2f}", res['trades_count']
                ])
            if table_data:
                output_lines.append(tabulate(table_data, headers=headers, tablefmt="grid", floatfmt=".0f"))
            else:
                output_lines.append("Sıralanacak geçerli sonuç bulunamadı.")
        
        logger.info("\n".join(output_lines))
        
        if best_result['trades']:
            trades_df = pd.DataFrame(best_result['trades'])
            trades_filename = f"PAXG_best_optimized_v2.3_DipMomentum_trades_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            try:
                trades_df.to_csv(trades_filename, index=False, encoding='utf-8-sig')
                logger.info(f"En iyi stratejinin işlem detayları '{trades_filename}' dosyasına kaydedildi.")
            except Exception as e_csv:
                logger.error(f"CSV dosyasına yazma hatası ({trades_filename}): {str(e_csv)}")

        return best_result
        
    except Exception as e:
        logger.error(f"Optimizasyon analizi sırasında beklenmeyen ana hata: {str(e)}")
        logger.error(traceback.format_exc())
        return None

def calculate_and_display_average_monthly_price_stats(df_historical_data, coin_symbol):
    """
    Geçmiş verilere dayanarak bir coinin aylık ortalama fiyat düşüş yüzdesini hesaplar ve yazdırır.
    Düşüş, ayın açılış fiyatı ile ay içindeki en düşük fiyat arasındaki fark olarak hesaplanır.
    """
    if df_historical_data is None or df_historical_data.empty:
        logger.warning(f"{coin_symbol} için aylık düşüş istatistikleri hesaplanamadı (veri yok).")
        return

    df = df_historical_data.copy()
    if not isinstance(df['date'].iloc[0], pd.Timestamp):
        try:
            df['date'] = pd.to_datetime(df['date'])
        except Exception as e:
            logger.error(f"Tarih formatı dönüştürme hatası (aylık istatistikler): {e}")
            return
    
    df.set_index('date', inplace=True)
    
    monthly_drops = []
    
    # Ay başı (Month Start) frekansıyla gruplandırma
    monthly_groups = df.groupby(pd.Grouper(freq='MS'))
    
    for period_name, group_df in monthly_groups:
        if group_df.empty:
            continue
            
        month_open_price = group_df.iloc[0]['open'] # Ayın ilk gününün açılış fiyatı
        month_min_low_price = group_df['low'].min() # Ay içindeki en düşük 'low' fiyatı
        
        if pd.isna(month_open_price) or pd.isna(month_min_low_price) or month_open_price == 0:
            continue
            
        if month_min_low_price < month_open_price: # Sadece düşüşleri dikkate al
            drop_percentage = ((month_open_price - month_min_low_price) / month_open_price) * 100
            monthly_drops.append(drop_percentage)
            
    if monthly_drops:
        average_monthly_drop = np.mean(monthly_drops)
        median_monthly_drop = np.median(monthly_drops)
        max_monthly_drop = np.max(monthly_drops)

        output_lines = []
        output_lines.append(Fore.BLUE + Style.BRIGHT + "\n╔═════════════════════════════════════════════════════════════════════════════╗")
        output_lines.append(Fore.BLUE + Style.BRIGHT + f"║ {coin_symbol.upper()} İÇİN AYLIK FİYAT DÜŞÜŞ İSTATİSTİKLERİ (Son ~{len(df)//30} Ay Verisi)    ║")
        output_lines.append(Fore.BLUE + Style.BRIGHT + "╚═════════════════════════════════════════════════════════════════════════════╝")
        output_lines.append(f"  {coin_symbol.upper()} fiyatının bir ay içinde, ay başı açılış fiyatına göre yaşadığı düşüşler incelenmiştir:")
        output_lines.append(f"    Ortalama Aylık Düşüş Yüzdesi: {average_monthly_drop:.2f}%")
        output_lines.append(f"    Medyan Aylık Düşüş Yüzdesi: {median_monthly_drop:.2f}% (Düşüşlerin orta değeri)")
        output_lines.append(f"    Gözlemlenen En Yüksek Aylık Düşüş Yüzdesi: {max_monthly_drop:.2f}%")
        output_lines.append(Fore.LIGHTBLACK_EX + "  (Not: Bu istatistik, yalnızca fiyatın düştüğü ayları ve ay içi en düşük seviyeyi dikkate alır.)")
        
        # Hem konsola hem loga yazdır
        for line in output_lines:
            print(line)
            if Fore.BLUE in line or Fore.LIGHTBLACK_EX in line: # Renk kodlarını logdan temizle
                clean_line = line.replace(Fore.BLUE, "").replace(Style.BRIGHT, "").replace(Fore.LIGHTBLACK_EX, "")
                logger.info(clean_line.strip())    
            else:
                 logger.info(line.strip())
    else:
        print(Fore.YELLOW + f"{coin_symbol.upper()} için hesaplanacak anlamlı aylık düşüş verisi bulunamadı.")
        logger.info(f"{coin_symbol.upper()} için hesaplanacak anlamlı aylık düşüş verisi bulunamadı.")

def main():
    print(Fore.CYAN + Style.BRIGHT + "\n╔═════════════════════════════════════════════════════════════╗")
    print(Fore.CYAN + Style.BRIGHT + "║ PAXG OPTİMİZE DCA (Dip+Momentum Alım v2.3) ANALİZÖRÜ      ║")
    print(Fore.CYAN + Style.BRIGHT + "╚═════════════════════════════════════════════════════════════╝")
    
    while True:
        coin_symbol_input = input(Fore.YELLOW + "Lütfen analiz etmek istediğiniz coin sembolünü girin (örn: BTC, ETH, SOL) veya çıkmak için 'q' yazın: " + Style.RESET_ALL).upper()
        if coin_symbol_input.lower() == 'q':
            print(Fore.GREEN + "Programdan çıkılıyor. Hoşçakalın!")
            sys.exit()
        if coin_symbol_input:
            coin_symbol = coin_symbol_input
            break
        else:
            print(Fore.RED + "Geçerli bir sembol girmediniz. Lütfen tekrar deneyin.")

    print(Fore.YELLOW + f"⏱️  Başlangıç: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(Fore.GREEN + f"\nHoş geldiniz! Bu araç, {coin_symbol} için Dip Alımı ve Momentum Alımı içeren optimize edilmiş DCA stratejisi analizi yapar.")
    print(Fore.GREEN + "Haftalık düzenli alımlara ek olarak, son alım fiyatına göre belirlenen düşüşlerde veya yükselişlerde ek alımlar yaparak ROI optimizasyonu hedeflenir.\\n")
    
    weekly_buy_amount_usd = 100 
    
    analysis_periods_years = [1, 3, 5] 
    all_periods_best_results = []
    longest_period_data_df = None # En uzun periyodun verisini saklamak için

    print(Fore.LIGHTMAGENTA_EX + f"🔍 {coin_symbol} için {', '.join(map(str, analysis_periods_years))} yıllık periyotlarda Dip+Momentum Alım (v2.3) DCA analizleri başlatılıyor...")
    print(Fore.LIGHTBLACK_EX + "-" * 70)
  
    for years_to_analyze in analysis_periods_years:
        print(Fore.BLUE + Style.BRIGHT + f"\n▶️  {years_to_analyze} YILLIK PERİYOT ({coin_symbol.upper()}) ANALİZİ BAŞLATILIYOR...")
        logger.info(f"== {years_to_analyze} YILLIK PERİYOT ({coin_symbol.upper()}) İÇİN ANALİZ BAŞLIYOR ==")
        try:
            # Veriyi burada indirip, en uzun olanı saklayalım
            current_period_data_df = download_historical_data(f"{coin_symbol}USDT", years_to_analyze)
            if longest_period_data_df is None or (current_period_data_df is not None and len(current_period_data_df) > len(longest_period_data_df)):
                longest_period_data_df = current_period_data_df

            if current_period_data_df is None or current_period_data_df.empty:
                logger.error(f"{coin_symbol}USDT için {years_to_analyze} yıllık veri indirilemedi veya boş. Analiz atlanıyor.")
                print(Fore.RED + Style.BRIGHT + f"❌ {years_to_analyze} yıllık periyot için veri alınamadı, analiz atlanıyor.")
                continue

            # analyze_all_combinations fonksiyonu coin_symbol'ü parametre olarak alır.
            best_strategy_for_period = analyze_all_combinations(coin_symbol, years=years_to_analyze) # coin_symbol parametre olarak gönderiliyor
            
            if best_strategy_for_period:
                all_periods_best_results.append({
                    'period_years': years_to_analyze,
                    'coin_symbol': coin_symbol, # Sonuçlara coin sembolünü de ekleyelim
                    'params': best_strategy_for_period['params'],
                    'net_roi': best_strategy_for_period['net_roi'],
                    'volatility': best_strategy_for_period['volatility'],
                    'max_dd': best_strategy_for_period['max_dd'],
                    'trades_count': best_strategy_for_period['trades_count']
                })
                print(Fore.GREEN + f"🏁 {years_to_analyze} yıllık {coin_symbol.upper()} periyot analizi tamamlandı.") # Dinamik coin
            else:
                print(Fore.RED + Style.BRIGHT + f"❌ {years_to_analyze} yıllık {coin_symbol.upper()} periyot için analiz sonuç üretmedi veya hata oluştu.") # Dinamik coin
            
        except KeyboardInterrupt:
            print(Fore.YELLOW + f"\n🛑 {years_to_analyze} yıllık {coin_symbol.upper()} periyot analizi kullanıcı tarafından iptal edildi.") # Dinamik coin
            logger.warning(f"{years_to_analyze} yıllık {coin_symbol.upper()} periyot analizi kullanıcı tarafından iptal edildi.") # Dinamik coin
        except Exception as e:
            print(Fore.RED + Style.BRIGHT + f"\n❌ {years_to_analyze} yıllık {coin_symbol.upper()} periyotta ana bir hata oluştu: {str(e)}") # Dinamik coin
            logger.error(f"{years_to_analyze} yıllık {coin_symbol.upper()} periyotta programın ana çalışmasında hata: {str(e)}\n{traceback.format_exc()}") # Dinamik coin
        print(Fore.LIGHTBLACK_EX + "-" * 70)

    print(Fore.GREEN + Style.BRIGHT + f"\n✅ {coin_symbol.upper()} için tüm periyotlar için optimizasyon analizleri ve raporlamalar tamamlandı.") # Dinamik coin
    
    if analysis_periods_years:
        max_period_for_stats = max(analysis_periods_years)
        logger.info(f"{max_period_for_stats} yıllık veri {coin_symbol.upper()} aylık düşüş istatistikleri için indiriliyor...") # Dinamik coin
        stats_data_df = download_historical_data(f"{coin_symbol.upper()}USDT", max_period_for_stats) # Dinamik coin
        calculate_and_display_average_monthly_price_stats(stats_data_df, coin_symbol.upper()) # Dinamik coin

    if all_periods_best_results:
        # Sadece mevcut coin_symbol için sonuçları filtrele (eğer birden fazla coin analizi yapılırsa diye, ama şu an tek coin)
        current_coin_results = [res for res in all_periods_best_results if res['coin_symbol'] == coin_symbol]

        if not current_coin_results:
            print(Fore.RED + Style.BRIGHT + f"\n{coin_symbol.upper()} için özetlenecek sonuç bulunamadı.")
            # ... (main fonksiyonunun geri kalanı)
        else: # current_coin_results varsa devam et
            print(Fore.CYAN + Style.BRIGHT + f"\n╔═════════════════════════════════════════════════════════════════════════════╗")
            print(Fore.CYAN + Style.BRIGHT + f"║ {coin_symbol.upper()} İÇİN TÜM PERİYOTLARIN EN İYİ STRATEJİ ÖZETLERİ (v2.3)       ║") # Dinamik coin
            print(Fore.CYAN + Style.BRIGHT + f"╚═════════════════════════════════════════════════════════════════════════════╝")

            summary_table_data = []
            headers = ["Periyot (Yıl)", "Net ROI(%)", "Dip E(%)", "Dip X(%)", "Mom E(%)", "Mom X(%)", "MaxDD(%)", "Vol(%)", "İşlem #"]
            
            for result in current_coin_results: # Filtrelenmiş sonuçları kullan
                p = result['params']
                summary_table_data.append([
                    result['period_years'],
                    f"{result['net_roi']:.2f}",
                    p['dip_thresh'], f"{p['dip_multi']*100:.0f}",
                    p['mom_thresh'], f"{p['mom_multi']*100:.0f}",
                    f"{result['max_dd']:.2f}", f"{result['volatility']:.2f}", result['trades_count']
                ])
            
            if tabulate and summary_table_data:
                print(tabulate(summary_table_data, headers=headers, tablefmt="grid"))
            elif summary_table_data: 
                print("\n" + ", ".join(headers))
                for row in summary_table_data:
                    print(", ".join(map(str, row)))
            else: # Bu else bloğu current_coin_results kontrolünden sonra gereksiz olabilir, yukarıda zaten var
                print(Fore.YELLOW + f"{coin_symbol.upper()} için özetlenecek sonuç bulunamadı.") # Dinamik coin

            best_overall_result_for_current_coin = max(current_coin_results, key=lambda x: x['net_roi'])
            
            print(Fore.MAGENTA + Style.BRIGHT + f"\n\n╔═════════════════════════════════════════════════════════════════════════════╗")
            print(Fore.MAGENTA + Style.BRIGHT + f"║ {coin_symbol.upper()} İÇİN ASİSTANIN ÖNERİSİ (v2.3 En Yüksek Net ROI Odaklı)      ║") # Dinamik coin
            print(Fore.MAGENTA + Style.BRIGHT + f"╚═════════════════════════════════════════════════════════════════════════════╝")
            
            bop = best_overall_result_for_current_coin['params']  # Değişken adını netleştirelim
            total_roi_fraction = best_overall_result_for_current_coin['net_roi'] / 100
            n_years = best_overall_result_for_current_coin['period_years']
            annualized_roi_percent = 0
            monthly_roi_percent = 0

            if n_years > 0:
                annualized_roi_fraction = ((1 + total_roi_fraction)**(1 / n_years)) - 1
                annualized_roi_percent = annualized_roi_fraction * 100
                monthly_roi_fraction = ((1 + annualized_roi_fraction)**(1 / 12)) - 1
                monthly_roi_percent = monthly_roi_fraction * 100
            
            print(Fore.YELLOW + f"\n🏆 {coin_symbol.upper()} için tüm periyotlar arasında en yüksek Net ROI ({best_overall_result_for_current_coin['net_roi']:.2f}%) " # Dinamik coin
                  f"{n_years} yıllık veri periyodunda elde edilmiştir.")
            print(f"  Bu stratejinin {n_years} yıllık toplam getirisine göre:")
            print(f"    Ortalama Yıllık Getiri (CAGR): {annualized_roi_percent:.2f}% ")
            print(f"    Ortalama Aylık Getiri: {monthly_roi_percent:.2f}% ")

            print(f"\n  Önerilen Strateji Parametreleri ({coin_symbol.upper()} için):") # Dinamik coin
            print(f"    Dip Alım Eşiği (Son Alıma Göre): {bop['dip_thresh']}%")
            print(f"    Dip Alım Miktarı (Haftalık Alımın x Çarpanı): {bop['dip_multi']:.2f}x ({bop['dip_multi']*100:.0f}%)")
            print(f"    Momentum Alım Eşiği (Son Alıma Göre): {bop['mom_thresh']}%")
            print(f"    Momentum Alım Miktarı (Haftalık Alımın x Çarpanı): {bop['mom_multi']:.2f}x ({bop['mom_multi']*100:.0f}%)")
            print(f"  Bu strateji ile elde edilen diğer metrikler:")
            print(f"    Yıllık Volatilite (Coin): {best_overall_result_for_current_coin['volatility']:.2f}%")
            print(f"    Maksimum Düşüş (Coin): {best_overall_result_for_current_coin['max_dd']:.2f}%")
            print(f"    Toplam İşlem Sayısı: {best_overall_result_for_current_coin['trades_count']}")

            print(Fore.GREEN + "\n  Neden Bu Öneri?")
            print(Fore.GREEN + "  Bu strateji, test edilen tüm zaman aralıkları ve konfigürasyonlar arasında en yüksek Net ROI'yi (Net Getiri Oranı) "
                  "sağlamıştır. Bu, yapılan toplam yatırıma kıyasla en fazla kârın elde edildiği anlamına gelir.")
            
            print(Fore.LIGHTBLUE_EX + "\n  ÖNEMLİ NOT:")
            print(Fore.LIGHTBLUE_EX + "  Bu sadece bir öneridir ve geçmiş verilere dayanmaktadır. Geçmiş performans, gelecekteki sonuçların garantisi değildir.")
            print(Fore.LIGHTBLUE_EX + "  Farklı zaman periyotları için yukarıda listelenen en iyi sonuçları inceleyerek kendi risk toleransınıza, "
                  "yatırım hedeflerinize ve piyasa beklentilerinize en uygun stratejiyi seçmeniz önemlidir.")
            print(Fore.LIGHTBLUE_EX + "  Örneğin, daha düşük maksimum düşüş (MaxDD) veya daha düşük volatiliteye sahip bir stratejiyi, "
                  "biraz daha düşük ROI pahasına tercih edebilirsiniz.")

            print(Fore.CYAN + f"\n  {coin_symbol.upper()} İÇİN ÖNERİLEN STRATEJİNİN UYGULAMA ÖZETİ:") # Dinamik coin
            dip_buy_amount_example_usd = weekly_buy_amount_usd * bop['dip_multi']
            summary_text = f"  Özetle: Her Pazartesi {weekly_buy_amount_usd} USDT değerinde düzenli {coin_symbol.upper()} alımı yapın. " \
                           f"Ek olarak, en son gerçekleştirdiğiniz alım fiyatına kıyasla {coin_symbol.upper()} fiyatı %{bop['dip_thresh']} oranında düştüğünde, " \
                           f"normal haftalık yatırımınızın {bop['dip_multi']:.2f} katı ({bop['dip_multi']*100:.0f}%), yani yaklaşık {dip_buy_amount_example_usd:.2f} USDT, kadar ek {coin_symbol.upper()} alımı yapın."

            if bop['mom_thresh'] > 0 and bop['mom_multi'] > 0:
                momentum_buy_amount_example_usd = weekly_buy_amount_usd * bop['mom_multi']
                summary_text += f" Ayrıca, {coin_symbol.upper()} fiyatı son alımınıza göre %{bop['mom_thresh']} yükseldiğinde, " \
                                f"haftalık yatırımınızın {bop['mom_multi']:.2f} katı ({bop['mom_multi']*100:.0f}%), yani yaklaşık {momentum_buy_amount_example_usd:.2f} USDT, kadar daha alım yapın."
            else:
                summary_text += f" Bu analize göre {coin_symbol.upper()} için en optimal stratejide, yükselişlerde ek (momentum) alım yapmanız önerilmemektedir."
            
            print(Fore.CYAN + summary_text)

    else: # all_periods_best_results boş ise (yani hiçbir periyot için sonuç yoksa)
        print(Fore.RED + Style.BRIGHT + f"\n{coin_symbol.upper()} için hiçbir periyotta analiz sonucu üretilemedi veya tüm analizler hatalı sonuçlandı.") # Dinamik coin

    print(Fore.LIGHTBLACK_EX + "\n" + "-" * 70)
    print(Fore.LIGHTBLACK_EX + "\nTeşekkürler! Program sonlandı.")

if __name__ == "__main__":
    main() 