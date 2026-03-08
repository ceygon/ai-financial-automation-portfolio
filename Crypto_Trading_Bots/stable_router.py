#!/usr/bin/env python3
"""
Stable Router: USDE, USDC ve USDT arasında en iyi dönüşüm rotasını bulur.

Özellikler:
- Binance'ten gerçek zamanlı bookTicker (bid/ask) verisi çeker
- İşlem ücretini hesaba katar (varsayılan %0.1, BNB indirimi kullanıyorsanız düşürebilirsiniz)
- Doğrudan ve iki adımlı rotalar arasında en iyi sonucu önerir
- Kullanıcıdan başlangıç coin, hedef coin ve tutarı ister
"""

import requests
from typing import Dict, Optional, Tuple, List

BINANCE_API = "https://api.binance.com"

# Desteklenen sabit coinler
SUPPORTED = ["USDE", "USDC", "USDT"]

# Varsayılan komisyon oranı (spot): %0.1 → 0.001. BNB ile indirim varsa 0.00075 kullanın.
# Not: USDE içeren spot çiftlerde "0 fee taker promo" olabilir; bu durumda ilgili bacak için efektif komisyon 0.0 alınır.
DEFAULT_FEE = 0.001


def fetch_book_ticker() -> Dict[str, Dict[str, float]]:
    """Binance bookTicker'ı çekip {symbol: {bid, ask}} sözlüğü döndürür."""
    response = requests.get(f"{BINANCE_API}/api/v3/ticker/bookTicker", timeout=10)
    response.raise_for_status()
    data = response.json()
    prices: Dict[str, Dict[str, float]] = {}
    for item in data:
        try:
            symbol = item["symbol"].upper()
            bid = float(item["bidPrice"]) if item["bidPrice"] else 0.0
            ask = float(item["askPrice"]) if item["askPrice"] else 0.0
            if bid > 0 and ask > 0:
                prices[symbol] = {"bid": bid, "ask": ask}
        except Exception:
            continue
    return prices


def convert(amount: float, from_coin: str, to_coin: str, prices: Dict[str, Dict[str, float]], fee: float) -> Optional[float]:
    """from_coin → to_coin dönüşümünden sonra elde edilecek to_coin miktarını hesapla.

    Kurallar:
    - Eğer from_coin+to_coin çifti varsa (ör. USDCUSDT), elinizdeki from_coin'i SATIP to_coin alırsınız → bid kullanılır
      to_amount = amount * bid * (1 - fee)
    - Eğer to_coin+from_coin çifti varsa (ör. USDTUSDC), to_coin'i SATIN ALIRSINIZ, ödemeyi from_coin ile yaparsınız → ask kullanılır
      to_amount = amount / ask * (1 - fee)
    - Aksi halde None döner
    """
    if from_coin == to_coin:
        return amount

    # USDE içeren bacaklar için 0 fee promosyonu uygula
    effective_fee = 0.0 if (from_coin == "USDE" or to_coin == "USDE") else fee

    direct = f"{from_coin}{to_coin}"
    if direct in prices:
        bid = prices[direct]["bid"]
        return amount * bid * (1 - effective_fee)

    reverse = f"{to_coin}{from_coin}"
    if reverse in prices:
        ask = prices[reverse]["ask"]
        return amount / ask * (1 - effective_fee)

    return None


def best_route(amount: float, start: str, target: str, prices: Dict[str, Dict[str, float]], fee: float) -> Tuple[List[str], float]:
    """En iyi rotayı (start → ... → target) ve beklenen target miktarını bul."""
    # 1) Doğrudan
    best_path = [start, target]
    best_amount = convert(amount, start, target, prices, fee)

    # 2) İki adımlı: start → mid → target
    for mid in SUPPORTED:
        if mid in (start, target):
            continue
        first = convert(amount, start, mid, prices, fee)
        if first is None or first <= 0:
            continue
        second = convert(first, mid, target, prices, fee)
        if second is None or second <= 0:
            continue
        if best_amount is None or second > best_amount:
            best_amount = second
            best_path = [start, mid, target]

    if best_amount is None:
        raise RuntimeError("Uygun işlem çifti bulunamadı. İlgili spot pariteler listelenmemiş olabilir.")

    return best_path, best_amount


def prompt_choice(prompt: str, choices: List[str]) -> str:
    choices_upper = [c.upper() for c in choices]
    while True:
        val = input(f"{prompt} ({'/'.join(choices_upper)}): ").strip().upper()
        if val in choices_upper:
            return val
        print("Geçersiz seçim, tekrar deneyin.")


def compute_step(amount: float, from_coin: str, to_coin: str, prices: Dict[str, Dict[str, float]], fee: float) -> Optional[dict]:
    """Tek bir dönüşüm adımını ayrıntılarıyla hesapla ve açıklama üret.

    Dönen sözlük: {
      'from': str, 'to': str, 'side': 'bid'|'ask', 'price': float,
      'fee': float, 'amount_in': float, 'amount_out': float,
      'formula': str
    }
    """
    if from_coin == to_coin:
        return {
            'from': from_coin,
            'to': to_coin,
            'side': 'none',
            'price': 1.0,
            'fee': 0.0,
            'amount_in': amount,
            'amount_out': amount,
            'formula': f"{amount:.6f} {from_coin} (değişim yok)"
        }

    effective_fee = 0.0 if (from_coin == "USDE" or to_coin == "USDE") else fee

    direct = f"{from_coin}{to_coin}"
    if direct in prices:
        bid = prices[direct]['bid']
        out_amt = amount * bid * (1 - effective_fee)
        return {
            'from': from_coin,
            'to': to_coin,
            'side': 'bid',
            'price': bid,
            'fee': effective_fee,
            'amount_in': amount,
            'amount_out': out_amt,
            'formula': f"{amount:.6f} {from_coin} × bid({direct})={bid:.7f} × (1-fee={1-effective_fee:.6f}) = {out_amt:.6f} {to_coin}"
        }

    reverse = f"{to_coin}{from_coin}"
    if reverse in prices:
        ask = prices[reverse]['ask']
        out_amt = amount / ask * (1 - effective_fee)
        return {
            'from': from_coin,
            'to': to_coin,
            'side': 'ask',
            'price': ask,
            'fee': effective_fee,
            'amount_in': amount,
            'amount_out': out_amt,
            'formula': f"{amount:.6f} {from_coin} ÷ ask({reverse})={ask:.7f} × (1-fee={1-effective_fee:.6f}) = {out_amt:.6f} {to_coin}"
        }

    return None


def main():
    print("🚀 Stable Router (USDE ⇄ USDC ⇄ USDT)")
    print("Binance canlı fiyatlarıyla en iyi dönüşüm rotası")

    # Kullanıcı girişleri
    start = prompt_choice("Elinizde hangi stabil var?", SUPPORTED)
    target = prompt_choice("Hangi stabile geçmek istiyorsunuz?", SUPPORTED)
    while target == start:
        print("Hedef, başlangıçla aynı olamaz.")
        target = prompt_choice("Hangi stabile geçmek istiyorsunuz?", SUPPORTED)

    try:
        amount_str = input("Tutar (varsayılan 1000): ").strip()
        amount = float(amount_str) if amount_str else 1000.0
    except Exception:
        amount = 1000.0

    # Komisyon sabit
    fee = DEFAULT_FEE

    print("\n📡 Binance verileri alınıyor...")
    prices = fetch_book_ticker()
    available_pairs = [s for s in prices.keys() if any(s.startswith(x) for x in SUPPORTED) and any(s.endswith(y) for y in SUPPORTED)]
    print(f"Bulunan stable çiftleri: {', '.join(sorted(available_pairs)) if available_pairs else 'Yok'}")

    # Seçilen hedef için en iyi rotayı bul
    path, final_amt = best_route(amount, start, target, prices, fee)
    start_equiv = convert(final_amt, target, start, prices, fee)
    pnl_usd = (start_equiv - amount) if start_equiv is not None else None

    print("\n🧭 Önerilen Rota:")
    if len(path) == 2:
        print(f"- Doğrudan geçiş: {path[0]} → {path[1]}")
    else:
        print(f"- Önce {path[0]} → {path[1]}, sonra {path[1]} → {path[2]}")

    print("\n📊 Beklenen Sonuç:")
    print(f"- Başlangıç: {amount:.6f} {start}")
    print(f"- Hedefte oluşacak miktar: {final_amt:.6f} {target} (komisyon dahil)")
    if start_equiv is not None:
        print(f"- Başlangıç eşdeğeri: {start_equiv:.6f} {start}")
    if pnl_usd is not None:
        sign = "+" if pnl_usd >= 0 else ""
        print(f"- Kar/Zarar (USD): {sign}{pnl_usd:.6f} USD")

    # Ters hesaplama notu
    if final_amt > 0 and amount > 0:
        effective_rate = final_amt / amount
        round_target_amount = 100000.0
        required_start_amount = round_target_amount / effective_rate
        print(f"\n💡 Bilgi: {round_target_amount:,.0f} {target} almak için yaklaşık {required_start_amount:,.2f} {start} gerekir.")

    # Adım adım hesap detayları
    print("\n🧮 Adım Adım Hesap:")
    running = amount
    for i in range(len(path) - 1):
        step = compute_step(running, path[i], path[i+1], prices, fee)
        if not step:
            print(f"  {path[i]} → {path[i+1]}: çift yok")
            break
        print(f"  {i+1}. {step['formula']}  [fee={step['fee']:.6f}, side={step['side']}, price={step['price']:.7f}]")
        running = step['amount_out']

    # İlgili pariteleri özetle
    def fmt_pair(a: str, b: str) -> str:
        direct = f"{a}{b}"
        reverse = f"{b}{a}"
        if direct in prices:
            return f"{direct} bid={prices[direct]['bid']:.8f} ask={prices[direct]['ask']:.8f}"
        if reverse in prices:
            return f"{reverse} bid={prices[reverse]['bid']:.8f} ask={prices[reverse]['ask']:.8f}"
        return "çift yok"

    print("\n🔎 İlgili Çiftler (rota):")
    if len(path) == 2:
        print("  - " + fmt_pair(path[0], path[1]))
    else:
        print("  - " + fmt_pair(path[0], path[1]))
        print("  - " + fmt_pair(path[1], path[2]))


if __name__ == "__main__":
    main()


