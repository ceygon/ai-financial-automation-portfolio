"""
Versiyon 2 - Hesap Bakiyesine Gore En Karlı Parite Tavsiyesi
============================================================

Bu script, Binance API anahtarlari ile hesabiniza baglanir (sadece okuma yetkisi gerekir),
bakiyelerinizi ceker ve her varlik icin (USDT, USDC gibi stabil varliklar haric) mevcut tum
spot pariteleri analiz ederek en karlı donusum paritesini bulur. Sonucu su sekilde raporlar:

  - ADA: en karlı -> ADABTC (1 ADA ~= X.XXXX USDT), miktarınız icin ~YYYY USDT
  - TRX: en karlı -> TRXUSDC (1 TRX ~= X.XXXX USDT), miktarınız icin ~YYYY USDT

Gereksinimler:
- Ortam degiskenleri:
  - BINANCE_API_KEY
  - BINANCE_API_SECRET
- pip install requests

Not: Bu script satis/alis emri gondermez, sadece tavsiye/analiz uretir.
"""

import argparse
import os
import time
import hmac
import hashlib
from typing import Dict, List, Tuple, Optional
from urllib.parse import urlencode

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from colorama import init, Fore, Back, Style


BINANCE_API = "https://api.binance.com"
BINANCE_FAPI = "https://fapi.binance.com"   # USD-M Futures
BINANCE_DAPI = "https://dapi.binance.com"   # COIN-M Futures
DEFAULT_FEE_RATE = 0.001  # %0.1 varsayilan taker ucreti

# Yaygin stabil ve fiat kotalar
STABLES_OR_FIATS = {
    "USDT", "USDC", "BUSD", "FDUSD", "TUSD",
    "EUR", "TRY", "BRL", "GBP", "JPY", "AUD",
}

# Major stabil coinler ve buyuk varlıklar icin realistik oranlar (arbitraj onleme)
REALISTIC_RATES = {
    "USDT": 1.0,
    "USDC": 1.0,
    "BUSD": 1.0,
    "FDUSD": 1.0,
    "TUSD": 1.0,
    # Major coinler icin de realistik donusum (spot fiyat yerine kullanilacak)
    "BTC": 1.0,   # BTC/USDT spot fiyatini kullan
    "ETH": 1.0,   # ETH/USDT spot fiyatini kullan
    "BNB": 1.0,   # BNB/USDT spot fiyatini kullan
}

SESSION: requests.Session = None

# Colorama'yı başlat (Windows uyumluluğu için)
init(autoreset=True)

def init_http_session() -> requests.Session:
    global SESSION
    if SESSION is not None:
        return SESSION
    session = requests.Session()
    session.headers.update({
        "User-Agent": "best-pair-scanner-v2/1.0 (+https://binance.com)",
        "Accept": "application/json",
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "Expires": "0"
    })
    retry = Retry(
        total=3,
        read=3,
        connect=3,
        backoff_factor=0.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=10, pool_maxsize=10)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    SESSION = session
    return SESSION


def p(msg: str) -> None:
    print(msg, flush=True)

def p_info(msg: str) -> None:
    """Bilgi mesajları - mavi"""
    print(f"{Fore.CYAN}{msg}{Style.RESET_ALL}", flush=True)

def p_success(msg: str) -> None:
    """Başarı mesajları - yeşil"""
    print(f"{Fore.GREEN}{msg}{Style.RESET_ALL}", flush=True)

def p_warning(msg: str) -> None:
    """Uyarı mesajları - sarı"""
    print(f"{Fore.YELLOW}{msg}{Style.RESET_ALL}", flush=True)

def p_error(msg: str) -> None:
    """Hata mesajları - kırmızı"""
    print(f"{Fore.RED}{msg}{Style.RESET_ALL}", flush=True)

def p_header(msg: str) -> None:
    """Başlık mesajları - kalın mavi"""
    print(f"{Fore.BLUE}{Style.BRIGHT}{msg}{Style.RESET_ALL}", flush=True)

def p_coin(symbol: str, msg: str) -> None:
    """Coin detayları - yeşil coin adı + beyaz detay"""
    print(f"{Fore.GREEN}{Style.BRIGHT}{symbol:<6}{Style.RESET_ALL}: {msg}", flush=True)

def p_total(msg: str) -> None:
    """Toplam değer - kalın sarı"""
    print(f"{Fore.YELLOW}{Style.BRIGHT}{msg}{Style.RESET_ALL}", flush=True)


def fetch_json(url: str, params: Dict = None) -> Dict:
    session = init_http_session()
    resp = session.get(url, params=params or {}, timeout=15)
    resp.raise_for_status()
    return resp.json()


def fetch_json_no_cache(url: str, params: Dict = None) -> Dict:
    """Public API'ler için cache header'larıyla fresh data çeker."""
    session = init_http_session()
    # Her request için yeni session header'ları
    headers = {
        "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
        "Pragma": "no-cache",
        "Expires": "0",
        "If-None-Match": "",  # ETag cache'ini bypass et
        "If-Modified-Since": ""  # Last-Modified cache'ini bypass et
    }
    resp = session.get(url, params=params or {}, headers=headers, timeout=15)
    resp.raise_for_status()
    return resp.json()


def get_all_prices_map(verbose: bool = False) -> Dict[str, float]:
    if verbose:
        p_info("[1/6] En güncel spot fiyatları çekiliyor...")
    # 24h ticker endpoint'i daha güncel ve güvenilir fiyat verileri sağlar
    data = fetch_json_no_cache(f"{BINANCE_API}/api/v3/ticker/24hr")
    return {item["symbol"]: float(item["lastPrice"]) for item in data if item["lastPrice"]}


def get_all_book_bids_map(verbose: bool = False) -> Dict[str, float]:
    if verbose:
        p_info("[2/6] En güncel bid fiyatları çekiliyor...")
    # bookTicker endpoint'i gerçek zamanlı en iyi bid/ask fiyatlarını sağlar
    data = fetch_json_no_cache(f"{BINANCE_API}/api/v3/ticker/bookTicker")
    return {item["symbol"]: float(item["bidPrice"]) for item in data if item["bidPrice"] and float(item["bidPrice"]) > 0}


def load_exchange_symbols(verbose: bool = False) -> List[Dict]:
    if verbose:
        p_info("[3/6] Sembol bilgileri cekiliyor...")
    info = fetch_json_no_cache(f"{BINANCE_API}/api/v3/exchangeInfo")
    return info.get("symbols", [])


def get_spot_symbols_for_base(base_asset: str, all_symbols: List[Dict]) -> List[Dict]:
    symbols = []
    for s in all_symbols:
        if s.get("baseAsset") != base_asset:
            continue
        if s.get("status") != "TRADING":
            continue
        permissions = s.get("permissions", [])
        is_spot_allowed = ("SPOT" in permissions) or s.get("isSpotTradingAllowed", True)
        if not is_spot_allowed:
            continue
        symbols.append({"symbol": s["symbol"], "quoteAsset": s["quoteAsset"]})
    return symbols


def build_conversion_graph(all_symbols: List[Dict], all_prices: Dict[str, float], verbose: bool = False) -> Dict[str, List[Tuple[str, float]]]:
    if verbose:
        p_info("[4/6] Donusum grafigi olusturuluyor...")
    graph: Dict[str, List[Tuple[str, float]]] = {}
    for s in all_symbols:
        if s.get("status") != "TRADING":
            continue
        permissions = s.get("permissions", [])
        is_spot_allowed = ("SPOT" in permissions) or s.get("isSpotTradingAllowed", True)
        if not is_spot_allowed:
            continue
        symbol = s["symbol"]
        price = all_prices.get(symbol)
        if price is None or price == 0:
            continue
        base = s["baseAsset"]
        quote = s["quoteAsset"]
        graph.setdefault(base, []).append((quote, float(price)))
        graph.setdefault(quote, []).append((base, 1.0 / float(price)))
    return graph


def find_best_rate(source: str, target: str, graph: Dict[str, List[Tuple[str, float]]], fee_rate: float, max_steps: int = 4) -> float:
    if source == target:
        return 1.0
    current: Dict[str, float] = {source: 1.0}
    best_to_target: float = 0.0
    for _ in range(1, max_steps + 1):
        next_layer: Dict[str, float] = {}
        for u, rate in current.items():
            for v, mult in graph.get(u, []):
                # Her donusum adiminda komisyonu uygula
                new_rate = rate * mult * (1.0 - fee_rate)
                if new_rate > next_layer.get(v, 0.0):
                    next_layer[v] = new_rate
        candidate = next_layer.get(target, 0.0)
        if candidate > best_to_target:
            best_to_target = candidate
        current = next_layer
    return best_to_target if best_to_target > 0 else None


def evaluate_all_pairs_for_base(base_asset: str, fee_rate: float, all_prices: Dict[str, float], all_bids: Dict[str, float], all_symbols: List[Dict], graph: Dict[str, List[Tuple[str, float]]],) -> List[Dict]:
    pairs = get_spot_symbols_for_base(base_asset, all_symbols)
    results: List[Dict] = []
    
    # Once USDT paritesi varsa onu bul (realistik referans)
    usdt_pair = None
    for pair in pairs:
        if pair["quoteAsset"] == "USDT":
            symbol = pair["symbol"]
            bid = all_bids.get(symbol)
            if bid and bid > 0:
                usdt_pair = {"symbol": symbol, "quote": "USDT", "bid": bid, "usdt_per_base": bid * (1.0 - fee_rate)}
                break
    
    for pair in pairs:
        symbol = pair["symbol"]
        quote = pair["quoteAsset"]
        bid = all_bids.get(symbol)
        if bid is None or bid == 0:
            continue
            
        # USDT paritesi: dogrudan kullan
        if quote == "USDT":
            proceeds_in_quote = bid * (1.0 - fee_rate)
            usdt_per_base = proceeds_in_quote
        # Major coinler ve TRY icin: sadece spot fiyatini kullan (arbitraj engelle)
        elif quote in ["BTC", "ETH", "BNB", "TRY", "EUR", "BRL"]:
            quote_usdt_price = all_prices.get(f"{quote}USDT")
            if quote_usdt_price and quote_usdt_price > 0:
                proceeds_in_quote = bid * (1.0 - fee_rate)
                usdt_per_base = proceeds_in_quote * quote_usdt_price
            else:
                continue
        # Diger coinler: grafik donusumu
        else:
            multiplier = find_best_rate(quote, "USDT", graph, fee_rate, max_steps=3)
            if multiplier is None:
                continue
            proceeds_in_quote = bid * (1.0 - fee_rate)
            usdt_per_base = proceeds_in_quote * multiplier
            
        # Eger USDT paritesi varsa ve bu deger %20'den fazla yuksekse, USDT paritesi degerini kullan (realistik sinir)
        if usdt_pair and usdt_per_base > usdt_pair["usdt_per_base"] * 1.20:
            usdt_per_base = usdt_pair["usdt_per_base"]
            symbol = f"{symbol} (USDT'ye normalize edildi)"
            
        results.append({
            "symbol": symbol,
            "quote": quote,
            "bid": bid,
            "usdt_per_base": usdt_per_base,
        })
    
    results.sort(key=lambda x: x["usdt_per_base"], reverse=True)
    return results


# ---- Hesap bakiyesi (private) ----

def sign_params(params: Dict[str, str], secret: str) -> str:
    query = urlencode(params, doseq=True)
    return hmac.new(secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()


def private_get(path: str, params: Dict[str, str], api_key: str, api_secret: str) -> Dict:
    session = init_http_session()
    params = dict(params)
    params["timestamp"] = str(int(time.time() * 1000))
    params["recvWindow"] = "5000"
    signature = sign_params(params, api_secret)
    params["signature"] = signature
    headers = {"X-MBX-APIKEY": api_key}
    url = f"{BINANCE_API}{path}"
    resp = session.get(url, params=params, headers=headers, timeout=15)
    resp.raise_for_status()
    return resp.json()


def private_sapi_get(path: str, params: Dict[str, str], api_key: str, api_secret: str) -> Dict:
    """Signed SAPI GET (spot/margin/funding)."""
    session = init_http_session()
    params = dict(params)
    params["timestamp"] = str(int(time.time() * 1000))
    params["recvWindow"] = "5000"
    signature = sign_params(params, api_secret)
    params["signature"] = signature
    headers = {"X-MBX-APIKEY": api_key}
    url = f"{BINANCE_API}{path}"
    resp = session.get(url, params=params, headers=headers, timeout=15)
    resp.raise_for_status()
    return resp.json()


def private_fapi_get(path: str, params: Dict[str, str], api_key: str, api_secret: str) -> Dict:
    """Signed FAPI GET (USD-M futures)."""
    session = init_http_session()
    params = dict(params)
    params["timestamp"] = str(int(time.time() * 1000))
    params["recvWindow"] = "5000"
    signature = sign_params(params, api_secret)
    params["signature"] = signature
    headers = {"X-MBX-APIKEY": api_key}
    url = f"{BINANCE_FAPI}{path}"
    resp = session.get(url, params=params, headers=headers, timeout=15)
    resp.raise_for_status()
    return resp.json()


def private_dapi_get(path: str, params: Dict[str, str], api_key: str, api_secret: str) -> Dict:
    """Signed DAPI GET (COIN-M futures)."""
    session = init_http_session()
    params = dict(params)
    params["timestamp"] = str(int(time.time() * 1000))
    params["recvWindow"] = "5000"
    signature = sign_params(params, api_secret)
    params["signature"] = signature
    headers = {"X-MBX-APIKEY": api_key}
    url = f"{BINANCE_DAPI}{path}"
    resp = session.get(url, params=params, headers=headers, timeout=15)
    resp.raise_for_status()
    return resp.json()


def get_spot_balances(api_key: str, api_secret: str) -> List[Tuple[str, float]]:
    data = private_get("/api/v3/account", {}, api_key, api_secret)
    result: List[Tuple[str, float]] = []
    for b in data.get("balances", []):
        asset = b.get("asset")
        free_amt = float(b.get("free", 0.0))
        locked_amt = float(b.get("locked", 0.0))
        amt = free_amt + locked_amt
        if amt > 0:
            result.append((asset, amt))
    return result


def get_margin_cross_balances(api_key: str, api_secret: str) -> List[Tuple[str, float]]:
    try:
        data = private_sapi_get("/sapi/v1/margin/account", {}, api_key, api_secret)
    except Exception:
        return []
    result: List[Tuple[str, float]] = []
    for it in data.get("userAssets", []):
        asset = it.get("asset")
        free_amt = float(it.get("free", 0.0))
        locked_amt = float(it.get("locked", 0.0))
        net = float(it.get("netAsset", 0.0))
        amt = max(free_amt + locked_amt, net)
        if amt > 0:
            result.append((asset, amt))
    return result


def get_margin_isolated_balances(api_key: str, api_secret: str) -> List[Tuple[str, float]]:
    try:
        data = private_sapi_get("/sapi/v1/margin/isolated/account", {"detail": "true"}, api_key, api_secret)
    except Exception:
        return []
    result: List[Tuple[str, float]] = []
    for row in data.get("assets", []):
        for side in (row.get("baseAsset", {}), row.get("quoteAsset", {})):
            asset = side.get("asset")
            free_amt = float(side.get("free", 0.0))
            locked_amt = float(side.get("locked", 0.0))
            net = float(side.get("netAsset", 0.0)) if side.get("netAsset") is not None else 0.0
            amt = max(free_amt + locked_amt, net)
            if asset and amt > 0:
                result.append((asset, amt))
    return result


def get_funding_balances(api_key: str, api_secret: str) -> List[Tuple[str, float]]:
    # funding cüzdanı: /sapi/v1/asset/getFundingAsset
    try:
        data = private_sapi_get("/sapi/v1/asset/getFundingAsset", {}, api_key, api_secret)
    except Exception:
        return []
    result: List[Tuple[str, float]] = []
    if isinstance(data, list):
        for it in data:
            asset = it.get("asset")
            free_amt = float(it.get("free", 0.0))
            locked_amt = float(it.get("locked", 0.0))
            amt = free_amt + locked_amt
            if asset and amt > 0:
                result.append((asset, amt))
    return result


def get_portfolio_margin_balances(api_key: str, api_secret: str) -> List[Tuple[str, float]]:
    """Portfolio Margin (PM) hesap bakiyeleri.
    Binance SAPI dokumantasyonuna gore PM icin uygun endpointler:
      - /sapi/v1/portfolio/account (beta/yerine gore degisebilir)
    Bu fonksiyon, mevcut/erişilebilir endpoint'lerden liste almayi dener.
    """
    # Olası endpoint 1: /sapi/v1/portfolio/account
    try:
        data = private_sapi_get("/sapi/v1/portfolio/account", {}, api_key, api_secret)
    except Exception:
        data = None

    result: List[Tuple[str, float]] = []
    if isinstance(data, dict):
        # Muhtemel format: { accountEquity: ..., assets: [{asset:"BTC", free:"...", locked:"..."}, ...] }
        assets = data.get("assets") or data.get("positions") or []
        if isinstance(assets, list):
            for it in assets:
                asset = it.get("asset") or it.get("symbol")
                free_amt = float(it.get("free", 0.0)) if it.get("free") is not None else 0.0
                locked_amt = float(it.get("locked", 0.0)) if it.get("locked") is not None else 0.0
                wallet = float(it.get("walletBalance", 0.0)) if it.get("walletBalance") is not None else 0.0
                amt = max(free_amt + locked_amt, wallet)
                if asset and amt > 0:
                    result.append((asset, amt))

    # Yetersiz ise alternatif olarak cross margin endpointinden gelen netAsset'leri de PM icin yaklasik kabul edebiliriz.
    if not result:
        try:
            result = get_margin_cross_balances(api_key, api_secret)
        except Exception:
            result = []

    return result


def get_futures_um_balances(api_key: str, api_secret: str) -> List[Tuple[str, float]]:
    # USD-M Futures: availableBalance
    try:
        data = private_fapi_get("/fapi/v2/balance", {}, api_key, api_secret)
    except Exception:
        return []
    result: List[Tuple[str, float]] = []
    for it in data:
        asset = it.get("asset")
        avail = float(it.get("availableBalance", 0.0))
        if asset and avail > 0:
            result.append((asset, avail))
    return result


def get_futures_cm_balances(api_key: str, api_secret: str) -> List[Tuple[str, float]]:
    # COIN-M Futures: balance
    try:
        data = private_dapi_get("/dapi/v1/balance", {}, api_key, api_secret)
    except Exception:
        return []
    result: List[Tuple[str, float]] = []
    for it in data:
        asset = it.get("asset")
        balance = float(it.get("balance", 0.0))
        if asset and balance > 0:
            result.append((asset, balance))
    return result


def merge_balances(lists: List[List[Tuple[str, float]]], verbose: bool = False) -> Dict[str, float]:
    totals: Dict[str, float] = {}
    source_count: Dict[str, int] = {}
    for lst in lists:
        for asset, amt in lst:
            totals[asset] = totals.get(asset, 0.0) + float(amt)
            source_count[asset] = source_count.get(asset, 0) + 1
    
    if verbose:
        p("Bakiye birlestirme detaylari:")
        for asset, total in sorted(totals.items(), key=lambda x: x[1], reverse=True):
            if total > 0.001:  # Sadece anlamli miktarlari goster
                p(f"  {asset}: {total:.6f} (kaynak sayisi: {source_count[asset]})")
    
    return totals


def compare_markets_for_symbol(symbol: str, all_prices: Dict[str, float], all_bids: Dict[str, float], all_symbols: List[Dict]) -> None:
    """Binance Compare Markets benzeri - bir coin icin tum pazarlari karsilastir"""
    
    p_header(f"📊 {symbol.upper()} İÇİN PAZAR KARŞILAŞTIRMASI 📊")
    p_header("="*60)
    
    # Bu coin icin tum mevcut pariteler
    available_pairs = []
    base_asset = symbol.upper()
    
    for s in all_symbols:
        if s.get("baseAsset") != base_asset:
            continue
        if s.get("status") != "TRADING":
            continue
        permissions = s.get("permissions", [])
        is_spot_allowed = ("SPOT" in permissions) or s.get("isSpotTradingAllowed", True)
        if not is_spot_allowed:
            continue
            
        pair_symbol = s["symbol"]
        quote_asset = s["quoteAsset"]
        
        # Fiyat bilgilerini al
        current_price = all_prices.get(pair_symbol)
        bid_price = all_bids.get(pair_symbol)
        
        if current_price and bid_price:
            available_pairs.append({
                "symbol": pair_symbol,
                "quote": quote_asset,
                "price": current_price,
                "bid": bid_price,
                "spread_pct": ((current_price - bid_price) / current_price) * 100
            })
    
    if not available_pairs:
        p_error(f"{symbol.upper()} icin aktif spot parite bulunamadi!")
        return
    
    # Kategorilere ayir
    major_quotes = ["USDT", "USDC", "BUSD", "FDUSD"]
    crypto_quotes = ["BTC", "ETH", "BNB"]
    fiat_quotes = ["TRY", "EUR", "GBP", "BRL"]
    
    def categorize_pairs(pairs):
        major = [p for p in pairs if p["quote"] in major_quotes]
        crypto = [p for p in pairs if p["quote"] in crypto_quotes]
        fiat = [p for p in pairs if p["quote"] in fiat_quotes]
        others = [p for p in pairs if p["quote"] not in major_quotes + crypto_quotes + fiat_quotes]
        return major, crypto, fiat, others
    
    major, crypto, fiat, others = categorize_pairs(available_pairs)
    
    def display_category(title: str, pairs: List[Dict], emoji: str):
        if not pairs:
            return
        p_info(f"\n{emoji} {title}")
        p("-" * 50)
        
        # Fiyata gore sirala (yuksekten dusuge)
        pairs_sorted = sorted(pairs, key=lambda x: x["price"], reverse=True)
        
        for pair in pairs_sorted:
            spread_color = Fore.GREEN if pair["spread_pct"] < 0.1 else Fore.YELLOW if pair["spread_pct"] < 0.5 else Fore.RED
            p(f"{Fore.CYAN}{pair['symbol']:<15}{Style.RESET_ALL} | "
              f"Fiyat: {Fore.YELLOW}{pair['price']:<12.8f}{Style.RESET_ALL} | "
              f"Bid: {pair['bid']:<12.8f} | "
              f"Spread: {spread_color}{pair['spread_pct']:.3f}%{Style.RESET_ALL}")
    
    display_category("STABLECOIN PAZARLARI", major, "💰")
    display_category("CRYPTO PAZARLARI", crypto, "🚀")
    display_category("FIAT PAZARLARI", fiat, "🌍")
    display_category("DİĞER PAZARLAR", others, "⚡")
    
    # En iyi bid fiyati
    best_bid_pair = max(available_pairs, key=lambda x: x["bid"])
    best_price_pair = max(available_pairs, key=lambda x: x["price"])
    lowest_spread_pair = min(available_pairs, key=lambda x: x["spread_pct"])
    
    p_header("\n🏆 EN İYİ FIRSATLAR")
    p_success(f"En Yüksek Bid: {best_bid_pair['symbol']} - {best_bid_pair['bid']:.8f} {best_bid_pair['quote']}")
    p_success(f"En Yüksek Fiyat: {best_price_pair['symbol']} - {best_price_pair['price']:.8f} {best_price_pair['quote']}")
    p_success(f"En Düşük Spread: {lowest_spread_pair['symbol']} - {lowest_spread_pair['spread_pct']:.3f}%")
    
    p_header("="*60)


def find_arbitrage_cycles(assets: List[str], all_prices: Dict[str, float], all_bids: Dict[str, float], fee_rate: float) -> List[Dict]:
    """Belirtilen varlıklar arasında arbitraj döngülerini bulur."""
    cycles = []
    
    # Sadece 3'lü döngüleri kontrol et (performans için)
    for cycle_length in [3]:
        # Tüm kombinasyonları oluştur
        from itertools import permutations
        for perm in permutations(assets, cycle_length):
            # Döngüyü tamamla (başlangıca geri dön)
            full_cycle = list(perm) + [perm[0]]
            
            # Her adım için geçerli parite var mı kontrol et
            path_valid = True
            conversion_rates = []
            symbols_used = []
            
            for i in range(len(full_cycle) - 1):
                base = full_cycle[i]
                quote = full_cycle[i + 1]
                
                # Doğrudan parite kontrol et (BASE/QUOTE)
                symbol1 = f"{base}{quote}"
                symbol2 = f"{quote}{base}"
                
                rate = None
                symbol_used = None
                
                if symbol1 in all_bids and all_bids[symbol1] > 0:
                    # Doğrudan satış (BASE -> QUOTE)
                    rate = all_bids[symbol1] * (1 - fee_rate)
                    symbol_used = symbol1
                elif symbol2 in all_prices and all_prices[symbol2] > 0:
                    # Ters alım (BASE <- QUOTE, yani 1/price)
                    rate = (1 / all_prices[symbol2]) * (1 - fee_rate)
                    symbol_used = f"{symbol2} (ters)"
                
                if rate is None:
                    path_valid = False
                    break
                    
                conversion_rates.append(rate)
                symbols_used.append(symbol_used)
            
            if path_valid:
                # Toplam dönüşüm oranını hesapla
                total_rate = 1.0
                for rate in conversion_rates:
                    total_rate *= rate
                
                # Kâr/zarar yüzdesi
                profit_percent = (total_rate - 1.0) * 100
                
                cycles.append({
                    "cycle": " → ".join(full_cycle),
                    "assets": full_cycle,
                    "symbols": symbols_used,
                    "rates": conversion_rates,
                    "total_rate": total_rate,
                    "profit_percent": profit_percent,
                    "is_profitable": total_rate > 1.0
                })
    
    # Kârlılığa göre sırala (en kârlı önce)
    cycles.sort(key=lambda x: x["total_rate"], reverse=True)
    return cycles


def analyze_arbitrage_opportunities(assets: List[str], all_prices: Dict[str, float], all_bids: Dict[str, float], fee_rate: float) -> None:
    """Arbitraj fırsatlarını analiz edip rapor eder."""
    
    p_header("🔄 ARBİTRAJ ANALİZİ BAŞLATIYOR")
    p_info(f"Analiz edilen varlıklar: {', '.join(assets)}")
    p_info(f"Komisyon oranı: %{fee_rate*100:.3f}")
    
    # Debug: mevcut pariteler kontrol et
    p_info("Mevcut pariteler kontrol ediliyor...")
    for i, asset1 in enumerate(assets):
        for asset2 in assets[i+1:]:
            symbol1 = f"{asset1}{asset2}"
            symbol2 = f"{asset2}{asset1}"
            has_pair = (symbol1 in all_prices) or (symbol2 in all_prices)
            if has_pair:
                p_info(f"  ✓ {asset1}/{asset2} paritesi mevcut")
            else:
                p_warning(f"  ✗ {asset1}/{asset2} paritesi bulunamadı")
    print()
    
    cycles = find_arbitrage_cycles(assets, all_prices, all_bids, fee_rate)
    p_info(f"Bulunan döngü sayısı: {len(cycles)}")
    
    if not cycles:
        p_warning("❌ Hiçbir geçerli arbitraj döngüsü bulunamadı!")
        p_info("Bu durum şu nedenlerden kaynaklanabilir:")
        p_info("  • Belirtilen varlık çiftleri Binance'te mevcut değil")
        p_info("  • Piyasa verisi alınamadı")
        p_info("  • Tüm döngüler komisyonlarla birlikte kârsız")
        return
    
    p_header("💰 ARBİTRAJ FIRSATLARI")
    p_header("=" * 80)
    
    profitable_count = sum(1 for c in cycles if c["is_profitable"])
    
    p_info(f"✅ Toplam {len(cycles)} döngü analiz edildi")
    p_success(f"🚀 {profitable_count} kârlı fırsat bulundu") if profitable_count > 0 else p_warning("⚠️  Kârlı fırsat bulunamadı")
    print()
    
    # En iyi 10 fırsatı göster
    for i, cycle in enumerate(cycles[:10], 1):
        profit_color = Fore.GREEN if cycle["is_profitable"] else Fore.RED
        profit_symbol = "📈" if cycle["is_profitable"] else "📉"
        
        p(f"{profit_symbol} {i:2d}. {Fore.CYAN}{cycle['cycle']:<25}{Style.RESET_ALL} | "
          f"Net Oran: {cycle['total_rate']:.6f} | "
          f"Kâr: {profit_color}{cycle['profit_percent']:+.4f}%{Style.RESET_ALL}")
        
        # Detayları göster (sadece ilk 3 için)
        if i <= 3:
            p("     Adımlar:")
            for j, (symbol, rate) in enumerate(zip(cycle['symbols'], cycle['rates'])):
                p(f"       {j+1}. {symbol:<15} → Oran: {rate:.6f}")
            print()
    
    # Özet istatistikler
    if cycles:
        best_cycle = cycles[0]
        worst_cycle = cycles[-1]
        
        p_header("📊 İSTATİSTİKLER")
        p_success(f"En İyi Fırsat: {best_cycle['cycle']} (%{best_cycle['profit_percent']:+.4f})")
        p_error(f"En Kötü Fırsat: {worst_cycle['cycle']} (%{worst_cycle['profit_percent']:+.4f})")
        
        if profitable_count > 0:
            p_warning("⚠️  DİKKAT: Arbitraj fırsatları çok hızlı değişir. Gerçek işlem öncesi fiyatları tekrar kontrol edin!")


def load_api_keys_from_file(optional_path: Optional[str] = None) -> Tuple[Optional[str], Optional[str]]:
    """api_keys.txt dosyasindan API anahtarlarini okur.
    Desteklenen formatlar:
      1) Iki satir: [API_KEY]\n[API_SECRET]
      2) Anahtar=deger: BINANCE_API_KEY=..., BINANCE_API_SECRET=...
      3) key=..., secret=...
    """
    # Varsayilan dosya yolu: script dizinindeki api_keys.txt
    base_dir = os.path.dirname(__file__)
    path = optional_path or os.path.join(base_dir, "api_keys.txt")
    if not os.path.exists(path):
        return None, None

    key = None
    secret = None
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = [ln.strip() for ln in f.readlines() if ln.strip() and not ln.strip().startswith("#")]
        # Anahtar=deger satirlari var mi?
        for ln in lines:
            if "=" in ln:
                k, v = ln.split("=", 1)
                k = k.strip().lower()
                v = v.strip()
                if k in ("binance_api_key", "api_key", "key"):
                    key = v
                elif k in ("binance_api_secret", "api_secret", "secret"):
                    secret = v
        # Hala yoksa iki satir varsayimi yapalim
        if (key is None or secret is None) and len(lines) >= 2:
            key = key or lines[0]
            secret = secret or lines[1]
    except Exception:
        return None, None

    return key, secret


def main():
    parser = argparse.ArgumentParser(description="Binance V2: Hesaptaki varliklar icin en karlı parite tavsiyesi")
    parser.add_argument("--fee", type=float, default=DEFAULT_FEE_RATE, help="Islem ucreti orani (ornegin 0.001 = %0.1)")
    parser.add_argument("--min-balance", type=float, default=5.0, help="Minimum USDT degeri bu olan varliklari goster (varsayilan: 5.0 USDT)")
    parser.add_argument("--exclude", default="", help="Virgulle ayrilmis dislanacak varliklar (orn: BNB,ETH)")
    # Varsayilan: stabil/fiat DAHIL. Isterseniz --exclude-stables ile kapatabilirsiniz.
    parser.add_argument("--include-stables", dest="include_stables", action="store_true", default=True, help="Stabil/fiat varliklari DAHIL ET (varsayilan: acik)")
    parser.add_argument("--exclude-stables", dest="include_stables", action="store_false", help="Stabil/fiat varliklari HARIC TUT")
    parser.add_argument("--sources", default="all", help="Kullanilacak kaynaklar: all veya virgullu liste (spot,funding,margin_cross,margin_isolated,portfolio_margin,futures_um,futures_cm)")
    parser.add_argument("--compare-markets", action="store_true", help="Pazarlari karsilastir ve en iyi fiyatlari goster")
    parser.add_argument("--symbol", help="Karsilastirilacak coin sembol (orn: BTC, ETH)")
    parser.add_argument("--arbitrage", action="store_true", help="Arbitraj analizi yap - belirtilen varliklar arasinda dongu firsatlarini bul")
    parser.add_argument("--assets", default="PAXG,ETH,BNB,BTC,USDC,USDT", help="Arbitraj icin kullanilacak varlik listesi (virgul ile ayrilmis)")
    parser.add_argument("--portfolio-arbitrage", action="store_true", help="Portfoydeki varliklar icin arbitraj onerileri goster")
    args = parser.parse_args()

    api_key = os.getenv("BINANCE_API_KEY")
    api_secret = os.getenv("BINANCE_API_SECRET")
    if not api_key or not api_secret:
        # Ortam degiskenleri yoksa dosyadan dene
        file_key, file_secret = load_api_keys_from_file()
        api_key = api_key or file_key
        api_secret = api_secret or file_secret
    if not api_key or not api_secret:
        p_error("HATA: BINANCE_API_KEY ve BINANCE_API_SECRET ortam degiskenlerini ayarlayin.")
        return

    exclude_assets = {a.strip().upper() for a in args.exclude.split(",") if a.strip()}
    # NFT ve düşük değerli varlıkları otomatik ekle
    exclude_assets.update({"NFT", "PENGU", "BTTC", "SHIB", "LUNC", "USTC", "FTT"})

    p_header("🚀 Binance En Karlı Parite Analizi Başlıyor...")
    p_info("En güncel Binance spot verileri çekiliyor, lütfen bekleyin...")
    
    # Her çalıştırmada fresh data garantisi için timestamp'li çağrılar
    start_time = time.time()
    all_prices = get_all_prices_map(verbose=True)
    all_bids = get_all_book_bids_map(verbose=True)
    all_symbols = load_exchange_symbols(verbose=True)
    graph = build_conversion_graph(all_symbols, all_prices, verbose=True)
    
    fetch_duration = time.time() - start_time
    p_success(f"✅ Veri çekme tamamlandı ({fetch_duration:.2f} saniye) - {len(all_prices)} parite fiyatı güncellendi")
    
    # Compare Markets modu
    if args.compare_markets:
        if not args.symbol:
            p_error("--compare-markets için --symbol parametresi gerekli (orn: --symbol BTC)")
            return
        compare_markets_for_symbol(args.symbol, all_prices, all_bids, all_symbols)
        return
    
    # Arbitraj Analizi modu
    if args.arbitrage:
        assets = [asset.strip().upper() for asset in args.assets.split(",") if asset.strip()]
        if len(assets) < 3:
            p_error("Arbitraj analizi için en az 3 varlık gerekli!")
            return
        analyze_arbitrage_opportunities(assets, all_prices, all_bids, args.fee)
        return
    
    # Portföy Arbitraj modu
    if args.portfolio_arbitrage:
        # Önce bakiyeleri al
        lists: List[List[Tuple[str, float]]] = []
        lists.append(get_spot_balances(api_key, api_secret))
        lists.append(get_funding_balances(api_key, api_secret))
        totals = merge_balances(lists, verbose=False)
        
        analyze_portfolio_arbitrage(totals, all_prices, all_bids, args.fee)
        return

    # Kaynaklardan bakiyeleri topla
    use_all = args.sources.strip().lower() == "all"
    wanted = set([s.strip().lower() for s in args.sources.split(",")]) if not use_all else {
        "spot", "funding", "margin_cross", "margin_isolated", "portfolio_margin", "futures_um", "futures_cm"
    }

    lists: List[List[Tuple[str, float]]] = []
    if use_all or "spot" in wanted:
        p_info("[5/6] Spot bakiyeleri cekiliyor...")
        lists.append(get_spot_balances(api_key, api_secret))
    if use_all or "funding" in wanted:
        p_info("[5/6] Funding bakiyeleri cekiliyor...")
        lists.append(get_funding_balances(api_key, api_secret))
    if use_all or "margin_cross" in wanted:
        p_info("[5/6] Cross margin bakiyeleri cekiliyor...")
        lists.append(get_margin_cross_balances(api_key, api_secret))
    if use_all or "margin_isolated" in wanted:
        p_info("[5/6] Isolated margin bakiyeleri cekiliyor...")
        lists.append(get_margin_isolated_balances(api_key, api_secret))
    if use_all or "portfolio_margin" in wanted:
        p_info("[5/6] Portfolio margin bakiyeleri cekiliyor...")
        lists.append(get_portfolio_margin_balances(api_key, api_secret))
    if use_all or "futures_um" in wanted:
        p_info("[5/6] USD-M futures bakiyeleri cekiliyor...")
        lists.append(get_futures_um_balances(api_key, api_secret))
    if use_all or "futures_cm" in wanted:
        p_info("[5/6] COIN-M futures bakiyeleri cekiliyor...")
        lists.append(get_futures_cm_balances(api_key, api_secret))

    totals = merge_balances(lists, verbose=True)

    # Filtreleme (USDT degeri uzerinden)
    filtered: List[Tuple[str, float]] = []
    for asset, amt in totals.items():
        if amt <= 0:
            continue
        if asset in exclude_assets:
            continue
        if not args.include_stables and asset in STABLES_OR_FIATS:
            continue
            
        # Varlığın yaklaşık USDT değerini hesapla
        usdt_value = 0
        if asset in STABLES_OR_FIATS:
            usdt_value = amt * REALISTIC_RATES.get(asset, 1.0)
        else:
            price = all_prices.get(f"{asset}USDT")
            if price:
                usdt_value = amt * price
            else:
                multiplier = find_best_rate(asset, "USDT", graph, args.fee, max_steps=3)
                if multiplier:
                    usdt_value = amt * multiplier
        
        # USDT altı varlıkları yoksay (minimum değer kontrolü)
        if usdt_value < 1.0:
            continue
            
        if usdt_value >= args.min_balance:
            filtered.append((asset, amt))

    if not filtered:
        p_warning("Uygun bakiye bulunamadi (min, filtreler veya stables nedeniyle).")
        return

    print()
    p_header("="*60)
    p_header("💰 HESAPTAKI VARLIKLAR İÇİN EN KARLI TAVSİYELER 💰")
    p_header("="*60)
    portfolio_total_usdt: float = 0.0
    for asset, amount in filtered:
        pairs = evaluate_all_pairs_for_base(asset, args.fee, all_prices, all_bids, all_symbols, graph)
        if pairs:
            best = pairs[0]
            # Major stabil coinler icin arbitraj onleme
            if asset in REALISTIC_RATES and asset in ["USDT", "USDC", "BUSD", "FDUSD", "TUSD"]:
                usdt_rate = REALISTIC_RATES[asset]
                total_usdt = amount * usdt_rate
                p_coin(asset, f"💰 Stabil coin (1:1 oran) → {amount:g} {asset} ≈ {Fore.YELLOW}{total_usdt:.2f} USDT{Style.RESET_ALL}")
            else:
                total_usdt = best["usdt_per_base"] * amount
                p_coin(asset, f"🚀 En karlı → {Fore.CYAN}{best['symbol']:<12}{Style.RESET_ALL} | 1 {asset} ≈ {best['usdt_per_base']:.6f} USDT | {amount:g} {asset} ≈ {Fore.YELLOW}{total_usdt:.2f} USDT{Style.RESET_ALL}")
            portfolio_total_usdt += total_usdt
            continue

        # Pairs bulunamazsa: major stabil ise dogrudan 1:1, degilse grafikten tahmini donusum
        if asset in REALISTIC_RATES and asset in ["USDT", "USDC", "BUSD", "FDUSD", "TUSD"]:
            total_usdt = amount * REALISTIC_RATES[asset]
            portfolio_total_usdt += total_usdt
            p_coin(asset, f"💰 Stabil coin (1:1 oran) → {amount:g} {asset} ≈ {Fore.YELLOW}{total_usdt:.2f} USDT{Style.RESET_ALL}")
        else:
            multiplier = find_best_rate(asset, "USDT", graph, args.fee, max_steps=3)
            if multiplier:
                total_usdt = amount * multiplier * (1.0 - args.fee)
                portfolio_total_usdt += total_usdt
                p_coin(asset, f"⚠️  Tahmini oran (grafikten) → 1 {asset} ≈ {multiplier:.6f} USDT | {amount:g} {asset} ≈ {Fore.YELLOW}{total_usdt:.2f} USDT{Style.RESET_ALL}")
            else:
                p_coin(asset, f"❌ Uygun parite veya dönüşüm yolu bulunamadı")

    print()
    p_header("="*60)
    p_total(f"🎯 TOPLAM PORTFÖY DEĞERİ: {portfolio_total_usdt:.2f} USDT")
    p_header("="*60)
    
    # Portföy arbitraj analizi ekle
    print()
    analyze_portfolio_arbitrage(totals, all_prices, all_bids, args.fee)


def analyze_portfolio_arbitrage(balances: Dict[str, float], all_prices: Dict[str, float], all_bids: Dict[str, float], fee_rate: float) -> None:
    """Portföydeki varlıklar için gerçek arbitraj önerileri yapar."""
    
    # Sadece anlamlı bakiyesi olan varlıkları al (min 10 USDT değer)
    assets_with_balance = []
    for asset, amount in balances.items():
        if asset in ["NFT", "LDUSDC", "LDTHE"]:  # Bu varlıkları atla
            continue
        
        # USDT değerini hesapla
        usdt_value = 0
        if asset == "USDT":
            usdt_value = amount
        else:
            price = all_prices.get(f"{asset}USDT")
            if price:
                usdt_value = amount * price
        
        if usdt_value >= 100:  # Minimum 100 USDT değeri olan varlıkları dahil et (performans için)
            assets_with_balance.append({
                "asset": asset,
                "amount": amount,
                "usdt_value": usdt_value
            })
    
    if len(assets_with_balance) < 2:
        p_warning("Arbitraj için yeterli varlık bulunamadı (min 2 varlık, her biri 10+ USDT)")
        return
    
    p_header("🔄 PORTFÖY ARBİTRAJ ANALİZİ")
    p_info("Elinizdeki varlıklar arası en kârlı dönüşüm rotaları bulunuyor...")
    p_info(f"Analiz edilecek varlık sayısı: {len(assets_with_balance)}")
    for asset in assets_with_balance:
        p_info(f"  - {asset['asset']}: {asset['amount']:.6f} ({asset['usdt_value']:.2f} USDT)")
    print()
    
    # Her varlık için en iyi döngüleri bul
    best_opportunities = []
    
    for main_asset in assets_with_balance:
        asset_name = main_asset["asset"]
        amount = main_asset["amount"]
        initial_usdt_value = main_asset["usdt_value"]
        
        # Bu varlıktan başlayarak diğerlerine dönüş yapacak döngüleri test et
        other_assets = [a["asset"] for a in assets_with_balance if a["asset"] != asset_name]
        
        for target_asset in other_assets:
            # Sadece basit 3'lü döngü: ASSET1 -> ASSET2 -> ASSET1
            cycle_2_step = test_conversion_cycle([asset_name, target_asset, asset_name], amount, all_prices, all_bids, fee_rate)
            if cycle_2_step and cycle_2_step["profit_usdt"] > 0.5:  # En az 0.5 USDT kâr
                best_opportunities.append(cycle_2_step)
                p_info(f"✓ Fırsat bulundu: {cycle_2_step['cycle'][0]} → {cycle_2_step['cycle'][1]} → {cycle_2_step['cycle'][2]} (+{cycle_2_step['profit_usdt']:.2f} USDT)")
    
    # En kârlı fırsatları sırala
    best_opportunities.sort(key=lambda x: x["profit_usdt"], reverse=True)
    
    if not best_opportunities:
        p_warning("❌ Mevcut piyasa koşullarında kârlı arbitraj fırsatı bulunamadı.")
        p_info("💡 İpucu: Piyasa volatilitesi arttığında tekrar kontrol edin!")
        return
    
    p_header("💰 ÖNERİLEN ARBİTRAJ FIRSATLARI")
    p_header("="*80)
    
    for i, opp in enumerate(best_opportunities[:5], 1):  # En iyi 5 tanesini göster
        p_success(f"🎯 {i}. FIRSAT")
        p_coin("ROTA:", f"{' → '.join(opp['cycle'])}")
        p_coin("BAŞLANGIÇ:", f"{opp['initial_amount']:.6f} {opp['start_asset']} ({opp['initial_usdt_value']:.2f} USDT)")
        p_coin("SONUÇ:", f"{opp['final_amount']:.6f} {opp['start_asset']} ({opp['final_usdt_value']:.2f} USDT)")
        p_success(f"NET KÂR: +{opp['profit_usdt']:.2f} USDT (%{opp['profit_percent']:+.3f})")
        print()
        
        # Adım adım açıklama
        p_info("Adım adım işlemler:")
        for j, step in enumerate(opp['steps'], 1):
            p_info(f"  {j}. {step}")
        print()


def test_conversion_cycle(cycle: List[str], initial_amount: float, all_prices: Dict[str, float], all_bids: Dict[str, float], fee_rate: float) -> Dict:
    """Belirli bir döngü için gerçek dönüşüm hesaplaması yapar."""
    
    current_amount = initial_amount
    start_asset = cycle[0]
    steps = []
    
    # İlk USDT değerini hesapla
    if start_asset == "USDT":
        initial_usdt_value = initial_amount
    else:
        initial_price = all_prices.get(f"{start_asset}USDT")
        if not initial_price:
            return None
        initial_usdt_value = initial_amount * initial_price
    
    # Her dönüşüm adımını hesapla
    for i in range(len(cycle) - 1):
        from_asset = cycle[i]
        to_asset = cycle[i + 1]
        
        # Dönüşüm oranını bul
        symbol1 = f"{from_asset}{to_asset}"
        symbol2 = f"{to_asset}{from_asset}"
        
        conversion_rate = None
        symbol_used = None
        
        if symbol1 in all_bids and all_bids[symbol1] > 0:
            # Doğrudan satış
            conversion_rate = all_bids[symbol1] * (1 - fee_rate)
            symbol_used = symbol1
        elif symbol2 in all_prices and all_prices[symbol2] > 0:
            # Ters alım
            conversion_rate = (1 / all_prices[symbol2]) * (1 - fee_rate)
            symbol_used = f"{symbol2} (alım)"
        
        if conversion_rate is None:
            return None  # Bu dönüşüm mümkün değil
        
        # Yeni miktarı hesapla
        new_amount = current_amount * conversion_rate
        steps.append(f"{current_amount:.6f} {from_asset} → {new_amount:.6f} {to_asset} ({symbol_used})")
        current_amount = new_amount
    
    # Son USDT değerini hesapla
    if start_asset == "USDT":
        final_usdt_value = current_amount
    else:
        final_price = all_prices.get(f"{start_asset}USDT")
        if not final_price:
            return None
        final_usdt_value = current_amount * final_price
    
    profit_usdt = final_usdt_value - initial_usdt_value
    profit_percent = (profit_usdt / initial_usdt_value) * 100
    
    return {
        "cycle": cycle,
        "start_asset": start_asset,
        "initial_amount": initial_amount,
        "final_amount": current_amount,
        "initial_usdt_value": initial_usdt_value,
        "final_usdt_value": final_usdt_value,
        "profit_usdt": profit_usdt,
        "profit_percent": profit_percent,
        "steps": steps
    }


if __name__ == "__main__":
    main()


