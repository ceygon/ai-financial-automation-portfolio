"""
Binance En Karlı Parite Bulucu
==============================

Bu script, Binance borsasında belirli bir coin (örn: AVAX, XRP, BTC) için 
mevcut tüm spot paritelerini analiz ederek en karlı satış paritesini bulur.

ÖZELLİKLER:
- Binance'deki TÜM spot paritelerini tarar (sadece USDT değil)
- XRPJPY, AVAXBRL gibi dolaylı USDT çevrimli pariteleri de dahil eder
- Gerçek zamanlı bid fiyatlarını kullanır (satış yapacağınız fiyat)
- İşlem ücretini (%0.1) hesaba katar
- En iyi USDT karşılığını hesaplar (grafik algoritması ile)
- Canlı izleme modu ile sürekli güncelleme

KULLANIM:
1. Tek seferlik:    python binance_best_pair.py --base AVAX --amount 10
2. Canlı izleme:    python binance_best_pair.py --base AVAX --watch --interval 5
3. Etkileşimli:     python binance_best_pair.py

ÇIKTI ÖRNEĞİ:
- AVAXBNB: 1 AVAX ~= 26.92 USDT (bid: 0.04123 BNB), 10 AVAX ~= 269.20 USDT
- AVAXUSDC: 1 AVAX ~= 26.44 USDT (bid: 23.30 USDC), 10 AVAX ~= 264.40 USDT
- En karlı şu an: AVAXBNB -> 1 AVAX ~= 26.92 USDT (ücret dahil)

ALGORİTMA:
1. Binance API'den tüm fiyat ve order book verilerini çeker
2. Coin'in tüm spot paritelerini filtreler
3. Varlıklar arası dönüşüm grafiği oluşturur (BTC->USDT, EUR->USDT vb.)
4. Her parite için en iyi USDT çevrim yolunu bulur (max 4 adım)
5. İşlem ücreti düşüldükten sonra karşılaştırır
6. En karlı pariteyi ve tam listeyi gösterir

GEREKSINIMLER:
- requests kütüphanesi: pip install requests
- İnternet bağlantısı (Binance API erişimi)
"""

import argparse
import requests
import time
import datetime as dt
import os
from typing import Dict, List, Tuple
import heapq
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BINANCE_API = "https://api.binance.com"
DEFAULT_FEE_RATE = 0.001  # %0.1 varsayilan taker ucreti

SESSION: requests.Session = None

def init_http_session() -> requests.Session:
    global SESSION
    if SESSION is not None:
        return SESSION
    session = requests.Session()
    session.headers.update({
        "User-Agent": "best-pair-scanner/1.0 (+https://binance.com)",
        "Accept": "application/json",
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


def fetch_json(url: str, params: Dict = None) -> Dict:
    session = init_http_session()
    resp = session.get(url, params=params or {}, timeout=15)
    resp.raise_for_status()
    return resp.json()


def get_all_prices_map(verbose: bool = True) -> Dict[str, float]:
    """Tum semboller icin son fiyatlarin haritasi."""
    if verbose:
        p("[1/4] Fiyatlar cekiliyor...")
    data = fetch_json(f"{BINANCE_API}/api/v3/ticker/price")
    return {item["symbol"]: float(item["price"]) for item in data}


def get_all_book_bids_map(verbose: bool = True) -> Dict[str, float]:
    """Tum semboller icin en iyi bid fiyatlarini dondurur."""
    if verbose:
        p("[2/4] Order book (bid) verileri cekiliyor...")
    data = fetch_json(f"{BINANCE_API}/api/v3/ticker/bookTicker")
    return {item["symbol"]: float(item["bidPrice"]) for item in data}


def load_exchange_symbols(verbose: bool = True) -> List[Dict]:
    """Borsadaki tum sembolleri (spot) dondurur (exchangeInfo)."""
    if verbose:
        p("[3/4] Sembol bilgileri cekiliyor...")
    info = fetch_json(f"{BINANCE_API}/api/v3/exchangeInfo")
    return info.get("symbols", [])


def get_spot_symbols_for_base(base_asset: str, all_symbols: List[Dict]) -> List[Dict]:
    """Verilen base icin spot islem yapilabilen tum sembolleri getirir."""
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


def build_conversion_graph(all_symbols: List[Dict], all_prices: Dict[str, float], verbose: bool = True) -> Dict[str, List[Tuple[str, float]]]:
    """Varliklar arasi donusum grafi (A -> B, multiplier) olusturur."""
    total = len(all_symbols)
    if verbose:
        p(f"[4/4] Donusum grafigi olusturuluyor... (sembol sayisi: {total})")
    start = time.perf_counter()
    graph: Dict[str, List[Tuple[str, float]]] = {}
    edges_added = 0
    for idx, s in enumerate(all_symbols, 1):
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
        # base -> quote (1 base = price quote)
        graph.setdefault(base, []).append((quote, float(price)))
        # quote -> base (1 quote = 1/price base)
        graph.setdefault(quote, []).append((base, 1.0 / float(price)))
        edges_added += 2
        if verbose and idx % 500 == 0:
            pct = int(idx * 100 / total)
            p(f"  ilerleme: {idx}/{total} (%{pct})")
    if verbose:
        elapsed = time.perf_counter() - start
        p(f"  grafik hazir: {len(graph)} varlik, {edges_added} kenar, {elapsed:.2f}s")
    return graph


def find_best_rate(source: str, target: str, graph: Dict[str, List[Tuple[str, float]]], max_steps: int = 4) -> float:
    """Limitli adim sayisi ile en iyi carpim oranini bulur (cycles -> sonsuz olmasin diye).

    Bellman-Ford tarzı DP: dp_k[v] = k adımda v'ye ulasilan en iyi carpim orani.
    """
    if source == target:
        return 1.0
    current: Dict[str, float] = {source: 1.0}
    best_to_target: float = 0.0
    for step in range(1, max_steps + 1):
        next_layer: Dict[str, float] = {}
        for u, rate in current.items():
            for v, mult in graph.get(u, []):
                new_rate = rate * mult
                if new_rate > next_layer.get(v, 0.0):
                    next_layer[v] = new_rate
        candidate = next_layer.get(target, 0.0)
        if candidate > best_to_target:
            best_to_target = candidate
        current = next_layer
        # Kucuk ilerleme bilgisi
        # Not: bu fonksiyon cok sik cagirilacagi icin burada print yapmiyoruz
    return best_to_target if best_to_target > 0 else None


def evaluate_all_pairs(base_asset: str, fee_rate: float, verbose: bool = True) -> List[Dict]:
    all_prices = get_all_prices_map(verbose=verbose)
    all_bids = get_all_book_bids_map(verbose=verbose)
    all_symbols = load_exchange_symbols(verbose=verbose)
    pairs = get_spot_symbols_for_base(base_asset, all_symbols)
    graph = build_conversion_graph(all_symbols, all_prices, verbose=verbose)

    results: List[Dict] = []
    if verbose:
        p(f"[5/5] Pariteler degerlendiriliyor... (adet: {len(pairs)})")
    for pair in pairs:
        symbol = pair["symbol"]
        quote = pair["quoteAsset"]
        bid = all_bids.get(symbol)
        if bid is None or bid == 0:
            continue
        multiplier = find_best_rate(quote, "USDT", graph, max_steps=4)
        if multiplier is None:
            # USDT'ye dogrudan donusemeyen koteler atlanir
            continue
        proceeds_in_quote = bid * (1.0 - fee_rate)
        usdt_per_base = proceeds_in_quote * multiplier
        results.append({
            "symbol": symbol,
            "quote": quote,
            "bid": bid,
            "usdt_per_base": usdt_per_base,
        })

    results.sort(key=lambda x: x["usdt_per_base"], reverse=True)
    return results


def print_results(base: str, amount: float, results: List[Dict]) -> None:
    print(f"Bulabildigim {base} pariteleri (en karlidan dusuge):")
    for r in results:
        total_usdt = r["usdt_per_base"] * amount
        print(
            f"- {r['symbol']}: 1 {base} ~= {r['usdt_per_base']:.6f} USDT  "
            f"(bid: {r['bid']:.8f} {r['quote']}), {amount:g} {base} ~= {total_usdt:.2f} USDT"
        )
    best = results[0]
    print()
    print(
        f"En karlı su an: {best['symbol']}  ->  1 {base} ~= {best['usdt_per_base']:.6f} USDT (ucret dahil)"
    )


def main():
    parser = argparse.ArgumentParser(description="Binance: En karlı parite bulucu (interaktif)")
    parser.add_argument("--base", help="Temel varlık (örn: AVAX, BTC, ETH)")
    parser.add_argument("--amount", type=float, help="Elinizdeki miktar (BASE)")
    parser.add_argument("--fee", type=float, default=DEFAULT_FEE_RATE, help="Islem ucreti orani (ornegin 0.001 = %0.1)")
    parser.add_argument("--watch", action="store_true", help="Canli izleme modu (surekli guncelle)")
    parser.add_argument("--interval", type=float, default=5.0, help="Canli modda saniye cinsinden yenileme araligi")
    args = parser.parse_args()

    base = (args.base or input("Coin adını girin (ornek: AVAX): ")).strip().upper()
    amount_str = None
    if args.amount is None:
        amount_str = input("Miktar (varsayilan 1): ").strip()
    amount = args.amount if args.amount is not None else (float(amount_str) if amount_str else 1.0)
    fee = float(args.fee)

    if not args.watch:
        p("Veri cekiliyor, lutfen bekleyin...")
        results = evaluate_all_pairs(base, fee, verbose=True)
        if not results:
            print(f"{base} icin uygun parite bulunamadi veya USDT'ye donus yolu yok.")
            return
        print_results(base, amount, results)
        return

    # Canli izleme
    while True:
        try:
            results = evaluate_all_pairs(base, fee, verbose=True)
            if not results:
                print(f"{base} icin uygun parite bulunamadi veya USDT'ye donus yolu yok.")
            else:
                # Konsolu temizle (Windows/Unix)
                os.system("cls" if os.name == "nt" else "clear")
                ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                print(f"Canli mod - {ts} - Yenileme: {args.interval}s\n")
                print_results(base, amount, results)
        except Exception as exc:
            print(f"Hata: {exc}")
        time.sleep(max(1.0, args.interval))


if __name__ == "__main__":
    main()
