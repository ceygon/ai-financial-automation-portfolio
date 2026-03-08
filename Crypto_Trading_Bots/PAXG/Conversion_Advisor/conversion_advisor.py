import ccxt
import sys
from colorama import Fore, Style

# Kullanıcıdan elindeki varlığı al
print(Fore.YELLOW + "Elinizde hangi varlık var? (BTC, USDT, USDC, ETH, TRY, PAXG)" + Style.RESET_ALL)
user_asset = input("Varlık: ").strip().upper()

if user_asset not in ["BTC", "USDT", "USDC", "ETH", "TRY", "PAXG"]:
    print(Fore.RED + "Geçersiz varlık girdiniz!" + Style.RESET_ALL)
    sys.exit(1)

# Kullanıcıdan miktarı al
print(Fore.YELLOW + f"Elinizde ne kadar {user_asset} var?" + Style.RESET_ALL)
try:
    user_amount = float(input("Miktar: "))
    if user_amount <= 0:
        print(Fore.RED + "Miktar 0'dan büyük olmalıdır!" + Style.RESET_ALL)
        sys.exit(1)
except ValueError:
    print(Fore.RED + "Geçersiz miktar girdiniz!" + Style.RESET_ALL)
    sys.exit(1)

# Binance bağlantısı
try:
    binance = ccxt.binance({
        'enableRateLimit': True,
    })
except Exception as e:
    print(Fore.RED + f"Binance bağlantısı kurulamadı: {e}" + Style.RESET_ALL)
    sys.exit(1)

# Gerekli pariteler (sadece mevcut olanlar)
PAIRS = [
    "BTCUSDT", "BTCTRY", "USDTTRY", "PAXGBTC", "PAXGUSDT", "PAXGTRY",
    "ETHUSDT", "ETHTRY", "USDCUSDT", "BTCUSDC", "ETHUSDC"
]
prices = {}

# Fiyatları çek
print(Fore.CYAN + "Fiyatlar çekiliyor..." + Style.RESET_ALL)
for symbol in PAIRS:
    try:
        ticker = binance.fetch_ticker(symbol)
        prices[symbol] = ticker['last']
        print(f"{symbol}: {ticker['last']}")
    except Exception as e:
        print(Fore.YELLOW + f"{symbol} fiyatı çekilemedi: {e}" + Style.RESET_ALL)
        # Bu pariteyi atla, program devam etsin
        continue

# Komisyon oranları
maker_fee = 0.000750  # %0.0750 (Piyasa Yapıcı)
taker_fee = 0.001125  # %0.1125 (Piyasa Alıcı)
# Güvenli tarafta kalmak için taker komisyonunu kullanıyoruz (genellikle market emirleri)
standard_fee = taker_fee

# Dönüşüm fonksiyonu - tek adımda
def get_direct_amount(user_asset, target_asset, amount=1.0):
    if user_asset == target_asset:
        return amount, "Doğrudan"
    
    # TRY ile
    if user_asset == "TRY":
        if target_asset == "BTC" and "BTCTRY" in prices:
            return (amount / prices["BTCTRY"]) * (1 - standard_fee), "TRY → BTC"
        elif target_asset == "USDT" and "USDTTRY" in prices:
            return (amount / prices["USDTTRY"]) * (1 - standard_fee), "TRY → USDT"
        elif target_asset == "USDC" and "USDTTRY" in prices and "USDCUSDT" in prices:
            return (amount / prices["USDTTRY"]) * (1 - standard_fee), "TRY → USDT"
        elif target_asset == "ETH" and "ETHTRY" in prices:
            return (amount / prices["ETHTRY"]) * (1 - standard_fee), "TRY → ETH"
        elif target_asset == "PAXG" and "PAXGTRY" in prices:
            return (amount / prices["PAXGTRY"]) * (1 - standard_fee), "TRY → PAXG"
    
    # USDT ile
    if user_asset == "USDT":
        if target_asset == "BTC" and "BTCUSDT" in prices:
            return (amount / prices["BTCUSDT"]) * (1 - standard_fee), "USDT → BTC"
        elif target_asset == "TRY" and "USDTTRY" in prices:
            return (amount * prices["USDTTRY"]) * (1 - standard_fee), "USDT → TRY"
        elif target_asset == "USDC" and "USDCUSDT" in prices:
            return (amount / prices["USDCUSDT"]) * (1 - standard_fee), "USDT → USDC"
        elif target_asset == "ETH" and "ETHUSDT" in prices:
            return (amount / prices["ETHUSDT"]) * (1 - standard_fee), "USDT → ETH"
        elif target_asset == "PAXG" and "PAXGUSDT" in prices:
            return (amount / prices["PAXGUSDT"]) * (1 - standard_fee), "USDT → PAXG"
    
    # USDC ile
    if user_asset == "USDC":
        if target_asset == "BTC" and "BTCUSDC" in prices:
            return (amount / prices["BTCUSDC"]) * (1 - standard_fee), "USDC → BTC"
        elif target_asset == "USDT" and "USDCUSDT" in prices:
            return (amount * prices["USDCUSDT"]) * (1 - standard_fee), "USDC → USDT"
        elif target_asset == "TRY" and "USDCUSDT" in prices and "USDTTRY" in prices:
            return (amount * prices["USDCUSDT"]) * prices["USDTTRY"] * (1 - standard_fee), "USDC → USDT → TRY"
        elif target_asset == "ETH" and "ETHUSDC" in prices:
            return (amount / prices["ETHUSDC"]) * (1 - standard_fee), "USDC → ETH"
        elif target_asset == "PAXG" and "PAXGUSDT" in prices and "USDCUSDT" in prices:
            return (amount * prices["USDCUSDT"]) / prices["PAXGUSDT"] * (1 - standard_fee), "USDC → USDT → PAXG"
    
    # BTC ile
    if user_asset == "BTC":
        if target_asset == "USDT" and "BTCUSDT" in prices:
            return (amount * prices["BTCUSDT"]) * (1 - standard_fee), "BTC → USDT"
        elif target_asset == "USDC" and "BTCUSDC" in prices:
            return (amount * prices["BTCUSDC"]) * (1 - standard_fee), "BTC → USDC"
        elif target_asset == "TRY" and "BTCTRY" in prices:
            return (amount * prices["BTCTRY"]) * (1 - standard_fee), "BTC → TRY"
        elif target_asset == "ETH" and "BTCUSDT" in prices and "ETHUSDT" in prices:
            return (amount * prices["BTCUSDT"]) / prices["ETHUSDT"] * (1 - standard_fee), "BTC → USDT → ETH"
        elif target_asset == "PAXG" and "PAXGBTC" in prices:
            return (amount / prices["PAXGBTC"]) * (1 - standard_fee), "BTC → PAXG"
    
    # ETH ile
    if user_asset == "ETH":
        if target_asset == "USDT" and "ETHUSDT" in prices:
            return (amount * prices["ETHUSDT"]) * (1 - standard_fee), "ETH → USDT"
        elif target_asset == "USDC" and "ETHUSDC" in prices:
            return (amount * prices["ETHUSDC"]) * (1 - standard_fee), "ETH → USDC"
        elif target_asset == "TRY" and "ETHTRY" in prices:
            return (amount * prices["ETHTRY"]) * (1 - standard_fee), "ETH → TRY"
        elif target_asset == "BTC" and "ETHUSDT" in prices and "BTCUSDT" in prices:
            return (amount * prices["ETHUSDT"]) / prices["BTCUSDT"] * (1 - standard_fee), "ETH → USDT → BTC"
        elif target_asset == "PAXG" and "PAXGUSDT" in prices and "ETHUSDT" in prices:
            return (amount * prices["ETHUSDT"]) / prices["PAXGUSDT"] * (1 - standard_fee), "ETH → USDT → PAXG"
    
    # PAXG ile
    if user_asset == "PAXG":
        if target_asset == "BTC" and "PAXGBTC" in prices:
            return (amount * prices["PAXGBTC"]) * (1 - standard_fee), "PAXG → BTC"
        elif target_asset == "USDT" and "PAXGUSDT" in prices:
            return (amount * prices["PAXGUSDT"]) * (1 - standard_fee), "PAXG → USDT"
        elif target_asset == "USDC" and "PAXGUSDT" in prices and "USDCUSDT" in prices:
            return (amount * prices["PAXGUSDT"]) / prices["USDCUSDT"] * (1 - standard_fee), "PAXG → USDT → USDC"
        elif target_asset == "ETH" and "PAXGUSDT" in prices and "ETHUSDT" in prices:
            return (amount * prices["PAXGUSDT"]) / prices["ETHUSDT"] * (1 - standard_fee), "PAXG → USDT → ETH"
        elif target_asset == "TRY" and "PAXGTRY" in prices:
            return (amount * prices["PAXGTRY"]) * (1 - standard_fee), "PAXG → TRY"
    
    return 0, "Hesaplanamadı"

# Triangle arbitraj hesaplaması - ara varlık ile
def get_triangle_amount(user_asset, target_asset, amount=1.0):
    if user_asset == target_asset:
        return amount, "Doğrudan"
    
    best_amount = 0
    best_path = ""
    
    # Tüm ara varlıkları dene
    intermediate_assets = [x for x in ["BTC", "USDT", "USDC", "ETH", "TRY", "PAXG"] 
                          if x != user_asset and x != target_asset]
    
    for intermediate in intermediate_assets:
        try:
            # İlk adım: user_asset → intermediate
            first_step, first_path = get_direct_amount(user_asset, intermediate, amount)
            if first_step > 0:
                # İkinci adım: intermediate → target_asset
                second_step, second_path = get_direct_amount(intermediate, target_asset, first_step)
                if second_step > 0:
                    total_path = f"{user_asset} → {intermediate} → {target_asset}"
                    if second_step > best_amount:
                        best_amount = second_step
                        best_path = total_path
        except:
            continue
    
    return best_amount, best_path

# Tüm hedef varlıklar için hesaplama yap
available_targets = [x for x in ["BTC", "USDT", "USDC", "ETH", "TRY", "PAXG"] if x != user_asset]
all_results = {}

print(Fore.CYAN + f"\n{user_amount} {user_asset} ile tüm varlıklar için hesaplama yapılıyor..." + Style.RESET_ALL)
print("=" * 80)

# Her hedef varlık için hem doğrudan hem triangle hesaplama
for target in available_targets:
    direct_amount, direct_path = get_direct_amount(user_asset, target, user_amount)
    triangle_amount, triangle_path = get_triangle_amount(user_asset, target, user_amount)
    
    # En iyi yolu belirle
    if triangle_amount > direct_amount and triangle_amount > 0:
        best_amount = triangle_amount
        best_path = triangle_path
        method = "Triangle"
    elif direct_amount > 0:
        best_amount = direct_amount  
        best_path = direct_path
        method = "Doğrudan"
    else:
        best_amount = 0
        best_path = "Mevcut değil"
        method = "Yok"
    
    all_results[target] = {
        'amount': best_amount,
        'path': best_path,
        'method': method,
        'direct_amount': direct_amount,
        'triangle_amount': triangle_amount,
        'direct_path': direct_path,
        'triangle_path': triangle_path
    }

# Sonuçları tabloda göster
print(f"\n{Fore.YELLOW}📊 TÜM VARLIKLARIN KARŞILAŞTIRMASI:{Style.RESET_ALL}")
print("=" * 80)

from tabulate import tabulate
table_data = []
for target, result in all_results.items():
    if result['amount'] > 0:
        # Hangi yöntemin daha iyi olduğunu göster
        if result['method'] == "Triangle":
            method_indicator = f"{Fore.BLUE}🔺 Triangle{Style.RESET_ALL}"
        else:
            method_indicator = f"{Fore.GREEN}➡️ Doğrudan{Style.RESET_ALL}"
        
        table_data.append([
            target,
            f"{result['amount']:.8f}",
            method_indicator,
            result['path']
        ])

# Tabloyu sırala (en yüksek miktardan düşüğe)
table_data.sort(key=lambda x: float(x[1]), reverse=True)

headers = ["Hedef Varlık", "Alacağınız Miktar", "En İyi Yöntem", "Dönüşüm Yolu"]
print(tabulate(table_data, headers=headers, tablefmt="grid"))

# En kârlı seçeneği bul ve öner
best_target = max(all_results.keys(), key=lambda x: all_results[x]['amount'])
best_result = all_results[best_target]

print(f"\n{Fore.GREEN}🎯 EN KÂRLI SEÇENEK:{Style.RESET_ALL}")
print("=" * 80)

if best_result['amount'] > 0:
    print(f"{Fore.YELLOW}Elinizde {user_amount} {user_asset} var.{Style.RESET_ALL}")
    print(f"{Fore.GREEN}En çok {best_target} alabiliyorsunuz!{Style.RESET_ALL}")
    print(f"")
    print(f"💰 Alacağınız miktar: {Fore.GREEN}{best_result['amount']:.8f} {best_target}{Style.RESET_ALL}")
    print(f"🛤️  Önerilen yol: {Fore.CYAN}{best_result['path']}{Style.RESET_ALL}")
    
    if best_result['method'] == "Triangle":
        print(f"")
        print(f"{Fore.BLUE}💡 Triangle arbitraj önerisi:{Style.RESET_ALL}")
        steps = best_result['path'].split(' → ')
        if len(steps) == 3:
            print(f"   1️⃣ {user_amount} {steps[0]} → {steps[1]}")
            print(f"   2️⃣ Aldığınız {steps[1]} → {steps[2]}")
            print(f"   3️⃣ Sonuç: {best_result['amount']:.8f} {best_target}")
        
        # Triangle vs doğrudan karşılaştırması
        if best_result['direct_amount'] > 0:
            difference = best_result['amount'] - best_result['direct_amount']
            percentage = ((best_result['amount'] / best_result['direct_amount']) - 1) * 100
            print(f"")
            print(f"{Fore.GREEN}✅ Bu yol, doğrudan dönüşümden %{percentage:.2f} daha karlı!{Style.RESET_ALL}")
            print(f"   Kazancınız: +{difference:.8f} {best_target}")
    else:
        print(f"{Fore.GREEN}✅ Doğrudan dönüşüm en karlı seçenek.{Style.RESET_ALL}")
else:
    print(f"{Fore.RED}❌ Şu anda hiçbir dönüşüm mevcut değil.{Style.RESET_ALL}")

# Alternatif seçenekleri göster
print(f"\n{Fore.CYAN}🔄 DİĞER SEÇENEKLER:{Style.RESET_ALL}")
print("=" * 50)
sorted_results = sorted(all_results.items(), key=lambda x: x[1]['amount'], reverse=True)
for i, (target, result) in enumerate(sorted_results[1:4], 2):  # En iyi 3 alternatifi göster
    if result['amount'] > 0:
        print(f"{i}. {target}: {result['amount']:.8f} - {result['path']}")
    else:
        break

# Ek bilgiler
print(Fore.CYAN + "\nEk Bilgiler:" + Style.RESET_ALL)
print(f"Komisyon Oranları:")
print(f"  • Piyasa Yapıcı (Maker): %{maker_fee*100:.4f}")
print(f"  • Piyasa Alıcı (Taker): %{taker_fee*100:.4f}")
print(f"  • Hesaplamalarda kullanılan: %{standard_fee*100:.4f} (Taker)")
print(f"Kullanılan fiyatlar Binance'tan alınmıştır.")
print(f"Toplam {len(prices)} parite fiyatı başarıyla çekildi.")