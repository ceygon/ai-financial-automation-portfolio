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

# config dosyasından gerekli sabitleri import et
try:
    from .config import MIN_VOLUME_USDT, MIN_PRICE_USDT, MAX_PRICE_USDT, MIN_DATA_POINTS, TIMEFRAME
except ImportError:
    from config import MIN_VOLUME_USDT, MIN_PRICE_USDT, MAX_PRICE_USDT, MIN_DATA_POINTS, TIMEFRAME

# "Lookahead bias" riskini yönetmek için sabit sembol listesi (ADIM 2)
fallback_symbols = ['BTC', 'ETH', 'BNB', 'SOL', 'XRP', 'ADA', 'DOGE', 'AVAX', 'DOT', 'MATIC']

def get_futures_exchange():
    """Futures exchange bağlantısı"""
    return ccxt.binance({
        'enableRateLimit': True,
        'options': {'defaultType': 'future'}
    })

def get_top_futures_symbols(exchange, limit=30):
    """En yüksek hacimli futures sembollerini al"""
    try:
        print(f"{Fore.CYAN}🔍 Futures marketleri analiz ediliyor...")
        markets = exchange.load_markets()
        tickers = exchange.fetch_tickers()
        
        candidates = []
        for symbol, ticker in tickers.items():
            if not symbol.endswith('/USDT:USDT'):
                continue
                
            base_currency = symbol.split('/')[0]
            volume_24h = ticker.get('quoteVolume', 0)
            price = ticker.get('last', 0)
            
            if (volume_24h >= MIN_VOLUME_USDT and
                MIN_PRICE_USDT <= price <= MAX_PRICE_USDT):
                
                candidates.append({
                    'symbol': base_currency,
                    'volume_24h': volume_24h,
                    'price': price
                })
        
        candidates.sort(key=lambda x: x['volume_24h'], reverse=True)
        selected = candidates[:limit]
        
        print(f"{Fore.GREEN}✅ {len(candidates)} uygun sembol bulundu, en iyi {len(selected)} seçildi")
        if selected:
            print(f"{Fore.CYAN}💹 En yüksek hacim: {selected[0]['symbol']} ({selected[0]['volume_24h']:,.0f} USDT)")
            print(f"{Fore.CYAN}💹 En düşük hacim: {selected[-1]['symbol']} ({selected[-1]['volume_24h']:,.0f} USDT)")
        
        return [s['symbol'] for s in selected]
    
    except Exception as e:
        print(f"{Fore.YELLOW}⚠️  Dinamik sembol seçimi başarısız: {e}")
        print(f"{Fore.YELLOW}ℹ️  Güvenli moda geçiliyor: {len(fallback_symbols)} sabit sembol kullanılacak.")
        return fallback_symbols

def fetch_price_data(exchange, symbols, days=120):
    """Fiyat verilerini paralel çek"""
    print(f"{Fore.CYAN}📊 {len(symbols)} sembol için {days} günlük veri çekiliyor...")
    
    def fetch_symbol_data(symbol):
        try:
            since = int((datetime.now() - timedelta(days=days)).timestamp() * 1000)
            ohlcv = exchange.fetch_ohlcv(f'{symbol}/USDT:USDT', TIMEFRAME, since=since, limit=1000)
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('timestamp', inplace=True)
            return symbol, df['close']
        except Exception:
            return symbol, None
    
    price_data = {}
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {symbol: executor.submit(fetch_symbol_data, symbol) for symbol in symbols}
        
        successful_fetches = 0
        for symbol, future in futures.items():
            symbol_name, data = future.result()
            if data is not None and len(data) >= MIN_DATA_POINTS:
                price_data[symbol_name] = data
                successful_fetches += 1
    
    print(f"{Fore.GREEN}✅ {successful_fetches}/{len(symbols)} sembol verisi başarıyla çekildi.")

    if not price_data:
        raise Exception("Hiçbir sembol için yeterli veri çekilemedi!")
    
    df = pd.DataFrame(price_data)
    df = df.fillna(method='ffill').fillna(method='bfill')
    df = df.replace([np.inf, -np.inf], np.nan).fillna(method='ffill')

    print(f"{Fore.GREEN}✅ Toplam {len(df.columns)} sembol ve {len(df)} veri noktası ile analiz tablosu hazır.")
    return df
