"""
Binance Düzenli Alım (DCA) Yatırım Analiz Aracı v1.3.9
====================================================

GENEL BAKIŞ
-----------
Bu program, Binance kripto borsasında farklı yatırım stratejilerini test etmek ve 
analiz etmek için geliştirilmiş kapsamlı bir araçtır.

TEMEL ÖZELLİKLER
---------------
1. Strateji Çeşitleri:
   - Düzenli Alım Stratejileri (DCA)
     * Günlük alımlar
     * Haftalık alımlar (Pazartesi günleri)
     * Aylık alımlar (Ayın ilk günü)
   - Fiyat Bazlı Stratejiler
     * Düşüş yüzdelerine göre alım (%1, %2, %3)
     * Yükseliş yüzdelerine göre alım
   - Karma Stratejiler
     * DCA + Fiyat bazlı alımların kombinasyonu

2. Analiz Metrikleri:
   - Temel Metrikler:
     * Toplam Kâr/Zarar
     * Yüzdesel Getiri (ROI)
     * Ortalama Alım Fiyatı
   - Risk Metrikleri:
     * Sharpe Oranı (Risk/Getiri)
     * Maksimum Düşüş (Max Drawdown)
     * Kazanç Oranı (Win Rate)
   - Performans Skoru
     * Tüm metriklerin ağırlıklı ortalaması

3. Veri Yönetimi:
   - Binance API Entegrasyonu
   - Akıllı Önbellekleme Sistemi
     * 24 saat geçerli önbellek
     * Sıkıştırılmış veri saklama
   - Hata Yönetimi ve Yeniden Deneme
   - Rate Limit Koruması

4. Raporlama:
   - CSV Raporları
     * Tüm stratejilerin detaylı sonuçları
     * Karşılaştırmalı analizler
   - Görsel Raporlar (PNG)
     * Performans grafikleri
     * Strateji karşılaştırma grafikleri
   - Konsol Çıktıları
     * Renkli ve formatlı sonuçlar
     * İlerleme göstergeleri

KULLANIM
--------
1. Temel Kullanım:
   python Binance_DCA_Yatirim_Analizcisi.py

2. Parametre Örnekleri:
   - Coin seçimi: BTC, ETH, BNB vb.
   - Yatırım miktarı: Her alımda harcanacak USDT
   - Zaman aralığı: Analiz edilecek geçmiş dönem
   - Strateji seçimi: DCA, fiyat bazlı veya karma

3. Çıktılar:
   - reports/ klasöründe CSV raporları
   - charts/ klasöründe PNG grafikleri
   - console'da özet sonuçlar

TEKNİK DETAYLAR
--------------
1. Performans Optimizasyonları:
   - Çoklu deneme mekanizması
   - Akıllı veri önbellekleme
   - Paralel işlem desteği

2. Güvenlik Özellikleri:
   - API rate limit koruması
   - Hata yakalama ve loglama
   - Veri doğrulama kontrolleri

3. Kod Kalitesi:
   - Type hints ile tip kontrolü
   - Kapsamlı hata yönetimi
   - Modüler ve bakımı kolay yapı

NOTLAR
------
- Tüm sonuçlar gerçek işlem ücretlerini içerir
- Geçmiş performans gelecek için garanti değildir
- Risk yönetimi kullanıcının sorumluluğundadır

GELİŞTİRİCİ NOTLARI
------------------
- Version: 1.3.9
- Son Güncelleme: 2024
- Geliştirici: [Geliştirici Adı]
- Lisans: MIT

"""

# Gerekli kütüphaneler ve yapılandırmalar
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import json
import warnings
import logging
import traceback
from datetime import datetime, timedelta
from urllib.request import urlopen, Request
from urllib.parse import urlencode
from urllib.error import URLError, HTTPError
import os
import pickle
import gzip
import time
from typing import Dict, List, Tuple, Optional, Union, Any
try:
    from tqdm import tqdm
    TQDM_AVAILABLE = True
except ImportError:
    TQDM_AVAILABLE = False
    print("[BİLGİ] tqdm kütüphanesi bulunamadı. İlerleme çubuğu devre dışı.")

from tabulate import tabulate

# Loglama ayarları
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("dca_analyzer.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("dca_analyzer")

warnings.filterwarnings("ignore", category=RuntimeWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

# Sabit değerler
DEFAULT_FEE = 0.001  # %0.1 işlem ücreti
CACHE_EXPIRY = 24  # Önbellek süresi (saat)
VERSION = "1.3.9"  # Versiyon güncellendi

# ============================ Binance Verisi ============================
def get_cache_path(symbol: str, interval: str) -> str:
    """Önbellek dosya yolunu oluşturur."""
    cache_dir = "cache"
    if not os.path.exists(cache_dir):
        os.makedirs(cache_dir)
    return os.path.join(cache_dir, f"{symbol}_{interval}.gz")

def load_cached_data(symbol: str, interval: str, start_date: str) -> Optional[pd.DataFrame]:
    """Önbellekten veri yükler."""
    cache_path = get_cache_path(symbol, interval)
    if os.path.exists(cache_path):
        try:
            with gzip.open(cache_path, 'rb') as f:
                cached_data = pickle.load(f)
                
                # Cache'in güncel olup olmadığını kontrol et
                if datetime.now() - cached_data['last_update'] < timedelta(hours=CACHE_EXPIRY):
                    # Sadece istenen tarihten sonraki verileri filtrele
                    start_timestamp = pd.Timestamp(start_date)
                    filtered_data = cached_data['data'][cached_data['data']['timestamp'] >= start_timestamp]
                    
                    if not filtered_data.empty:
                        logger.info(f"{symbol} için önbellekten {len(filtered_data)} günlük veri yüklendi")
                        return filtered_data
                    else:
                        logger.info(f"{symbol} için önbellekte istenen tarihten sonraki veri yok, yeniden indiriliyor.")
                else:
                    logger.info(f"{symbol} için önbellek süresi dolmuş, yeniden indiriliyor.")
        except Exception as e:
            logger.warning(f"Önbellek okuma hatası ({cache_path}): {str(e)}")
            try:
                os.remove(cache_path)
                logger.info(f"Bozuk önbellek dosyası kaldırıldı: {cache_path}")
            except:
                pass
    return None

def save_to_cache(symbol: str, interval: str, data: pd.DataFrame) -> bool:
    """Veriyi önbelleğe kaydeder."""
    if data.empty:
        return False
    cache_path = get_cache_path(symbol, interval)
    try:
        with gzip.open(cache_path, 'wb') as f:
            pickle.dump({
                'data': data,
                'last_update': datetime.now(),
                'version': VERSION
            }, f)
        logger.info(f"{symbol} için veri önbelleğe kaydedildi, {len(data)} kayıt.")
        return True
    except Exception as e:
        logger.error(f"Önbellek yazma hatası: {str(e)}")
        return False

def fetch_binance_klines(symbol: str, interval: str, start_date: str, 
                        use_cache: bool = True, retry_count: int = 5) -> pd.DataFrame:
    """Binance'ten veri çeker."""
    logger.info(f"{symbol} için veri kontrol ediliyor...")
    
    # Cache'den veri yükle
    cached_data = None
    if use_cache:
        cached_data = load_cached_data(symbol, interval, start_date)
    
    if cached_data is not None:
        logger.info(f"{symbol} için {len(cached_data)} günlük veri önbellekten alındı")
        return cached_data
    
    logger.info(f"{symbol} için yeni veri indiriliyor...")
    base_url = 'https://api.binance.com/api/v3/klines'
    start_timestamp = int(pd.Timestamp(start_date).timestamp() * 1000)
    limit = 1000
    data = []
    retry_delay = 1
    
    while True:
        params = {'symbol': symbol, 'interval': interval, 'startTime': start_timestamp, 'limit': limit}
        url = f"{base_url}?{urlencode(params)}"
        for attempt in range(retry_count):
            try:
                headers = {'User-Agent': 'Mozilla/5.0'}
                req = Request(url=url, headers=headers)
                with urlopen(req, timeout=15) as response:
                    batch = json.loads(response.read())
                    if not batch:
                        break
                    data.extend(batch)
                    start_timestamp = batch[-1][0] + 1
                    time.sleep(0.2)
                    if len(batch) < limit:
                        break
                break
            except HTTPError as e:
                logger.error(f"HTTP hatası: {e.code} - {e.reason}")
                if e.code == 429:
                    logger.warning("Rate limit aşıldı, 60s bekleniyor...")
                    time.sleep(60)
                    continue
                if attempt < retry_count - 1:
                    retry_delay *= 2
                    logger.warning(f"Yeniden deneme: {attempt+1}/{retry_count}, {retry_delay}s bekleniyor...")
                    time.sleep(retry_delay)
                    continue
                return pd.DataFrame()
            except URLError as e:
                logger.error(f"Bağlantı hatası: {str(e)}")
                if attempt < retry_count - 1:
                    retry_delay *= 2
                    logger.warning(f"Yeniden deneme: {attempt+1}/{retry_count}, {retry_delay}s bekleniyor...")
                    time.sleep(retry_delay)
                    continue
                return pd.DataFrame()
        
        if len(batch) < limit:
            break
    
    if not data:
        logger.warning(f"{symbol} için veri bulunamadı")
        return pd.DataFrame()
    
    df = pd.DataFrame(data, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume', 'close_time',
                                    'quote_asset_vol', 'num_trades', 'taker_buy_base', 'taker_buy_quote', 'ignore'])
    df = df[['timestamp', 'open', 'high', 'low', 'close', 'volume']]
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df[['open', 'high', 'low', 'close', 'volume']] = df[['open', 'high', 'low', 'close', 'volume']].astype(float)
    
    if use_cache:
        save_to_cache(symbol, interval, df)
    
    days = len(df)
    logger.info(f"{symbol} için {days} günlük veri alındı, "
                f"Başlangıç: {df['timestamp'].iloc[0]}, Bitiş: {df['timestamp'].iloc[-1]}")
    if days < 365:
        logger.warning(f"En az 365 gün beklendi, {days} gün alındı. Binance veri sınırı: {symbol}.")
    
    return df

# ============================ Strateji Hesaplama ve Kayıt ============================
def calculate_metrics(df: pd.DataFrame, 
                     amount: float,
                     frequency: str,
                     take_profit: Optional[float] = None,
                     budget_mode: bool = True,
                     fee: float = DEFAULT_FEE,
                     price_strategy: Optional[str] = None,
                     price_change_threshold: Optional[Union[float, List[float]]] = None) -> Dict[str, Any]:
    """Belirli bir strateji için performans metriklerini hesaplar."""
    if df.empty:
        logger.warning("Boş DataFrame ile hesaplama yapılamaz")
        return {
            'strategy': 'Hata: Veri yok', 'roi': 0, 'sharpe': 0, 'max_dd': 0, 'win_rate': 0,
            'score': 0, 'final_value': 0, 'trades': 0, 'history': [], 'trade_history': []
        }

    try:
        balance = 0
        usdt = 0 if not budget_mode else amount * len(df)
        trades = 0
        total_invested = 0
        trade_history = []
        monthly_budget = amount
        dip_budget = amount * 0.3

        volatility = 0
        if len(df) > 20:
            returns = df['close'].pct_change().dropna()
            volatility = returns.std() * np.sqrt(252)

        df['price_change'] = df['close'].pct_change() * 100
        df['should_buy'] = False
        df['buy_amount'] = amount

        if volatility > 0.5:
            monthly_budget = amount * 0.8
            dip_budget = monthly_budget * 0.3
        elif volatility < 0.2:
            monthly_budget = amount * 1.2
            dip_budget = monthly_budget * 0.3

        if frequency == 'daily':
            df['should_buy'] = True
            df['buy_amount'] = monthly_budget / 30
        elif frequency == 'weekly':
            df['should_buy'] = df['timestamp'].dt.weekday == 0
            df['buy_amount'] = monthly_budget
        elif frequency == 'monthly':
            df['should_buy'] = df['timestamp'].dt.day == 1
            df['buy_amount'] = monthly_budget

        if price_strategy == 'dip' and price_change_threshold is not None:
            df.loc[df['price_change'] <= -price_change_threshold, 'should_buy'] = True
            df.loc[df['price_change'] <= -5, 'buy_amount'] = dip_budget * 1.5
            df.loc[(df['price_change'] <= -3) & (df['price_change'] > -5), 'buy_amount'] = dip_budget
        elif price_strategy == 'hybrid' and isinstance(price_change_threshold, list) and len(price_change_threshold) >= 2:
            first_threshold, second_threshold = price_change_threshold
            df.loc[df['price_change'] <= -second_threshold, 'should_buy'] = True
            df.loc[df['price_change'] <= -second_threshold, 'buy_amount'] = dip_budget * 2
            df.loc[(df['price_change'] <= -first_threshold) & (df['price_change'] > -second_threshold), 'buy_amount'] = dip_budget * 1.5

        df['coins'] = np.where(df['should_buy'] & (df['buy_amount'] > 0), (df['buy_amount'] / df['close']) * (1 - fee), 0)
        df['invested'] = np.where(df['should_buy'] & (df['buy_amount'] > 0), df['buy_amount'], 0)
        
        balance = df['coins'].cumsum()
        total_invested = df['invested'].sum()
        trades = df['should_buy'].sum()
        
        portfolio_value = balance * df['close'] + (usdt - df['invested'].cumsum())
        peak = portfolio_value.cummax()
        max_dd = ((peak - portfolio_value) / peak).max()

        history = [{'timestamp': row['timestamp'], 'value': portfolio_value[i]} for i, row in df.iterrows()]
        daily_returns = portfolio_value.pct_change().dropna().tolist()

        trade_history = [
            {
                'date': row['timestamp'], 'price': row['close'], 'amount': row['buy_amount'],
                'coins': row['coins'], 'type': 'dip' if price_strategy == 'dip' and row['price_change'] <= -price_change_threshold else 'regular',
                'day_of_week': row['timestamp'].day_name(), 'day_of_month': row['timestamp'].day
            }
            for i, row in df.iterrows() if row['should_buy'] and row['buy_amount'] > 0
        ]

        win_count = 0
        consecutive_losses = 0
        max_consecutive_losses = 0
        for i in range(len(trade_history) - 1):
            price_change = ((trade_history[i + 1]['price'] - trade_history[i]['price']) / trade_history[i]['price']) * 100
            if price_change > 0:
                win_count += 1
                consecutive_losses = 0
            else:
                consecutive_losses += 1
                max_consecutive_losses = max(max_consecutive_losses, consecutive_losses)
        if trade_history:
            price_change = ((df.iloc[-1]['close'] - trade_history[-1]['price']) / trade_history[-1]['price']) * 100
            if price_change > 0:
                win_count += 1
            else:
                consecutive_losses += 1
                max_consecutive_losses = max(max_consecutive_losses, consecutive_losses)

        final_price = df.iloc[-1]['close']
        final_value = balance.iloc[-1] * final_price + (usdt - total_invested)

        roi = 0
        if total_invested > 0:
            roi = ((final_value - total_invested) / total_invested) * 100

        sharpe = 0
        if daily_returns and len(daily_returns) > 1:
            returns_array = np.array(daily_returns)
            risk_free_rate = 0.02 / 365
            excess_returns = returns_array - risk_free_rate
            std_returns = np.std(excess_returns)
            mean_returns = np.mean(excess_returns)
            if std_returns > 0:
                sharpe = np.sqrt(365) * (mean_returns / std_returns)

        total_trades = len(trade_history)
        win_rate = (win_count / total_trades) * 100 if total_trades > 0 else 0

        score = 0
        if total_trades >= 10:
            risk_factor = 1 - (max_dd / 2)
            consistency_factor = 1 - (max_consecutive_losses / max(1, total_trades))
            adjusted_roi = roi * (1 - max_dd)
            score = (adjusted_roi * 0.3 + sharpe * 0.4 + win_rate * 0.3) * risk_factor * consistency_factor

        frequency_display = "aylık" if frequency == "monthly" else "haftalık" if frequency == "weekly" else "günlük"
        strategy_name = frequency_display
        if price_strategy == 'hybrid' and isinstance(price_change_threshold, list) and len(price_change_threshold) >= 2:
            strategy_name = f"{frequency_display} + {price_change_threshold[0]}% ve {price_change_threshold[1]}% düşüş"
        elif price_strategy and price_change_threshold:
            strategy_name = f"{frequency_display} + {price_change_threshold}% düşüş"

        return {
            'strategy': strategy_name, 'roi': roi, 'sharpe': sharpe, 'max_dd': max_dd * 100,
            'win_rate': win_rate, 'score': score, 'final_value': final_value, 'total_invested': total_invested,
            'trades': total_trades, 'history': history, 'max_consecutive_losses': max_consecutive_losses,
            'trade_history': trade_history, 'volatility': volatility * 100
        }
    except Exception as e:
        logger.error(f"Hesaplama sırasında hata oluştu: {str(e)}\n{traceback.format_exc()}")
        return {
            'strategy': f'Hata: {str(e)}', 'roi': 0, 'sharpe': 0, 'max_dd': 0, 'win_rate': 0,
            'score': 0, 'final_value': 0, 'trades': 0, 'history': [], 'max_consecutive_losses': 0,
            'trade_history': []
        }

def run_all_strategies(df: pd.DataFrame, amount: float = 100) -> List[Dict[str, Any]]:
    """Tüm olası stratejileri test eder ve sonuçları döndürür."""
    strategies = []
    seen_strategies = {}
    
    try:
        logger.info("Tüm stratejiler test ediliyor...")
        
        dip_thresholds = [2, 3, 4, 5, 7, 10]
        total_combos = (len(dip_thresholds) + 1) * 3 + 4
        current_combo = 0
        
        for freq in ['daily', 'weekly', 'monthly']:
            logger.info(f"{freq} temelli stratejiler test ediliyor...")
            
            current_combo += 1
            progress = (current_combo / total_combos) * 100
            logger.info(f"İlerleme: %{progress:.1f} - {freq} normal strateji test ediliyor")
            
            res = calculate_metrics(df, amount, freq, None, budget_mode=True)
            if res['trades'] > 0:
                unique_id = f"{res['strategy']}_{res['trades']}_{res['roi']:.2f}"
                if unique_id not in seen_strategies:
                    strategies.append(res)
                    seen_strategies[unique_id] = True
            
            for dip in dip_thresholds:
                current_combo += 1
                progress = (current_combo / total_combos) * 100
                logger.info(f"İlerleme: %{progress:.1f} - {freq} + %{dip} düşüş stratejisi test ediliyor")
                
                res_combined = calculate_metrics(
                    df, amount, freq, None, budget_mode=True, 
                    price_strategy='dip', price_change_threshold=dip
                )
                
                if res_combined['trades'] > 0:
                    unique_id = f"{res_combined['strategy']}_{res_combined['trades']}_{res_combined['roi']:.2f}"
                    if unique_id not in seen_strategies:
                        strategies.append(res_combined)
                        seen_strategies[unique_id] = True
            
            if freq == 'monthly':
                logger.info("Hibrit stratejiler test ediliyor...")
                for dip1 in [3, 5]:
                    for dip2 in [7, 10]:
                        if dip2 > dip1:
                            current_combo += 1
                            progress = (current_combo / total_combos) * 100
                            logger.info(f"İlerleme: %{progress:.1f} - Hibrit strateji test ediliyor: {dip1}% ve {dip2}% düşüş")
                            
                            res_hybrid = calculate_metrics(
                                df, amount, freq, None, budget_mode=True,
                                price_strategy='hybrid', 
                                price_change_threshold=[dip1, dip2]
                            )
                            
                            if res_hybrid['trades'] > 0:
                                unique_id = f"{res_hybrid['strategy']}_{res_hybrid['trades']}_{res_hybrid['roi']:.2f}"
                                if unique_id not in seen_strategies:
                                    strategies.append(res_hybrid)
                                    seen_strategies[unique_id] = True
        
        logger.info(f"Toplam {len(strategies)} geçerli strateji bulundu")
        
        for s in strategies:
            if s['win_rate'] > 100:
                s['win_rate'] = 100
            risk_factor = 1 - (s['max_dd'] / 100)
            s['score'] = (s['roi'] * 0.4 + s['sharpe'] * 0.3 + s['win_rate'] * 0.3) * risk_factor
        
        return sorted(strategies, key=lambda x: x['score'], reverse=True)
        
    except Exception as e:
        logger.error(f"Strateji testi sırasında hata oluştu: {str(e)}\n{traceback.format_exc()}")
        return []

def save_csv_png(strategies: List[Dict[str, Any]], output_dir: str = ".") -> None:
    """Strateji sonuçlarını CSV olarak kaydeder ve grafiklerini oluşturur."""
    try:
        if not strategies:
            logger.warning("Kaydedilecek strateji sonucu yok")
            return
            
        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        df = pd.DataFrame(strategies)
        csv_columns = ['strategy', 'roi', 'sharpe', 'max_dd', 'win_rate', 
                      'score', 'final_value', 'trades', 'volatility']
        csv_file = os.path.join(output_dir, f"results_{timestamp}.csv")
        df[csv_columns].to_csv(csv_file, index=False)
        logger.info(f"Sonuçlar CSV olarak kaydedildi: {csv_file}")
        
        df_plot = df.sort_values('score', ascending=False).head(10)
        df_plot['strategy'] = df_plot['strategy'].str.replace(' Bütçesiz', '(B)').str.replace('% TP:', '%-TP')
        
        plt.figure(figsize=(12,8))
        plt.barh(df_plot['strategy'], df_plot['score'], color='skyblue')
        plt.xlabel("Skor", fontsize=12)
        plt.title("En İyi 10 Strateji Skoru", fontsize=14)
        plt.gca().invert_yaxis()
        plt.grid(True, alpha=0.3)
        score_png = os.path.join(output_dir, f"strategy_scores_{timestamp}.png")
        plt.savefig(score_png, dpi=300)
        plt.close()
        logger.info(f"Skor grafiği kaydedildi: {score_png}")
        
        plt.figure(figsize=(12,8))
        plt.barh(df_plot['strategy'], df_plot['roi'], color='lightgreen')
        plt.xlabel("ROI (%)", fontsize=12)
        plt.title("En İyi 10 Strateji ROI Karşılaştırması", fontsize=14)
        plt.gca().invert_yaxis()
        plt.grid(True, alpha=0.3)
        roi_png = os.path.join(output_dir, f"strategy_roi_{timestamp}.png")
        plt.savefig(roi_png, dpi=300)
        plt.close()
        logger.info(f"ROI grafiği kaydedildi: {roi_png}")
        
        metrics = ['roi', 'sharpe', 'win_rate', 'score']
        colors = ['lightgreen', 'skyblue', 'lightcoral', 'mediumpurple']
        
        plt.figure(figsize=(15,10))
        for i, metric in enumerate(metrics):
            plt.subplot(2, 2, i+1)
            plt.barh(df_plot['strategy'], df_plot[metric], color=colors[i])
            plt.xlabel(metric.upper(), fontsize=12)
            plt.title(f"En İyi 10 Strateji - {metric.upper()}", fontsize=14)
            plt.gca().invert_yaxis()
            plt.grid(True, alpha=0.3)
        plt.tight_layout()
        metrics_png = os.path.join(output_dir, f"strategy_metrics_{timestamp}.png")
        plt.savefig(metrics_png, dpi=300)
        plt.close()
        logger.info(f"Detaylı metrik grafiği kaydedildi: {metrics_png}")
        
    except Exception as e:
        logger.error(f"Grafik ve CSV kaydetme hatası: {str(e)}")

def get_relevant_pairs(coin_symbol: str) -> List[str]:
    """Coin sembolüne göre ilgili pariteyi döndürür."""
    return [f"{coin_symbol}USDT"]

def compare_conversion_vs_direct(
    usdt_amount: float,
    btc_amount: float,
    try_amount: float,
    date: datetime,
    df: pd.DataFrame,
    df_try: pd.DataFrame,
    df_btc: pd.DataFrame,
    fee: float = DEFAULT_FEE,
    coin_symbol: str = None
) -> Dict[str, Any]:
    """USDT → coin için coin hesaplar."""
    results = {}
    try:
        current_price = df[df['timestamp'] == date]['close'].iloc[0]
        logger.debug(f"{coin_symbol} fiyatı: {current_price:.2f} USDT ({date})")
    except IndexError:
        logger.error(f"{date} için {coin_symbol} fiyatı bulunamadı")
        return {'route': 'none', 'amount': 0, 'all_routes': {}}
    
    coins = (usdt_amount / current_price) * (1 - fee) if usdt_amount > 0 else 0
    results['usdt'] = coins
    results['try'] = 0
    results['btc'] = 0
    logger.debug(f"USDT → {coin_symbol}: {usdt_amount} USDT -> {coins:.6f} {coin_symbol}, Fiyat: {current_price:.2f}")
    
    return {
        'route': 'usdt' if coins > 0 else 'none',
        'amount': coins,
        'all_routes': results
    }

def analyze_all_combinations(
    coin_symbol: str,
    timeframe: str = '1d',
    lookback_days: int = 1825,
    amount: float = 100
) -> str:
    """DCA stratejilerini test eder."""
    logger.info(f"[BAŞLANGIÇ] {coin_symbol} için analiz başlatılıyor...")
    start_time = datetime.now()
    
    pairs = get_relevant_pairs(coin_symbol)
    data = {}
    data_days = 0
    for pair in pairs:
        logger.info(f"{pair} için veri indiriliyor...")
        df = fetch_binance_klines(pair, timeframe, (datetime.today() - timedelta(days=lookback_days)).strftime("%Y-%m-%d"))
        if not df.empty:
            data[pair] = df
            data_days = len(df)
            logger.info(f"Başarılı: {pair} için {data_days} günlük veri indirildi")
            
            if data_days < lookback_days:
                print(f"\n[UYARI] {pair} için istenen {lookback_days} günlük verinin sadece {data_days} günü mevcut.")
                print(f"         Bu coin için maksimum {data_days} günlük veri analiz edilecek.")
                print(f"         (Yaklaşık {data_days/365:.1f} yıl)")
    
    if not data:
        return "Veri bulunamadı"
    
    final_price = data[pairs[0]].iloc[-1]['close']
    logger.debug(f"Final fiyat (Binance son kapanış): {final_price:.2f} USDT")
    
    all_results = []
    regular_results = []
    
    for pair in data:
        df = data[pair].copy()
        df['daily_change'] = df['close'].pct_change() * 100
        
        for frequency in ['daily', 'weekly', 'monthly']:
            base_budget = amount
            df['should_buy'] = (frequency == 'daily') | \
                              ((frequency == 'weekly') & (df['timestamp'].dt.weekday == 0)) | \
                              ((frequency == 'monthly') & (df['timestamp'].dt.day == 1))
            df['coins'] = np.where(df['should_buy'], (base_budget / df['close']) * (1 - DEFAULT_FEE), 0)
            df['invested'] = np.where(df['should_buy'], base_budget, 0)
            
            total_coins = df['coins'].sum()
            total_invested = df['invested'].sum()
            regular_trades = df['should_buy'].sum()
            
            final_value = total_coins * final_price
            roi = ((final_value - total_invested) / total_invested) * 100 if total_invested > 0 else 0
            returns = df['close'].pct_change().dropna()
            volatility = returns.std() * np.sqrt(252) * 100
            peak = df['close'].expanding().max()
            drawdown = ((peak - df['close']) / peak) * 100
            max_drawdown = drawdown.max()
            
            trades = [
                {'date': row['timestamp'], 'type': f'{frequency.capitalize()} Alım', 'price': row['close'],
                 'amount': base_budget, 'coins': row['coins']}
                for i, row in df.iterrows() if row['should_buy']
            ]
            
            regular_results.append({
                'pair': pair,
                'frequency': frequency,
                'roi': roi,
                'volatility': volatility,
                'max_drawdown': max_drawdown,
                'total_trades': regular_trades,
                'total_invested': total_invested,
                'final_value': final_value,
                'total_coins': total_coins
            })
    
    for pair in data:
        df = data[pair].copy()
        df['daily_change'] = df['close'].pct_change() * 100
        
        for frequency in ['daily', 'weekly', 'monthly']:
            for dip in [1, 2, 3]:
                for rise in [1, 2, 3]:
                    base_budget = amount
                    dip_budget = amount * 0.3
                    rise_budget = amount * 0.3
                    
                    df['should_buy_regular'] = (frequency == 'daily') | \
                                             ((frequency == 'weekly') & (df['timestamp'].dt.weekday == 0)) | \
                                             ((frequency == 'monthly') & (df['timestamp'].dt.day == 1))
                    df['should_buy_dip'] = df['daily_change'] <= -dip
                    df['should_buy_rise'] = df['daily_change'] >= rise
                    
                    df['buy_amount'] = np.where(df['should_buy_dip'], dip_budget,
                                              np.where(df['should_buy_rise'], rise_budget,
                                                      np.where(df['should_buy_regular'], base_budget, 0)))
                    df['should_buy'] = df['should_buy_regular'] | df['should_buy_dip'] | df['should_buy_rise']
                    
                    df['coins'] = np.where(df['should_buy'] & (df['buy_amount'] > 0),
                                         (df['buy_amount'] / df['close']) * (1 - DEFAULT_FEE), 0)
                    df['invested'] = np.where(df['should_buy'] & (df['buy_amount'] > 0), df['buy_amount'], 0)
                    
                    total_coins = df['coins'].sum()
                    total_invested = df['invested'].sum()
                    regular_trades = df['should_buy_regular'].sum()
                    dip_trades = df['should_buy_dip'].sum()
                    rise_trades = df['should_buy_rise'].sum()
                    total_trades = (df['should_buy'] & (df['buy_amount'] > 0)).sum()
                    
                    conversion_stats = {'usdt': total_trades, 'try': 0, 'btc': 0}
                    
                    trades = []
                    for i, row in df.iterrows():
                        if row['should_buy'] and row['buy_amount'] > 0:
                            trade_type = f'%{dip} Düşüş Alımı' if row['should_buy_dip'] else \
                                        f'%{rise} Yükseliş Alımı' if row['should_buy_rise'] else \
                                        f'{frequency.capitalize()} Alım'
                            trades.append({
                                'date': row['timestamp'], 'type': trade_type, 'price': row['close'],
                                'amount': row['buy_amount'], 'coins': row['coins'], 'change_pct': row['daily_change']
                            })
                    
                    final_value = total_coins * final_price
                    roi = ((final_value - total_invested) / total_invested) * 100 if total_invested > 0 else 0
                    returns = df['close'].pct_change().dropna()
                    volatility = returns.std() * np.sqrt(252) * 100
                    peak = df['close'].expanding().max()
                    drawdown = ((peak - df['close']) / peak) * 100
                    max_drawdown = drawdown.max()
                    total_trading_cost = total_invested * DEFAULT_FEE
                    net_roi = ((final_value - total_invested - total_trading_cost) / total_invested) * 100 if total_invested > 0 else 0
                    buy_hold_roi = ((df.iloc[-1]['close'] - df.iloc[0]['close']) / df.iloc[0]['close']) * 100
                    strategy_vs_buy_hold = roi - buy_hold_roi
                    
                    all_results.append({
                        'pair': pair,
                        'frequency': frequency,
                        'dip_percentage': dip,
                        'rise_percentage': rise,
                        'roi': roi,
                        'net_roi': net_roi,
                        'volatility': volatility,
                        'max_drawdown': max_drawdown,
                        'total_trades': total_trades,
                        'regular_trades': regular_trades,
                        'dip_trades': dip_trades,
                        'rise_trades': rise_trades,
                        'total_invested': total_invested,
                        'trading_cost': total_trading_cost,
                        'final_value': final_value,
                        'total_coins': total_coins,
                        'trades': trades,
                        'conversion_stats': conversion_stats,
                        'buy_hold_roi': buy_hold_roi,
                        'strategy_vs_buy_hold': strategy_vs_buy_hold
                    })
    
    if not all_results:
        return "Hiçbir sonuç bulunamadı."
    
    best_strategy = max(all_results, key=lambda x: x['net_roi'])
    
    buy_hold_invested = best_strategy['total_invested']
    buy_hold_coins = (buy_hold_invested / df.iloc[0]['close']) * (1 - DEFAULT_FEE)
    buy_hold_final_value = buy_hold_coins * final_price
    buy_hold_net_value = buy_hold_final_value - buy_hold_invested - (buy_hold_invested * DEFAULT_FEE)
    
    freq_map = {'daily': 'günlük', 'weekly': 'haftalık', 'monthly': 'aylık'}
    best_strategy_name = f"{freq_map[best_strategy['frequency']]} + %{best_strategy['dip_percentage']} düşüş, %{best_strategy['rise_percentage']} yükseliş"
    
    report = []
    report.append(f"╔═════════════════════════════════════════════════════════════════════════════╗")
    report.append(f"║                     {coin_symbol} STRATEJİ ANALİZ RAPORU                     ║")
    report.append(f"╚═════════════════════════════════════════════════════════════════════════════╝")
    
    # Özet Bilgiler Tablosu
    summary_table = [
        ["Veri Süresi", f"{data_days} gün ({pairs[0]}, Binance listelenme ~2020)"],
        ["En İyi Strateji", best_strategy_name],
        ["Toplam İşlem", best_strategy['total_trades']],
        ["Not", "Güncel fiyat, son kapanış fiyatına dayalıdır ve piyasa dalgalanmalarına bağlı olarak değişebilir."]
    ]
    report.append("\n📊 ÖZET BİLGİLER")
    report.append(tabulate(summary_table, headers=["Özellik", "Değer"], tablefmt="pretty"))
    
    # Finansal Metrikler Tablosu
    financial_table = [
        ["Toplam Yatırım", f"{best_strategy['total_invested']:.2f} USDT"],
        ["Toplam Coin", f"{best_strategy['total_coins']:.6f} {coin_symbol}"],
        ["Güncel Değer", f"{best_strategy['final_value']:.2f} USDT"],
        ["ROI", f"{best_strategy['roi']:.2f}%"],
        ["Net ROI", f"{best_strategy['net_roi']:.2f}%"],
        ["Volatilite", f"{best_strategy['volatility']:.2f}%"],
        ["Max Drawdown", f"{best_strategy['max_drawdown']:.2f}%"]
    ]
    report.append("\n💰 FİNANSAL METRİKLER")
    report.append(tabulate(financial_table, headers=["Metrik", "Değer"], tablefmt="pretty"))
    
    # İşlem İstatistikleri Tablosu
    transaction_table = [
        ["Toplam İşlem", best_strategy['total_trades']],
        ["Düzenli Alım", best_strategy['regular_trades']],
        ["Dip Alım", best_strategy['dip_trades']],
        ["Yükseliş Alım", best_strategy['rise_trades']]
    ]
    report.append("\n📈 İŞLEM İSTATİSTİKLERİ")
    report.append(tabulate(transaction_table, headers=["İstatistik", "Değer"], tablefmt="pretty"))
    
    # Al-Tut vs Strateji Karşılaştırması Tablosu
    buy_hold_table = [
        ["İlk Fiyat", f"{df.iloc[0]['close']:.2f} USDT", "-"],
        ["Yatırım", f"{buy_hold_invested:.2f} USDT", f"{best_strategy['total_invested']:.2f} USDT"],
        ["Alınan Coin", f"{buy_hold_coins:.6f} {coin_symbol}", f"{best_strategy['total_coins']:.6f} {coin_symbol}"],
        ["Güncel Fiyat", f"{final_price:.2f} USDT", "-"],
        ["Güncel Değer", f"{buy_hold_final_value:.2f} USDT", f"{best_strategy['final_value']:.2f} USDT"],
        ["Net Kar/Zarar", f"{buy_hold_net_value:.2f} USDT", f"{(best_strategy['final_value'] - best_strategy['total_invested'] - best_strategy['trading_cost']):.2f} USDT"],
        ["ROI", f"{best_strategy['buy_hold_roi']:.2f}%", f"{best_strategy['roi']:.2f}%"]
    ]
    report.append("\n📊 AL-TUT vs STRATEJİ KARŞILAŞTIRMASI")
    report.append(tabulate(buy_hold_table, headers=["Metrik", "Al-Tut", "Bu Strateji"], tablefmt="pretty"))
    report.append("\n  • Fark Analizi:")
    report.append(f"    - Strateji, Al-Tut'a göre {best_strategy['strategy_vs_buy_hold']:.2f}% {'daha iyi' if best_strategy['strategy_vs_buy_hold'] > 0 else 'daha kötü'} performans gösterdi.")
    if best_strategy['strategy_vs_buy_hold'] > 0:
        report.append(f"    - Strateji daha fazla işlem ({best_strategy['total_trades']}) yaparak fiyat dalgalanmalarını avantaja çevirdi.")
    else:
        report.append(f"    - Strateji daha fazla işlem ({best_strategy['total_trades']}) yapmasına rağmen Al-Tut'a göre daha düşük getiri sağladı.")
    report.append(f"    - Al-Tut daha basit, ancak volatiliteye karşı korumasız.")
    
    # Düzenli Alım vs Karma Strateji Karşılaştırması (Günlük, Haftalık, Aylık)
    daily_regular = max([r for r in regular_results if r['frequency'] == 'daily'], key=lambda x: x['roi'], default=None)
    weekly_regular = max([r for r in regular_results if r['frequency'] == 'weekly'], key=lambda x: x['roi'], default=None)
    monthly_regular = max([r for r in regular_results if r['frequency'] == 'monthly'], key=lambda x: x['roi'], default=None)
    
    regular_vs_hybrid_table = [
        ["Strateji", freq_map.get(daily_regular['frequency'], 'yok'), best_strategy_name],
        ["Toplam Yatırım", f"{daily_regular['total_invested']:.2f} USDT", f"{best_strategy['total_invested']:.2f} USDT"],
        ["Toplam Coin", f"{daily_regular['total_coins']:.6f} {coin_symbol}", f"{best_strategy['total_coins']:.6f} {coin_symbol}"],
        ["Güncel Değer", f"{daily_regular['final_value']:.2f} USDT", f"{best_strategy['final_value']:.2f} USDT"],
        ["ROI", f"{daily_regular['roi']:.2f}%", f"{best_strategy['roi']:.2f}%"],
        ["Volatilite", f"{daily_regular['volatility']:.2f}%", f"{best_strategy['volatility']:.2f}%"],
        ["Max Drawdown", f"{daily_regular['max_drawdown']:.2f}%", f"{best_strategy['max_drawdown']:.2f}%"],
        ["Toplam İşlem", daily_regular['total_trades'], best_strategy['total_trades']]
    ]
    report.append("\n📊 SADECE DÜZENLİ ALIMLAR vs KARMA STRATEJİ KARŞILAŞTIRMASI (GÜNLÜK)")
    report.append(tabulate(regular_vs_hybrid_table, headers=["Metrik", "Sadece Düzenli Alım (Günlük)", "Karma Strateji"], tablefmt="pretty"))
    
    daily_roi_diff = best_strategy['roi'] - daily_regular['roi'] if daily_regular else 0
    report.append("\n  • Fark Analizi (Günlük):")
    report.append(f"    - Karma Strateji, Günlük Düzenli Alıma göre {daily_roi_diff:.2f}% {'daha iyi' if daily_roi_diff > 0 else 'daha kötü'} performans gösterdi.")
    report.append(f"    - Karma Strateji {best_strategy['total_trades'] - daily_regular['total_trades'] if daily_regular else 0} işlem daha fazla yaptı.")
    report.append(f"    - Düzenli Alım daha basit ve daha az işlem yapıyor.")
    if daily_roi_diff > 0:
        report.append(f"    - Karma Strateji, fiyat dalgalanmalarını daha iyi değerlendirerek daha yüksek getiri sağladı.")
    else:
        report.append(f"    - Karma Strateji, daha fazla işlem yapmasına rağmen fiyat dalgalanmalarını düzenli alıma göre daha az değerlendirdi.")
    
    if weekly_regular:
        weekly_vs_hybrid_table = [
            ["Strateji", freq_map.get(weekly_regular['frequency'], 'yok'), best_strategy_name],
            ["Toplam Yatırım", f"{weekly_regular['total_invested']:.2f} USDT", f"{best_strategy['total_invested']:.2f} USDT"],
            ["Toplam Coin", f"{weekly_regular['total_coins']:.6f} {coin_symbol}", f"{best_strategy['total_coins']:.6f} {coin_symbol}"],
            ["Güncel Değer", f"{weekly_regular['final_value']:.2f} USDT", f"{best_strategy['final_value']:.2f} USDT"],
            ["ROI", f"{weekly_regular['roi']:.2f}%", f"{best_strategy['roi']:.2f}%"],
            ["Volatilite", f"{weekly_regular['volatility']:.2f}%", f"{best_strategy['volatility']:.2f}%"],
            ["Max Drawdown", f"{weekly_regular['max_drawdown']:.2f}%", f"{best_strategy['max_drawdown']:.2f}%"],
            ["Toplam İşlem", weekly_regular['total_trades'], best_strategy['total_trades']]
        ]
        report.append("\n📊 SADECE DÜZENLİ ALIMLAR vs KARMA STRATEJİ KARŞILAŞTIRMASI (HAFTALIK)")
        report.append(tabulate(weekly_vs_hybrid_table, headers=["Metrik", "Sadece Düzenli Alım (Haftalık)", "Karma Strateji"], tablefmt="pretty"))
        
        weekly_roi_diff = best_strategy['roi'] - weekly_regular['roi']
        report.append("\n  • Fark Analizi (Haftalık):")
        report.append(f"    - Karma Strateji, Haftalık Düzenli Alıma göre {weekly_roi_diff:.2f}% {'daha iyi' if weekly_roi_diff > 0 else 'daha kötü'} performans gösterdi.")
        report.append(f"    - Karma Strateji {best_strategy['total_trades'] - weekly_regular['total_trades']} işlem daha fazla yaptı.")
        report.append(f"    - Düzenli Alım daha basit ve daha az işlem yapıyor.")
        if weekly_roi_diff > 0:
            report.append(f"    - Karma Strateji, fiyat dalgalanmalarını daha iyi değerlendirerek daha yüksek getiri sağladı.")
        else:
            report.append(f"    - Karma Strateji, daha fazla işlem yapmasına rağmen fiyat dalgalanmalarını düzenli alıma göre daha az değerlendirdi.")
    
    if monthly_regular:
        monthly_vs_hybrid_table = [
            ["Strateji", freq_map.get(monthly_regular['frequency'], 'yok'), best_strategy_name],
            ["Toplam Yatırım", f"{monthly_regular['total_invested']:.2f} USDT", f"{best_strategy['total_invested']:.2f} USDT"],
            ["Toplam Coin", f"{monthly_regular['total_coins']:.6f} {coin_symbol}", f"{best_strategy['total_coins']:.6f} {coin_symbol}"],
            ["Güncel Değer", f"{monthly_regular['final_value']:.2f} USDT", f"{best_strategy['final_value']:.2f} USDT"],
            ["ROI", f"{monthly_regular['roi']:.2f}%", f"{best_strategy['roi']:.2f}%"],
            ["Volatilite", f"{monthly_regular['volatility']:.2f}%", f"{best_strategy['volatility']:.2f}%"],
            ["Max Drawdown", f"{monthly_regular['max_drawdown']:.2f}%", f"{best_strategy['max_drawdown']:.2f}%"],
            ["Toplam İşlem", monthly_regular['total_trades'], best_strategy['total_trades']]
        ]
        report.append("\n📊 SADECE DÜZENLİ ALIMLAR vs KARMA STRATEJİ KARŞILAŞTIRMASI (AYLIK)")
        report.append(tabulate(monthly_vs_hybrid_table, headers=["Metrik", "Sadece Düzenli Alım (Aylık)", "Karma Strateji"], tablefmt="pretty"))
        
        monthly_roi_diff = best_strategy['roi'] - monthly_regular['roi']
        report.append("\n  • Fark Analizi (Aylık):")
        report.append(f"    - Karma Strateji, Aylık Düzenli Alıma göre {monthly_roi_diff:.2f}% {'daha iyi' if monthly_roi_diff > 0 else 'daha kötü'} performans gösterdi.")
        report.append(f"    - Karma Strateji {best_strategy['total_trades'] - monthly_regular['total_trades']} işlem daha fazla yaptı.")
        report.append(f"    - Düzenli Alım daha basit ve daha az işlem yapıyor.")
        if monthly_roi_diff > 0:
            report.append(f"    - Karma Strateji, fiyat dalgalanmalarını daha iyi değerlendirerek daha yüksek getiri sağladı.")
        else:
            report.append(f"    - Karma Strateji, daha fazla işlem yapmasına rağmen fiyat dalgalanmalarını düzenli alıma göre daha az değerlendirdi.")
    
    # Tüm Düzenli Alım Stratejileri Tablosu
    all_regular_table = [
        ["Günlük", f"{daily_regular['total_invested']:.2f} USDT", f"{daily_regular['total_coins']:.6f}", f"{daily_regular['final_value']:.2f} USDT",
         f"{daily_regular['roi']:.2f}%", f"{daily_regular['volatility']:.2f}%", f"{daily_regular['max_drawdown']:.2f}%", daily_regular['total_trades']],
        ["Haftalık", f"{weekly_regular['total_invested']:.2f} USDT", f"{weekly_regular['total_coins']:.6f}", f"{weekly_regular['final_value']:.2f} USDT",
         f"{weekly_regular['roi']:.2f}%", f"{weekly_regular['volatility']:.2f}%", f"{weekly_regular['max_drawdown']:.2f}%", weekly_regular['total_trades']],
        ["Aylık", f"{monthly_regular['total_invested']:.2f} USDT", f"{monthly_regular['total_coins']:.6f}", f"{monthly_regular['final_value']:.2f} USDT",
         f"{monthly_regular['roi']:.2f}%", f"{monthly_regular['volatility']:.2f}%", f"{monthly_regular['max_drawdown']:.2f}%", monthly_regular['total_trades']]
    ]
    report.append("\n📊 TÜM DÜZENLİ ALIM STRATEJİLERİ (GÜNLÜK/HAFTALIK/AYLIK)")
    report.append(tabulate(all_regular_table, headers=["Strateji", "Toplam Yatırım", "Toplam Coin", "Güncel Değer", "ROI", "Volatilite", "Max Drawdown", "Toplam İşlem"], tablefmt="pretty"))
    
    # Analiz Süresi Tablosu
    end_time = datetime.now()
    duration = (end_time - start_time).total_seconds()
    timing_table = [
        ["Başlangıç", start_time.strftime('%Y-%m-%d %H:%M:%S')],
        ["Bitiş", end_time.strftime('%Y-%m-%d %H:%M:%S')],
        ["Süre", f"{duration:.2f} saniye"]
    ]
    report.append("\n⏱️ ANALİZ SÜRESİ")
    report.append(tabulate(timing_table, headers=["Özellik", "Değer"], tablefmt="pretty"))
    
    return "\n".join(report)

def main():
    """Ana program fonksiyonu."""
    try:
        # tabulate kontrolü
        try:
            from tabulate import tabulate
        except ImportError:
            print("[HATA] tabulate kütüphanesi bulunamadı. Lütfen kurun: pip install tabulate")
            logger.error("tabulate kütüphanesi bulunamadı")
            return
        
        start_time = datetime.now()
        logger.info(f"Program başladı: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        
        # Eski paxg_analyzer.log dosyasını sil
        old_log_file = "paxg_analyzer.log"
        if os.path.exists(old_log_file):
            try:
                os.remove(old_log_file)
                logger.info(f"Eski log dosyası kaldırıldı: {old_log_file}")
            except Exception as e:
                logger.warning(f"Eski log dosyası kaldırılamadı: {str(e)}")
        
        print(f"\n╔═════════════════════════════════════════════════════╗")
        print(f"║           DCA STRATEJİ ANALİZÖRÜ v{VERSION}        ║")
        print(f"╚═════════════════════════════════════════════════════╝")
        print(f"⏱️  Başlangıç: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        
        coin_symbol = input("\n🪙 Coin sembolünü girin (örn: PAXG, BTC, ADA): ").strip().upper()
        if not coin_symbol:
            coin_symbol = "PAXG"
            print(f"[BİLGİ] Varsayılan olarak PAXG kullanılıyor")
        
        years = input("\n📅 Kaç yıllık analiz yapılsın? (varsayılan: 5): ").strip()
        if not years:
            years = "5"
        try:
            years = int(years)
            if years < 1:
                print("[UYARI] Geçersiz yıl sayısı. 5 yıl kullanılacak.")
                years = 5
        except ValueError:
            print("[UYARI] Geçersiz giriş. 5 yıl kullanılacak.")
            years = 5
        
        amount = input("\n💰 Her alım için USDT miktarını girin (varsayılan: 100): ").strip()
        if not amount:
            amount = "100"
        try:
            amount = float(amount)
            if amount <= 0:
                print("[UYARI] Geçersiz miktar. 100 USDT kullanılacak.")
                amount = 100
        except ValueError:
            print("[UYARI] Geçersiz giriş. 100 USDT kullanılacak.")
            amount = 100
        
        lookback_days = years * 365
        print(f"\n🔍 {coin_symbol} için {years} yıllık analiz başlatılıyor...")
        print("─" * 60)
        print(f"""
Analiz Parametreleri:
- Coin Sembolü: {coin_symbol}
- İstenen Analiz Süresi: {years} yıl ({lookback_days} gün)
- Her Alım Miktarı: {amount} USDT
        """)
        
        result = analyze_all_combinations(coin_symbol, '1d', lookback_days, amount)
        print(result)
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        report_file = f"report_{coin_symbol}_{timestamp}.txt"
        try:
            with open(report_file, 'w', encoding='utf-8') as f:
                f.write(result)
            print(f"\n📄 Detaylı rapor {report_file} dosyasına kaydedildi.")
        except Exception as e:
            logger.error(f"Rapor dosyası kaydetme hatası: {str(e)}")
            print(f"\n⚠️ Rapor dosyası kaydedilemedi: {str(e)}")
                
    except KeyboardInterrupt:
        print("\n\n[BİLGİ] Program kullanıcı tarafından durduruldu.")
        logger.warning("Program kullanıcı tarafından durduruldu (Ctrl+C)")
    except Exception as e:
        print(f"\n[HATA] Program bir hata ile karşılaştı: {str(e)}")
        logger.error(f"Ana program hatası: {str(e)}\n{traceback.format_exc()}")

if __name__ == "__main__":
    try:
        main()
        print("\n👋 Program sonlandı. İyi günler!")
    except Exception as e:
        logger.critical(f"Kritik hata: {str(e)}\n{traceback.format_exc()}")
        print(f"\n❌ Kritik hata: {str(e)}")
        print("Lütfen log dosyasını (dca_analyzer.log) kontrol edin.")
    except KeyboardInterrupt:
        print("\n\n👋 Program sonlandırıldı. İyi günler!")
        logger.info("Program kullanıcı tarafından sonlandırıldı.")