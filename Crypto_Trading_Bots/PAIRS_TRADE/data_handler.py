# -*- coding: utf-8 -*-
"""
Veri çekme, işleme ve sembol seçimi ile ilgili fonksiyonlar.
"""
import ccxt
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from colorama import Fore
from tqdm import tqdm

# config dosyasından gerekli sabitleri import et
try:
    from .config import MIN_VOLUME_USDT, MIN_PRICE_USDT, MAX_PRICE_USDT, MIN_DATA_POINTS, TIMEFRAME
except ImportError:
    from config import MIN_VOLUME_USDT, MIN_PRICE_USDT, MAX_PRICE_USDT, MIN_DATA_POINTS, TIMEFRAME

# Güvenli mod için, dinamik sembol seçimi başarısız olursa kullanılacak sabit liste
fallback_symbols = ['BTC/USDT', 'ETH/USDT', 'BNB/USDT', 'SOL/USDT', 'XRP/USDT', 'ADA/USDT', 'DOGE/USDT', 'AVAX/USDT', 'DOT/USDT', 'MATIC/USDT']

def get_futures_exchange():
    """Binance Futures exchange nesnesini oluşturur ve döndürür."""
    try:
        # Rate limit, API'den aşırı veri çekmeyi önleyen bir güvenlik mekanizmasıdır.
        # enableRateLimit = True, ccxt kütüphanesinin bu limitlere uymasını sağlar.
        exchange = ccxt.binanceusdm({'options': {'defaultType': 'future'}, 'enableRateLimit': True})
        return exchange
    except Exception as e:
        print(f"{Fore.RED}[HATA] Binance Futures exchange nesnesi oluşturulamadı: {e}")
        return None

def get_top_futures_symbols(exchange, limit=60):
    """
    Binance Futures'daki en yüksek 24 saatlik hacme sahip USDT paritelerini alır.
    Hata durumunda veya yeterli sembol bulunamazsa fallback listesini döndürür.
    """
    print(f"{Fore.CYAN}[INFO] Futures marketleri analiz ediliyor...")
    try:
        if not exchange:
            raise ValueError("Exchange nesnesi geçerli değil.")
            
        markets = exchange.load_markets()
        
        # Sadece USDT marjlı ve aktif olanları filtrele
        usdt_futures = [
            m for m in markets.values() 
            if m.get('quote', '').upper() == 'USDT' 
            and m.get('active')
            and m.get('type') == 'future'
            and not m.get('inverse', False)
        ]

        # 24 saatlik hacme göre sırala (yüksekten düşüğe)
        # 'quoteVolume' genellikle daha güvenilir bir hacim göstergesidir.
        sorted_symbols = sorted(
            usdt_futures, 
            key=lambda m: m.get('info', {}).get('quoteVolume', 0), 
            reverse=True
        )

        top_symbols = [m['symbol'] for m in sorted_symbols[:limit]]

        if len(top_symbols) < 10: # Eğer beklenenden çok az sembol bulunursa
            print(f"{Fore.YELLOW}[UYARI] Yeterli sayıda yüksek hacimli sembol bulunamadı ({len(top_symbols)} adet). Güvenli mod sembolleri kullanılıyor.")
            return fallback_symbols
        
        print(f"{Fore.GREEN}[BAŞARILI] En yüksek hacimli {len(top_symbols)} sembol bulundu.")
        return top_symbols

    except Exception as e:
        print(f"{Fore.YELLOW}[UYARI] Dinamik sembol seçimi başarısız: {e}. Güvenli mod sembolleri kullanılıyor.")
        return fallback_symbols

def fetch_price_data(exchange, symbols, days=250):
    """Verilen semboller için geçmiş fiyat verilerini çeker."""
    print(f"{Fore.CYAN}[DATA] {len(symbols)} sembol için {days} günlük veri çekiliyor...")
    
    all_data = {}
    limit = 1000 # Binance'in tek seferde verdiği maksimum mum sayısı
    
    def fetch_symbol_data(symbol):
        try:
            since = int((datetime.now() - timedelta(days=days)).timestamp() * 1000)
            # Doğru sembol formatını doğrudan kullan
            ohlcv = exchange.fetch_ohlcv(symbol, TIMEFRAME, since=since, limit=limit)
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            # Sadece kapanış fiyatını ve sembol adıyla al
            return df[['close']].rename(columns={'close': symbol})
        except Exception as e:
            # print(f"{Fore.YELLOW}[UYARI] {symbol} için veri çekilemedi: {e}")
            return None

    # ThreadPoolExecutor kullanarak verileri paralel çek
    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(executor.map(fetch_symbol_data, symbols))

    # Başarılı olanları (None olmayanları) birleştir
    all_data = [df for df in results if df is not None]

    if not all_data:
        print(f"{Fore.RED}[HATA] Hiçbir sembol için veri çekilemedi. Lütfen bağlantınızı veya sembol listesini kontrol edin.")
        return pd.DataFrame() # Boş DataFrame döndür

    # Tüm başarılı DataFrame'leri birleştir
    all_data_df = pd.concat(all_data, axis=1)
    
    # Eksik verileri doldur
    all_data_df.ffill(inplace=True)
    all_data_df.bfill(inplace=True)

    successful_fetches = len(all_data_df.columns)
    if successful_fetches < len(symbols):
        print(f"{Fore.YELLOW}[UYARI] {len(symbols) - successful_fetches} sembol için veri çekilemedi.")
    
    print(f"{Fore.GREEN}[OK] {successful_fetches}/{len(symbols)} sembol verisi başarıyla çekildi.")
    return all_data_df
