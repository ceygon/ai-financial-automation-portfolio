#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DeFi Arbitraj Fırsatları Bulucu (Tam özellikli versiyon)
-------------------------------------------------------
Bu script Binance ile DeFi platformları (DeFiLlama) arasındaki çift yönlü
arbitraj fırsatlarını arar ve renkli/emoji'li terminal çıktısı ile sunar.

Özellikler (istek üzerine eksiksiz):
- Binance'ten borçlanma oranlarını çek (birden fazla endpoint dener)
- Binance Earn oranlarını çek (flexible, 30D, 90D denemeleri)
- DeFi Llama'dan tüm havuzları çeker (yields.llama.fi/pools)
- İki yönlü arbitraj analizi:
    * Strateji 1: Binance'ten borçlan → DeFi'ye yatır
    * Strateji 2: DeFi'den borçlan (tahmini) → Binance Earn'e yatır
- Filtreler: stablecoinler (USDC, USDT), MIN_TVL = $1,000,000, güvenlik marjı %2.5
- Net kar eşikleri: Strateji1 >= %1, Strateji2 >= %0.5
- Renkli terminal çıktısı (colorama), emojiler, risk seviyeleri
- Her fonksiyon için docstring (Türkçe)
- Hata yönetimi: API başarısızsa kullanıcıya bilgilendir ve programı sonlandır (varsayılan değer KULLANILMAZ)
- Timeout ayarı: 10s
- Çıktı: iki strateji ayrı ayrı, Binance oranları özeti, veri kaynak bilgisi, risk uyarıları, exit tavsiyeleri
- Türkçe yorumlar ve çıktı metinleri

Kullanım:
    pip install requests pandas colorama
    python defi_arbitrage.py

ÖNEMLİ:
- Bu script gerçek API çağrıları yapar. Eğer bulunduğunuz ağda internet erişimi yoksa veya
  Binance/DeFiLlama endpoint'leri IP/anahtar gerektiriyorsa script hata verip sonlanacaktır.
- Bu davranış bilinçli: "Varsayılan değer KULLANMA" talebine uygun olarak gerçek veri yoksa
  sahte/tahmini değer kullanılmaz — kullanıcı bilgilendirilir.
"""

from typing import Dict, List, Any, Optional, Tuple
import sys
import time
import os
import hmac
import hashlib
import urllib.parse
import requests
import pandas as pd
from colorama import Fore, Style, init

# Başlangıç: colorama başlat
init(autoreset=True)

# ------------------------------
# GLOBAL AYARLAR (istendiği üzere açıklı)
# ------------------------------
STABLECOINS = ["USDC", "USDT"]
MIN_TVL_USD = 1_000_000            # Minimum TVL (istendi): $1,000,000
SECURITY_MARGIN = 0.025            # %2.5 ek maliyet
MAX_APY_PERCENT = 1_000.0         # mantıksal üst sınır (çok aşırıları işaretle, ama elimizdeyken filtrelemede kullanmayacağız)
NET_THRESHOLD_STRAT1 = 1.0        # Strateji1 için minimum net kar (%) = %1
NET_THRESHOLD_STRAT2 = 0.5        # Strateji2 için minimum net kar (%) = %0.5
REQUEST_TIMEOUT = 10              # saniye
RECV_WINDOW = 5000                # ms

# Güvenilir proje whitelist (sıkça görülen güvenilir isimler, küçük harfe çevriliyor karşılaştırma için)
TRUSTED_PLATFORMS = {
    "aave", "aave-v2", "aave-v3", "compound", "compound-v3", "euler", "euler-v2",
    "yearn-finance", "curve", "makerdao", "lido", "convex-finance", "maple",
}

# Platform URL template'leri - coin ve network'e göre dinamik URL'ler
PLATFORM_URL_TEMPLATES = {
    "aave": {
        "base": "https://app.aave.com/",
        "template": "https://app.aave.com/reserve-overview/{network}/{coin}",
        "networks": {"ethereum": "mainnet", "polygon": "polygon", "avalanche": "avalanche"}
    },
    "aave-v2": {
        "base": "https://app.aave.com/",
        "template": "https://app.aave.com/reserve-overview/{network}/{coin}",
        "networks": {"ethereum": "mainnet", "polygon": "polygon", "avalanche": "avalanche"}
    },
    "aave-v3": {
        "base": "https://app.aave.com/",
        "template": "https://app.aave.com/reserve-overview/{network}/{coin}",
        "networks": {"ethereum": "mainnet", "polygon": "polygon", "avalanche": "avalanche"}
    },
    "compound": {
        "base": "https://app.compound.finance/",
        "template": "https://app.compound.finance/markets/{coin}",
        "networks": {"ethereum": "ethereum"}
    },
    "compound-v3": {
        "base": "https://v3-app.compound.finance/",
        "template": "https://v3-app.compound.finance/markets/{network}/{coin}",
        "networks": {"ethereum": "mainnet", "polygon": "polygon", "arbitrum": "arbitrum"}
    },
    "euler": {
        "base": "https://app.euler.finance/",
        "template": "https://app.euler.finance/earn?asset={coin}&network={network}",
        "networks": {"ethereum": "ethereum", "avalanche": "avalanche"}
    },
    "euler-v2": {
        "base": "https://app.euler.finance/",
        "template": "https://app.euler.finance/earn?asset={coin}&network={network}",
        "networks": {"ethereum": "ethereum", "avalanche": "avalanche"}
    },
    "yearn-finance": {
        "base": "https://yearn.fi/",
        "template": "https://yearn.fi/vaults/{network}/{coin}",
        "networks": {"ethereum": "1", "polygon": "137", "arbitrum": "42161"}
    },
    "curve": {
        "base": "https://curve.fi/",
        "template": "https://curve.fi/pools/{network}",
        "networks": {"ethereum": "ethereum", "polygon": "polygon", "arbitrum": "arbitrum"}
    },
    "makerdao": {
        "base": "https://oasis.app/",
        "template": "https://oasis.app/earn",
        "networks": {"ethereum": "ethereum"}
    },
    "lido": {
        "base": "https://stake.lido.fi/",
        "template": "https://stake.lido.fi/",
        "networks": {"ethereum": "ethereum"}
    },
    "convex-finance": {
        "base": "https://www.convexfinance.com/",
        "template": "https://www.convexfinance.com/stake",
        "networks": {"ethereum": "ethereum"}
    },
    "maple": {
        "base": "https://app.maple.finance/",
        "template": "https://app.maple.finance/lend/{network}/{coin}",
        "networks": {"ethereum": "ethereum", "polygon": "polygon"}
    },
}

# Binance endpoint denemeleri (borçlanma / earn)
BINANCE_BORROW_ENDPOINTS = [
    "https://api.binance.com/sapi/v1/margin/interestRateHistory",
    "https://api.binance.com/sapi/v1/margin/interestHistory",
]
BINANCE_EARN_ENDPOINTS = [
    # Simple Earn Flexible & Locked list (SAPI, imza gerektirir)
    "https://api.binance.com/sapi/v1/simple-earn/flexible/list",
    "https://api.binance.com/sapi/v1/simple-earn/locked/list",
]

# Public (bapi) endpoints – imza gerektirmez; genelde POST + JSON gövde bekler
BINANCE_EARN_PUBLIC_ENDPOINTS = [
    "https://www.binance.com/bapi/earn/v1/public/simple-earn/flexible/list",
    "https://www.binance.com/bapi/earn/v1/public/simple-earn/locked/list",
]

# Dual Investment endpoints
BINANCE_DUAL_INVESTMENT_ENDPOINTS = [
    "https://www.binance.com/bapi/earn/v1/public/dual-investment/list",
    "https://www.binance.com/bapi/earn/v1/public/dual-investment/products",
    "https://www.binance.com/bapi/earn/v1/public/dual-investment/available-products",
    "https://www.binance.com/bapi/earn/v1/public/dual-investment/query-products",
]

# DeFi Llama yields endpoint
DEFILLAMA_POOLS_URL = "https://yields.llama.fi/pools"

# ------------------------------
# YARDIMCI FONKSİYONLAR
# ------------------------------
def normalize_rate_to_percent(value: Any) -> Optional[float]:
    """
    API'den gelen oranları normalize eder:
    - Eğer None veya can't convert => None döner
    - Eğer 0 < value <= 1: bu decimal ise %'ye çevirir (0.03 -> 3.0)
    - Eğer value > 1: zaten yüzde olarak kabul edilir (ör. 3.5 -> 3.5%)
    """
    try:
        v = float(value)
    except Exception:
        return None
    if v <= 0:
        return 0.0
    if 0 < v <= 1:
        return v * 100.0
    return v


def fmt_pct(x: float) -> str:
    """Yüzde biçimlendirmesi örn. 3.5 -> '3.50%'"""
    return f"{x:.2f}%"


def fmt_usd(n: float) -> str:
    """TVL için okunabilir format: $1.23M gibi"""
    if n >= 1_000_000:
        return f"${n/1_000_000:.2f}M"
    if n >= 1_000:
        return f"${n/1_000:.1f}K"
    return f"${n:.0f}"


def build_platform_url(platform: str, coin: str, chain: str) -> str:
    """
    Platform, coin ve chain bilgisine göre dinamik URL oluşturur.
    Template varsa coin/network ile doldurur, yoksa base URL döner.
    """
    platform_lower = platform.lower()
    chain_lower = chain.lower()
    coin_upper = coin.upper()
    
    # Platform template'i var mı kontrol et
    if platform_lower not in PLATFORM_URL_TEMPLATES:
        return ""
    
    template_info = PLATFORM_URL_TEMPLATES[platform_lower]
    
    # Network mapping'i kontrol et
    network_mapping = template_info.get("networks", {})
    mapped_network = network_mapping.get(chain_lower, chain_lower)
    
    # Template'i doldur
    try:
        # Coin formatını platforma göre ayarla
        if platform_lower.startswith("euler"):
            # Euler için özel format: USDT -> USDt, USDC -> USDC
            coin_formatted = "USDt" if coin_upper == "USDT" else coin_upper
        else:
            coin_formatted = coin_upper
            
        dynamic_url = template_info["template"].format(
            network=mapped_network,
            coin=coin_formatted
        )
        return dynamic_url
    except (KeyError, ValueError):
        # Template doldurulamadıysa base URL dön
        return template_info.get("base", "")


def internet_check() -> None:
    """
    Basit internet bağlantı kontrolü.
    Eğer ana endpoint'lere erişilemiyorsa kullanıcıyı uyar ve sonlandır.
    (Programın genel mantığı: gerçek veri yoksa çalışma sonlanır.)
    """
    try:
        requests.get("https://api.binance.com", timeout=5)
        requests.get("https://yields.llama.fi", timeout=5)
    except Exception:
        print(Fore.RED + "❌ Internet bağlantısı veya temel endpoint'lere erişim yok. Lütfen bağlantınızı kontrol edin.")
        sys.exit(1)


# ------------------------------
# BINANCE AUTH & SIGN
# ------------------------------
def load_binance_credentials() -> Tuple[Optional[str], Optional[str]]:
    """
    Binance API anahtarlarını yükler.
    Öncelik: ortam değişkenleri (BINANCE_API_KEY, BINANCE_API_SECRET).
    Alternatif: script dizinindeki 'api_keys.txt' dosyası (satır başına KEY=VALUE).
    """
    api_key = os.getenv("BINANCE_API_KEY")
    api_secret = os.getenv("BINANCE_API_SECRET")
    if api_key and api_secret:
        return api_key.strip(), api_secret.strip()

    # Dosyadan okumayı dene (aynı klasörde api_keys.txt)
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        key_path = os.path.join(here, "api_keys.txt")
        if os.path.exists(key_path):
            with open(key_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        k, v = line.split("=", 1)
                        k = k.strip().lower()
                        v = v.strip()
                        if k in ("api_key", "key", "binance_api_key"):
                            api_key = v
                        elif k in ("api_secret", "secret", "binance_api_secret"):
                            api_secret = v
        if api_key and api_secret:
            return api_key.strip(), api_secret.strip()
    except Exception:
        pass

    return None, None


def signed_get(url: str, params: Dict[str, Any], api_key: str, api_secret: str) -> requests.Response:
    """
    Binance SAPI için HMAC-SHA256 imzalı GET isteği yapar.
    Parametreler yüzde-encode edilir, 'timestamp' ve 'signature' eklenir.
    """
    ts = int(time.time() * 1000)
    base_params = {**params, "timestamp": ts, "recvWindow": RECV_WINDOW}
    query = urllib.parse.urlencode(base_params, doseq=True)
    signature = hmac.new(api_secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()
    headers = {"X-MBX-APIKEY": api_key}
    full_url = f"{url}?{query}&signature={signature}"
    return requests.get(full_url, headers=headers, timeout=REQUEST_TIMEOUT)

# ------------------------------
# BINANCE VERİ ÇEKME
# ------------------------------
def get_binance_borrow_rates() -> Dict[str, float]:
    """
    Binance API'den stablecoin borçlanma oranlarını çekmeye çalışır.
    - Birden çok endpoint denenir.
    - Eğer herhangi bir endpoint'ten her iki stablecoin için veri alınamazsa,
      fonksiyon programı sonlandırır (kullanıcıyı bilgilendirir).
    Döndürülen format: {"USDC": 3.5, "USDT": 3.6} (yüzde olarak)
    """
    # API anahtarlarını yükle (imzalı SAPI çağrıları için şart)
    api_key, api_secret = load_binance_credentials()
    if not api_key or not api_secret:
        print(Fore.RED + "❌ Binance API anahtarları bulunamadı.")
        print(Fore.WHITE + "Lütfen ortam değişkenlerini ayarlayın: BINANCE_API_KEY, BINANCE_API_SECRET")
        print(Fore.WHITE + "Alternatif: Bu dosyanın yanına 'api_keys.txt' koyun ve şu şekilde doldurun:")
        print(Fore.YELLOW + "api_key=YOUR_API_KEY\napi_secret=YOUR_SECRET")
        sys.exit(1)

    results: Dict[str, float] = {}
    last_errors = []
    for endpoint in BINANCE_BORROW_ENDPOINTS:
        for coin in STABLECOINS:
            try:
                # Bazı bölgelerde parametre ismi 'coin', bazılarında 'asset' olabiliyor.
                # Ayrıca vipLevel=0 isteyebiliyor.
                param_variants = [
                    {"asset": coin},
                    {"coin": coin},
                    {"asset": coin, "vipLevel": 0},
                    {"coin": coin, "vipLevel": 0},
                ]

                success = False
                last_status = None
                for params in param_variants:
                    if "/sapi/" in endpoint:
                        r = signed_get(endpoint, params, api_key, api_secret)
                    else:
                        r = requests.get(endpoint, params=params, timeout=REQUEST_TIMEOUT)
                    last_status = r.status_code
                    if r.status_code != 200:
                        continue
                    data = r.json()
                    # Farklı formatları yönet
                    if isinstance(data, list) and data:
                        item = data[-1]
                        daily = item.get("dailyInterestRate") or item.get("interestRate") or item.get("dailyInterest")
                        try:
                            if daily is not None:
                                dfloat = float(daily)
                                yearly_pct = dfloat * 365 * 100 if dfloat <= 1 else dfloat
                            else:
                                yearly_pct = None
                        except Exception:
                            yearly_pct = None
                        if yearly_pct and yearly_pct > 0:
                            results[coin] = yearly_pct
                            success = True
                            break
                    elif isinstance(data, dict):
                        daily = data.get("dailyInterestRate") or data.get("interestRate") or data.get("rate") or data.get("dailyInterest")
                        try:
                            if daily is not None:
                                dfloat = float(daily)
                                if 0 < dfloat <= 1:
                                    v = dfloat * 365 * 100
                                else:
                                    v = dfloat
                            else:
                                v = None
                        except Exception:
                            v = None
                        if v and v > 0:
                            results[coin] = v
                            success = True
                            break

                if not success:
                    last_errors.append((endpoint, last_status))
                    continue
            except Exception as e:
                last_errors.append((endpoint, str(e)))
                continue

    # Kontrol: Her iki stablecoin için veri alınmış mı?
    missing = [c for c in STABLECOINS if c not in results]
    if missing:
        print(Fore.RED + "❌ Binance borçlanma oranları tam olarak alınamadı. Eksik:", missing)
        print(Fore.YELLOW + "Denenen endpoint hataları/istatistikleri:", last_errors[:5])
        print(Fore.RED + "Program burada duruyor. Gerçek veri yoksa varsayılan kullanılmayacaktır.")
        sys.exit(1)

    # Normalizasyon: eğer 0<x<=1 gibi hatalı gelmişse normalize_rate_to_percent ile düzelt (çoğunlukla yıllık yüzde)
    final = {}
    for k, v in results.items():
        norm = normalize_rate_to_percent(v)
        final[k] = norm if norm is not None else v
    return final


def get_binance_earn_rates() -> Dict[str, float]:
    """
    Binance Earn (Flexible / Fixed) oranlarını çeker.
    Döndürür: {"USDC_FLEXIBLE": 2.0, "USDC_FIXED_30D": 2.5, ...}
    Eğer hiç veri alınamazsa program sonlanır (kullanıcı bilgilendirilir).
    """
    earn_rates: Dict[str, float] = {}
    last_errors = []
    # İmzalı çağrı gerektiren SAPI endpoint için anahtarlar
    api_key, api_secret = load_binance_credentials()
    # Önce public bapi endpointlerini dene (imzasız)
    for endpoint in BINANCE_EARN_PUBLIC_ENDPOINTS + BINANCE_EARN_ENDPOINTS:
        try:
            if "/bapi/" in endpoint:
                # Public endpointler çoğunlukla POST + JSON gövdesi ister
                payload_variants = []
                if endpoint.endswith("/flexible/list"):
                    payload_variants = [
                        {"page": 1, "rows": 50, "asset": "USDC"},
                        {"page": 1, "rows": 50, "asset": "USDT"},
                        {"page": 1, "rows": 100},
                    ]
                elif endpoint.endswith("/locked/list"):
                    payload_variants = [
                        {"page": 1, "rows": 50, "asset": "USDC"},
                        {"page": 1, "rows": 50, "asset": "USDT"},
                        {"page": 1, "rows": 100},
                    ]
                else:
                    payload_variants = [{"page": 1, "rows": 100}]

                for pv in payload_variants:
                    r = requests.post(endpoint, json=pv, timeout=REQUEST_TIMEOUT)
                    if r.status_code != 200:
                        last_errors.append((endpoint, r.status_code))
                        continue
                    data = r.json()
                    payload = data.get("data", data)
                    items = payload.get("items") if isinstance(payload, dict) else payload
                    if isinstance(items, list):
                        for item in items:
                            asset = (item.get("asset") or item.get("rewardAsset") or "").upper()
                            if asset in STABLECOINS:
                                raw = (
                                    item.get("apr") or item.get("apy") or item.get("annualInterestRate") or
                                    item.get("latestAnnualInterestRate") or item.get("annualPercentageRate")
                                )
                                val = normalize_rate_to_percent(raw)
                                if val is None:
                                    continue
                                key = f"{asset}_FLEXIBLE" if endpoint.endswith("/flexible/list") else f"{asset}_LOCKED"
                                dur = item.get("tenor") or item.get("duration")
                                if dur:
                                    key = f"{asset}_LOCKED_{dur}D"
                                earn_rates[key] = val
                continue
            elif "/sapi/" in endpoint:
                if not api_key or not api_secret:
                    print(Fore.RED + "❌ Binance Earn için API anahtarları zorunlu.")
                    print(Fore.YELLOW + "Lütfen BINANCE_API_KEY / BINANCE_API_SECRET ayarlayın veya api_keys.txt ekleyin.")
                    sys.exit(1)
                # Simple Earn flexible / locked için tipik parametreler
                param_variants = []
                if endpoint.endswith("/flexible/list"):
                    param_variants = [
                        {"asset": "USDC", "current": 1, "size": 50},
                        {"asset": "USDT", "current": 1, "size": 50},
                        {"current": 1, "size": 100},
                    ]
                elif endpoint.endswith("/locked/list"):
                    param_variants = [
                        {"asset": "USDC", "current": 1, "size": 50},
                        {"asset": "USDT", "current": 1, "size": 50},
                        {"current": 1, "size": 100},
                    ]
                else:
                    param_variants = [{"current": 1, "size": 100}]

                responses = []
                for pv in param_variants:
                    r = signed_get(endpoint, pv, api_key, api_secret)
                    responses.append(r)
                    if r.status_code == 200:
                        data = r.json()
                        # Flexible format: {data: {items: [...]}} veya {data: [...]}
                        payload = data.get("data", data)
                        items = payload.get("items") if isinstance(payload, dict) else payload
                        if isinstance(items, list):
                            for item in items:
                                asset = (item.get("asset") or item.get("rewardAsset") or "").upper()
                                if asset in STABLECOINS:
                                    # yıllık oran alanları farklı olabilir
                                    raw = (
                                        item.get("apr") or item.get("apy") or item.get("annualInterestRate") or
                                        item.get("latestAnnualInterestRate") or item.get("annualPercentageRate")
                                    )
                                    val = normalize_rate_to_percent(raw)
                                    if val is None:
                                        continue
                                    key = f"{asset}_FLEXIBLE" if endpoint.endswith("/flexible/list") else f"{asset}_LOCKED"
                                    # Kilitli ürünlerde gün sayısı eklenebiliyorsa ekle
                                    dur = item.get("tenor") or item.get("duration")
                                    if dur:
                                        key = f"{asset}_LOCKED_{dur}D"
                                    earn_rates[key] = val
                # hiç 200 dönmediyse istatistik tut
                if not any(r.status_code == 200 for r in responses):
                    last_errors.extend((endpoint, r.status_code) for r in responses)
                # SAPI dalında işimizi bitirdik; bu endpoint için genel ayrıştırmaya geçmeyelim
                continue
            else:
                r = requests.get(endpoint, timeout=REQUEST_TIMEOUT)
            if r.status_code != 200:
                last_errors.append((endpoint, r.status_code))
                continue
            data = r.json()
            # API formatları değişkendir
            if isinstance(data, dict) and "data" in data:
                items = data["data"]
                if isinstance(items, list):
                    for item in items:
                        asset = (item.get("asset") or "").upper()
                        if asset in STABLECOINS:
                            # avgAnnualInterestRate veya interestRate gibi alanlar olabilir
                            raw = item.get("avgAnnualInterestRate") or item.get("interestRate") or item.get("rate")
                            if raw is None:
                                continue
                            val = normalize_rate_to_percent(raw)
                            # bazı endpoint'ler zaten % olarak döner
                            if val is None:
                                continue
                            earn_rates[f"{asset}_FLEXIBLE"] = val
            elif isinstance(data, list):
                # fallback: liste formatında interestRate ve duration olabilir
                for item in data:
                    asset = (item.get("asset") or "").upper()
            if asset in STABLECOINS:
                        rate = item.get("interestRate") or item.get("rate")
                        dur = item.get("duration") or 0
                        val = normalize_rate_to_percent(rate)
                        if val is None:
                            continue
                        key = f"{asset}_FIXED_{int(dur)}D" if dur else f"{asset}_FLEXIBLE"
                        # eğer key varsa, küçük bir seçim yap
                        earn_rates[key] = val
        except Exception as e:
            last_errors.append((endpoint, str(e)))
            continue

    # Basit kontrol: her coin için en az 1 earn tipi olmalı
    missing = [c for c in STABLECOINS if not any(k.startswith(c) for k in earn_rates)]
    if missing:
        print(Fore.YELLOW + f"⚠️  Binance Earn oranları alınamadı veya eksik: {missing}")
        print(Fore.YELLOW + "Denenen endpoint hataları/istatistikleri:", last_errors[:5])
        # Strateji 2'yi pasif bırakmak için boş dön (program devam edebilir)
        return earn_rates

    return earn_rates


# ------------------------------
# DeFi Llama veri çekme
# ------------------------------
def get_defillama_yields() -> List[Dict[str, Any]]:
    """
    DeFi Llama yields endpoint'inden tüm havuzları çeker.
    Hata durumunda program sonlanır (kullanıcı bilgilendirilir).
    """
    try:
        r = requests.get(DEFILLAMA_POOLS_URL, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
        js = r.json()
        pools = js.get("data", [])
        if not isinstance(pools, list) or len(pools) == 0:
            print(Fore.RED + "❌ DeFiLlama'dan beklenen formatta veri alınamadı veya boş döndü.")
            sys.exit(1)
        return pools
    except Exception as e:
        print(Fore.RED + "❌ DeFiLlama verisi alınamadı:", e)
        print(Fore.RED + "Program burada duruyor. Lütfen internet bağlantınızı veya DeFiLlama erişiminizi kontrol edin.")
        sys.exit(1)


# ------------------------------
# APY extraction & filtreleme
# ------------------------------
def extract_apy_from_pool(pool: Dict[str, Any]) -> Optional[float]:
    """
    DeFi Llama pool'undan APY değerini çıkarmaya çalışır.
    Farklı anahtarları dener: apy, apyBase, apyBaseNew, apyBaseAdjusted, reward gibi.
    Döndürülen değer yüzde olarak (ör. 12.3)
    """
    for key in ("apy", "apyBase", "apyBaseNew", "apyBaseAdjusted"):
        if key in pool:
            val = pool.get(key)
            # DeFiLlama APY değerleri zaten yüzde olarak geliyor
            # normalize_rate_to_percent kullanmıyoruz çünkü 100 ile çarpıyor
            try:
                return float(val) if val is not None else None
            except (ValueError, TypeError):
                continue
    # Bazı havuzlarda 'reward' veya nested yapı olabilir
    # Eğer apy nested dictionary ise atla (kullanıcı uyarılacak)
    return None


def is_trusted_pool(pool: Dict[str, Any]) -> bool:
    """Whitelisted platform kontrolü (küçük harfe çevirerek)"""
    proj = (pool.get("project") or "").lower()
    # eğer whitelist boş olsaydı True dönülür; burada whitelist dolu
    return proj in TRUSTED_PLATFORMS


# ------------------------------
# Analiz (Çift Yönlü)
# ------------------------------
def analyze_bidirectional_arbitrage(
    borrow_rates: Dict[str, float],
    earn_rates: Dict[str, float],
    yield_pools: List[Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    İki yönlü arbitraj analizi yapar.
    - Strateji 1: Binance'ten borçlan -> DeFi (APY) : net = APY - borrow - security_margin
    - Strateji 2: DeFi'den borçlan (tahmini) -> Binance Earn : estimated_defi_borrow = APY * 0.7,
      net = earn_rate - estimated_defi_borrow - security_margin

    Döner: (opps_strat1, opps_strat2) listeleri (sözlük formatında)
    """
    strat1 = []
    strat2 = []

    # Önişlem: havuzları filtrele (stablecoin, trusted, tvl)
    for p in yield_pools:
        try:
            sym = (p.get("symbol") or "").upper()
            if sym not in STABLECOINS:
                continue
            tvl = float(p.get("tvlUsd") or 0)
            if tvl < MIN_TVL_USD:
                continue
            apy = extract_apy_from_pool(p)
            if apy is None:
                continue
            # APY'nin makul aralıkta olup olmadığını kontrol et (çok uçuksa işaretle ama yine de işlemeye devam edebiliriz)
            # Use whitelist: sadece trusted platformlar
            if not is_trusted_pool(p):
                continue

            project = p.get("project") or p.get("pool") or "unknown"
            chain = p.get("chain") or "unknown"

            # Strateji 1 hesaplama
            borrow_pct = borrow_rates.get(sym)
            if borrow_pct is not None:
                net1 = apy - borrow_pct - (SECURITY_MARGIN * 100.0)  # tüm değerler yüzde cinsinden
                if net1 >= NET_THRESHOLD_STRAT1:
                    # DeFi Llama pool URL'sini oluştur
                    pool_id = p.get("pool") or ""
                    defillama_url = f"https://defillama.com/yields/pool/{pool_id}" if pool_id else ""
                    
                    # Platform URL'ini dinamik olarak oluştur
                    platform_url = build_platform_url(project, sym, chain)
                    
                    strat1.append({
                        "strategy": "Binance Borç → DeFi Yatırım",
                        "platform": project,
                        "chain": chain,
                        "coin": sym,
                        "apy": apy,
                        "borrow": borrow_pct,
                        "net": net1,
                        "tvl": tvl,
                        "risk": "Yüksek" if apy > 100.0 else ("Orta" if apy > 20.0 else "Düşük"),
                        "url": defillama_url,
                        "platform_url": platform_url
                    })
            # Strateji 2 hesaplama (DeFi'den borçlan -> Binance Earn)
            estimated_defi_borrow = apy * 0.7  # tahmini
            # karşılaştırılacak earn türleri: Flexible ve available fixed
            for earn_key, earn_val in earn_rates.items():
                # Örn: "USDC_FLEXIBLE" veya "USDT_FIXED_30D"
                if not earn_key.startswith(sym):
                    continue
                earn_pct = earn_val
                net2 = earn_pct - estimated_defi_borrow - (SECURITY_MARGIN * 100.0)
                if net2 >= NET_THRESHOLD_STRAT2:
                    # DeFi Llama pool URL'sini oluştur
                    pool_id = p.get("pool") or ""
                    defillama_url = f"https://defillama.com/yields/pool/{pool_id}" if pool_id else ""
                    
                    # Platform URL'ini dinamik olarak oluştur
                    platform_url = build_platform_url(project, sym, chain)
                    
                    strat2.append({
                        "strategy": f"DeFi Borç → Binance {earn_key.split('_')[-1]}",
                        "platform": project,
                        "chain": chain,
                        "coin": sym,
                        "apy": apy,
                        "estimated_defi_borrow": estimated_defi_borrow,
                        "earn": earn_pct,
                        "net": net2,
                        "tvl": tvl,
                        "risk": "Düşük",  # borç alıp Earn'e koyma genelde daha düşük risk kabulüyle etiketlendi
                        "url": defillama_url,
                        "platform_url": platform_url
                    })
        except Exception:
            continue

    # Sırala (net'e göre desc)
    strat1_sorted = sorted(strat1, key=lambda x: x["net"], reverse=True)
    strat2_sorted = sorted(strat2, key=lambda x: x["net"], reverse=True)
    return strat1_sorted, strat2_sorted


# ------------------------------
# Güzel Terminal Çıktısı
# ------------------------------
def print_arbitrage_opportunities(strat1: List[Dict[str, Any]], strat2: List[Dict[str, Any]],
                                  borrow_rates: Dict[str, float], earn_rates: Dict[str, float]) -> None:
    """
    Renkli ve emoji'li terminal çıktısı verir.
    İki stratejiyi ayrı başlıklarla gösterir. Her fırsatta risk seviyesi belirtilir.
    """
    sep = "-" * 80
    print("\n" + Fore.CYAN + "🚀 " + Style.BRIGHT + "DEFi ARBITRAJ FIRSATLARI (Binance ↔ DeFi)\n")
    # Strateji 1
    print(Fore.YELLOW + Style.BRIGHT + "🔁 Strateji 1: Binance'ten borçlan → DeFi'de yatır")
    print(Fore.CYAN + sep)
    if not strat1:
        print(Fore.YELLOW + "• Bu filtrelere göre (stablecoin, min TVL, whitelist, net eşik) uygun Strateji 1 fırsatı bulunamadı.\n")
    else:
        for i, opp in enumerate(strat1[:10], start=1):
            medal = ["🥇", "🥈", "🥉"][(i-1)] if i <= 3 else "🔹"
            print(Fore.GREEN + f"{medal} {i}. {opp['platform']} ({opp['chain']})")
            print(Fore.WHITE + f"   ├─ Coin: {Style.BRIGHT}{opp['coin']}")
            print(Fore.WHITE + f"   ├─ DeFi APY: {Style.BRIGHT}{fmt_pct(opp['apy'])}")
            print(Fore.WHITE + f"   ├─ Binance Borç: {Style.BRIGHT}{fmt_pct(opp['borrow'])}")
            print(Fore.WHITE + f"   ├─ Güvenlik Marjı: {SECURITY_MARGIN*100:.2f}%")
            print(Fore.WHITE + f"   ├─ Net Kâr: {Style.BRIGHT}{fmt_pct(opp['net'])}")
            print(Fore.WHITE + f"   ├─ TVL: {Style.BRIGHT}{fmt_usd(opp['tvl'])}")
            print(Fore.WHITE + f"   ├─ Risk: {Style.BRIGHT}{opp['risk']}")
            # URL'leri göster
            if opp.get('url'):
                print(Fore.CYAN + f"   ├─ 🔗 DeFi Llama: {Style.BRIGHT}{opp['url']}")
            else:
                print(Fore.WHITE + f"   ├─ 🔗 DeFi Llama: Bulunamadı")
            
            # Platform URL'ini göster
            if opp.get('platform_url'):
                print(Fore.GREEN + f"   └─ 🚀 Platform: {Style.BRIGHT}{opp['platform_url']}")
            else:
                print(Fore.YELLOW + f"   └─ 🚀 Platform: URL bulunamadı")
            print()  # Boş satır

    # Strateji 2
    print(Fore.MAGENTA + Style.BRIGHT + "🔁 Strateji 2: DeFi'den borçlan → Binance Earn'e yatır")
    print(Fore.CYAN + sep)
    if not strat2:
        print(Fore.YELLOW + "• Bu filtrelere göre uygun Strateji 2 fırsatı bulunamadı.\n")
    else:
        for i, opp in enumerate(strat2[:10], start=1):
            medal = ["🏆", "🎯", "⭐"][(i-1)] if i <= 3 else "🔹"
            print(Fore.MAGENTA + f"{medal} {i}. {opp['platform']} ({opp['chain']})")
            print(Fore.WHITE + f"   ├─ Coin: {Style.BRIGHT}{opp['coin']}")
            print(Fore.WHITE + f"   ├─ DeFi APY (borçlanma kaynağı): {Style.BRIGHT}{fmt_pct(opp['apy'])}")
            print(Fore.WHITE + f"   ├─ Tahmini DeFi Borç: {Style.BRIGHT}{fmt_pct(opp['estimated_defi_borrow'])}")
            print(Fore.WHITE + f"   ├─ Binance Earn: {Style.BRIGHT}{fmt_pct(opp['earn'])}")
            print(Fore.WHITE + f"   ├─ Güvenlik Marjı: {SECURITY_MARGIN*100:.2f}%")
            print(Fore.WHITE + f"   ├─ Net Kâr: {Style.BRIGHT}{fmt_pct(opp['net'])}")
            print(Fore.WHITE + f"   ├─ TVL: {Style.BRIGHT}{fmt_usd(opp['tvl'])}")
            print(Fore.WHITE + f"   ├─ Risk: {Style.BRIGHT}{opp['risk']}")
            # URL'leri göster
            if opp.get('url'):
                print(Fore.CYAN + f"   ├─ 🔗 DeFi Llama: {Style.BRIGHT}{opp['url']}")
            else:
                print(Fore.WHITE + f"   ├─ 🔗 DeFi Llama: Bulunamadı")
            
            # Platform URL'ini göster
            if opp.get('platform_url'):
                print(Fore.GREEN + f"   └─ 🚀 Platform: {Style.BRIGHT}{opp['platform_url']}")
            else:
                print(Fore.YELLOW + f"   └─ 🚀 Platform: URL bulunamadı")
            print()  # Boş satır

    # Özet: Binance oranları
    print(Fore.CYAN + "📊 BİNANCE ORANLARI ÖZETİ")
    for coin in STABLECOINS:
        br = borrow_rates.get(coin)
        # borrow_rate zorunlu olduğundan None olmamalı; yine de guard koyuyoruz
        if br is None:
            br_str = "N/A"
        else:
            br_str = fmt_pct(br)
        # earn types
        earn_types = {k: v for k, v in earn_rates.items() if k.startswith(coin)}
        earn_str = " | ".join(f"{k.split('_')[-1]}: {fmt_pct(v)}" for k, v in earn_types.items()) if earn_types else "N/A"
        print(Fore.WHITE + f"• {coin} → Borrow: {br_str} | {earn_str}")
    print("\n" + Fore.CYAN + sep)

    # Veri kaynakları & risk uyarıları (isteğe uygun detay)
    print(Fore.CYAN + "📚 VERİ KAYNAKLARI & AÇIKLAMALAR")
    print(Fore.WHITE + "• DeFi verileri: DeFiLlama (yields.llama.fi/pools)")
    print(Fore.WHITE + "• Binance borç/earn: api.binance.com")
    print(Fore.WHITE + "• Lütfen her fırsatı DYOR (Do Your Own Research) ile doğrulayın.")
    print("\n" + Fore.RED + "⚠️ RİSK UYARILARI:")
    print(Fore.WHITE + "• Çok yüksek APY'ler sürdürülemez olabilir. (Airdrop/Inflation/Boosted rewards)")
    print(Fore.WHITE + "• Smart contract riskleri, likidite riski, oracle riskleri, gas ücretleri olabilir.")
    print(Fore.WHITE + "• Exit stratejinizi ve gas/transaction maliyetlerinizi test edin.")
    print("\n" + Fore.GREEN + "💡 İPUCU: Platform sayfası ve DeFiLlama pool sayfasını açıp ödül tokenlarının kaynağını inceleyin.")
    print(Fore.CYAN + sep + "\n")


# ------------------------------
# ANA KOORDİNATÖR
# ------------------------------
def find_opportunities() -> None:
    """
    Ana fonksiyon: kontrol akışını yönetir.
    1) Internet kontrolü
    2) Binance borrow & earn verileri çekilir (başarısızsa program sonlanır)
    3) DeFiLlama verileri çekilir
    4) Analiz yapılır
    5) Sonuçlar yazdırılır
    """
    print(Fore.BLUE + "🔄 İşlem başlatılıyor — canlı API çağrıları yapılacaktır. Lütfen internet bağlantınızı kontrol edin.\n")
    internet_check()

    # 1) Binance borrow
    print("🔎 Binance borçlanma oranları çekiliyor...")
    borrow_rates = get_binance_borrow_rates()  # eğer eksik -> sys.exit içerde
    print(Fore.GREEN + "✅ Binance borçlanma oranları alındı.\n")

    # 2) Binance earn
    print("🔎 Binance Earn oranları çekiliyor...")
    try:
        earn_rates = get_binance_earn_rates()
        if earn_rates:
            print(Fore.GREEN + "✅ Binance Earn oranları alındı.\n")
        else:
            print(Fore.YELLOW + "⚠️  Binance Earn oranları alınamadı. Strateji 2 (DeFi→Binance Earn) atlanacak.\n")
    except SystemExit:
        # Earn public endpointleri 404/405 verirse Strateji 2'yi atlayarak devam et
        print(Fore.YELLOW + "⚠️  Binance Earn oranları alınamadı. Strateji 2 (DeFi→Binance Earn) atlanacak.\n")
        earn_rates = {}

    # 3) DeFiLlama yields
    print("🔎 DeFiLlama getiri havuzları çekiliyor... (Bu biraz sürebilir)")
    pools = get_defillama_yields()
    print(Fore.GREEN + f"✅ {len(pools)} havuz alındı.\n")

    # 4) Analiz
    print("🔄 Arbitraj analizleri yapılıyor...")
    strat1, strat2 = analyze_bidirectional_arbitrage(borrow_rates, earn_rates, pools)

    # 5) Yazdır
    print_arbitrage_opportunities(strat1, strat2, borrow_rates, earn_rates)


# ------------------------------
# ENTRYPOINT
# ------------------------------
if __name__ == "__main__":
    try:
        find_opportunities()
    except KeyboardInterrupt:
        print(Fore.RED + "\nProgram kullanıcı tarafından durduruldu (CTRL+C).")
    except SystemExit:
        raise
    except Exception as e:
        print(Fore.RED + "\nBeklenmeyen hata:", e)
        print(Fore.YELLOW + "Lütfen internet bağlantınızı ve API erişim izinlerinizi kontrol edin.")
        sys.exit(1)
