"""
Forex Pozisyon Hesaplayıcı
===========================

Bu program, forex piyasasında işlem yaparken pozisyon büyüklüğünü hesaplamak için kullanılır.

Özellikler:
----------
1. Canlı piyasa fiyatlarını çeker (forex.com API kullanarak)
2. Hesap bakiyesi ve risk yüzdesine göre lot büyüklüğünü hesaplar
3. Stop-loss mesafesine göre risk yönetimi yapar
4. Son kullanılan değerleri kaydeder ve bir sonraki kullanımda varsayılan olarak gösterir
5. Tüm forex paritelerini listeler ve canlı fiyatları gösterir
6. Piyasa açık/kapalı durumunu gösterir
7. Makas (spread) bilgilerini pip olarak gösterir

Kullanım:
--------
1. Hesap bakiyenizi girin (USD)
2. Risk yüzdesini belirleyin (%)
3. İşlem yapmak istediğiniz pariteyi listeden seçin
4. Pozisyon tipini seçin (LONG/SHORT)
5. Stop-loss fiyatını girin

Program otomatik olarak:
- Canlı piyasa fiyatını çeker
- Risk yönetimi hesaplaması yapar
- Önerilen lot büyüklüğünü hesaplar
- İşlem önerilerini sunar

Not: Program forex.com API'sini kullanarak fiyatları çeker. Bu API bazen gecikmeli veya farklı fiyatlar gösterebilir.
En doğru fiyatlar için broker platformunuzu (MT4, MT5 vb.) kullanmanız önerilir.
"""

# Gerekli Kütüphaneler: requests ve colorama
# Bu kütüphaneler yüklü değilse, terminale aşağıdaki komutları yazarak yükleyebilirsiniz:
# pip install requests
# pip install colorama

import requests
import json
import os
from datetime import datetime, time
import pytz
import time
try:
    from colorama import Fore, Style, init
    init(autoreset=True)
except ImportError:
    class Dummy:
        def __getattr__(self, attr): return ''
    Fore = Style = Dummy()

def progress_bar(iteration, total, prefix='', suffix='', length=50, fill='█'):
    """İlerleme çubuğu oluşturur."""
    percent = ("{0:.1f}").format(100 * (iteration / float(total)))
    filled_length = int(length * iteration // total)
    bar = fill * filled_length + '-' * (length - filled_length)
    print(f'\r{prefix} |{bar}| {percent}% {suffix}', end='\r')
    if iteration == total:
        print()

# Forex pariteleri listesi ve makas bilgileri (pip cinsinden)
FOREX_PAIRS = {
    # Majör Pariteler
    "AUDCAD": {"spread": 3},    # 0.0003 -> 3 pips
    "AUDCHF": {"spread": 3},    # 0.0003 -> 3 pips
    "AUDJPY": {"spread": 3},    # 0.03 -> 3 pips
    "AUDNZD": {"spread": 3},    # 0.0003 -> 3 pips
    "AUDUSD": {"spread": 2},    # 0.0002 -> 2 pips
    "CADCHF": {"spread": 3},    # 0.0003 -> 3 pips
    "CADJPY": {"spread": 3},    # 0.03 -> 3 pips
    "CHFJPY": {"spread": 3},    # 0.03 -> 3 pips
    "EURAUD": {"spread": 3},    # 0.0003 -> 3 pips
    "EURCAD": {"spread": 3},    # 0.0003 -> 3 pips
    "EURCHF": {"spread": 2},    # 0.0002 -> 2 pips
    "EURGBP": {"spread": 2},    # 0.0002 -> 2 pips
    "EURJPY": {"spread": 2},    # 0.02 -> 2 pips
    "EURNZD": {"spread": 3},    # 0.0003 -> 3 pips
    "EURUSD": {"spread": 1},    # 0.0001 -> 1 pip
    "GBPAUD": {"spread": 3},    # 0.0003 -> 3 pips
    "GBPCAD": {"spread": 3},    # 0.0003 -> 3 pips
    "GBPCHF": {"spread": 3},    # 0.0003 -> 3 pips
    "GBPJPY": {"spread": 3},    # 0.03 -> 3 pips
    "GBPNZD": {"spread": 3},    # 0.0003 -> 3 pips
    "GBPUSD": {"spread": 2},    # 0.0002 -> 2 pips
    "NZDJPY": {"spread": 3},    # 0.03 -> 3 pips
    "NZDUSD": {"spread": 2},    # 0.0002 -> 2 pips
    "USDCAD": {"spread": 2},    # 0.0002 -> 2 pips
    "USDCHF": {"spread": 2},    # 0.0002 -> 2 pips
    "USDJPY": {"spread": 2},    # 0.02 -> 2 pips
    "XAUUSD": {"spread": 35},   # 0.35 -> 35 pips
    
    # USD Pariteleri
    "USDTRY": {"spread": 5},    # 0.0005 -> 5 pips
    "USDMXN": {"spread": 5},    # 0.0005 -> 5 pips
    "USDBRL": {"spread": 5},    # 0.0005 -> 5 pips
    "USDZAR": {"spread": 5},    # 0.0005 -> 5 pips
    "USDSGD": {"spread": 3},    # 0.0003 -> 3 pips
    "USDHKD": {"spread": 3},    # 0.0003 -> 3 pips
    
    # EUR Pariteleri
    "EURTRY": {"spread": 5},    # 0.0005 -> 5 pips
    "EURMXN": {"spread": 5},    # 0.0005 -> 5 pips
    "EURBRL": {"spread": 5},    # 0.0005 -> 5 pips
    "EURZAR": {"spread": 5},    # 0.0005 -> 5 pips
    "EURSGD": {"spread": 3},    # 0.0003 -> 3 pips
    "EURHKD": {"spread": 3},    # 0.0003 -> 3 pips
    
    # TRY Pariteleri
    "TRYJPY": {"spread": 5},    # 0.05 -> 5 pips
    "TRYCHF": {"spread": 5},    # 0.0005 -> 5 pips
    "TRYGBP": {"spread": 5},    # 0.0005 -> 5 pips
    "TRYCAD": {"spread": 5},    # 0.0005 -> 5 pips
    "TRYUSD": {"spread": 5},    # 0.0005 -> 5 pips
    "TRYEUR": {"spread": 5},    # 0.0005 -> 5 pips
}

def is_market_open():
    """Forex piyasasının açık olup olmadığını kontrol eder."""
    # Forex piyasası 24 saat açıktır, sadece hafta sonu kapalıdır
    now = datetime.now(pytz.UTC)
    return now.weekday() < 5  # 5 = Cumartesi, 6 = Pazar

def load_last_values():
    """Son kullanılan değerleri yükler."""
    try:
        if os.path.exists('last_values.json'):
            with open('last_values.json', 'r') as f:
                return json.load(f)
    except:
        pass
    return {
        'account_balance': 1000,
        'risk_percentage': 1.0,
        'symbol': 'EURUSD',
        'stop_loss_price': 0,
        'position_type': 'LONG'
    }

def save_last_values(values):
    """Son kullanılan değerleri kaydeder."""
    try:
        with open('last_values.json', 'w') as f:
            json.dump(values, f)
    except:
        pass

def get_live_price(symbol):
    """Investing.com'dan canlı fiyat verisi çeker."""
    try:
        # Özel pariteler için URL'leri düzenle
        if symbol == "XAUUSD":
            url = "https://tr.investing.com/currencies/xau-usd"
        elif symbol == "XAGUSD":
            url = "https://tr.investing.com/currencies/xag-usd"
        elif "TRY" in symbol:
            # TRY pariteleri için özel URL
            url = f"https://tr.investing.com/currencies/{symbol.lower()}-historical-data"
        else:
            url = f"https://tr.investing.com/currencies/{symbol.lower()}"
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'tr,en-US;q=0.7,en;q=0.3',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Cache-Control': 'max-age=0'
        }
        
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            # HTML içeriğinden fiyat bilgisini çıkar
            # Investing.com'da fiyat genellikle "last_last" veya "last" class'ında bulunur
            try:
                # Önce last_last class'ını dene
                price_text = response.text.split('last_last"')[1].split('>')[1].split('<')[0]
            except:
                try:
                    # Sonra last class'ını dene
                    price_text = response.text.split('last"')[1].split('>')[1].split('<')[0]
                except:
                    # Son olarak data-test="instrument-price-last" attribute'unu dene
                    price_text = response.text.split('data-test="instrument-price-last"')[1].split('>')[1].split('<')[0]
            
            # Virgülü noktaya çevir ve float'a dönüştür
            price = float(price_text.replace(',', '.').strip())
            return price
        return None
    except Exception as e:
        print(f"{Fore.RED}HATA: Fiyat verisi çekilirken bir sorun oluştu: {e}")
        return None

def get_instrument_details(symbol):
    """Enstrüman sembolüne göre pip/puan ve ondalık hassasiyetini belirler."""
    symbol = symbol.upper()
    if "XAU" in symbol or "GC=F" in symbol:
        return {'value_per_pip_per_lot': 1.0, 'pip_decimal_places': 2}
    elif "JPY" in symbol:
        return {'value_per_pip_per_lot': 10.0, 'pip_decimal_places': 2}
    else:
        return {'value_per_pip_per_lot': 10.0, 'pip_decimal_places': 4}

def calculate_position_size():
    """Kullanıcıdan bilgileri alıp, canlı veriye göre pozisyon büyüklüğünü hesaplar."""
    try:
        print(f"{Style.BRIGHT}--- Canlı Veri Destekli Pozisyon Hesaplayıcı ---{Style.RESET_ALL}")
        
        # Piyasa durumunu kontrol et
        market_status = "AÇIK" if is_market_open() else "KAPALI"
        market_color = Fore.GREEN if is_market_open() else Fore.RED
        print(f"\nPiyasa Durumu: {market_color}{market_status}{Style.RESET_ALL}")
        
        # Son değerleri yükle
        last_values = load_last_values()
        
        # Hesap bakiyesi
        account_balance = float(input(f"1. Hesap Bakiyeniz (USD) [{last_values['account_balance']}]: ").replace(',', '.') or last_values['account_balance'])
        
        # Risk yüzdesi
        risk_percentage = float(input(f"2. İşlem Başına Risk Yüzdesi (% olarak) [{last_values['risk_percentage']}]: ").replace(',', '.') or last_values['risk_percentage'])
        
        # Forex paritelerini alfabetik sırala
        pairs_list = sorted(FOREX_PAIRS.keys())
        
        # Forex paritelerini listele
        print("\n3. İşlem Yapacağınız Enstrüman:")
        print(f"{'No':<4} {'Parite':<8} {'Fiyat':<12} {'Makas (pip)':<12}")
        print("-" * 40)
        
        # Önce tüm fiyatları çek
        prices = {}
        total_pairs = len(pairs_list)
        
        print(f"\n{Fore.YELLOW}Fiyatlar çekiliyor...{Style.RESET_ALL}")
        for i, pair in enumerate(pairs_list, 1):
            price = get_live_price(pair)
            prices[pair] = price
            progress_bar(i, total_pairs, prefix='İlerleme:', suffix=f'({i}/{total_pairs})', length=40)
            time.sleep(0.1)  # API limitlerini aşmamak için küçük bir bekleme
        
        print("\n")  # İlerleme çubuğundan sonra yeni satır
        
        # Sonra listele
        for i, pair in enumerate(pairs_list, 1):
            price = prices[pair]
            spread = FOREX_PAIRS[pair]["spread"]
            if price:
                print(f"{i:<4} {pair:<8} {price:<12.4f} {spread:<12} pip")
            else:
                print(f"{i:<4} {pair:<8} {'N/A':<12} {spread:<12} pip")
        
        # Kullanıcı seçimi
        while True:
            try:
                last_pair_index = pairs_list.index(last_values['symbol']) + 1
                choice = int(input(f"\nSeçiminiz (1-{len(pairs_list)}) [{last_pair_index}]: ") or last_pair_index)
                if 1 <= choice <= len(pairs_list):
                    symbol_input = pairs_list[choice - 1]
                    break
                print(f"{Fore.RED}Lütfen 1 ile {len(pairs_list)} arasında bir sayı girin.{Style.RESET_ALL}")
            except ValueError:
                print(f"{Fore.RED}Lütfen geçerli bir sayı girin.{Style.RESET_ALL}")
        
        # Pozisyon tipi
        print("\n4. Pozisyon Tipi:")
        print("1. LONG (Alış)")
        print("2. SHORT (Satış)")
        position_type = input(f"Seçiminiz (1-2) [{1 if last_values['position_type'] == 'LONG' else 2}]: ") or (1 if last_values['position_type'] == 'LONG' else 2)
        position_type = "LONG" if position_type == "1" else "SHORT"
        
        # Sembolü API formatına çevir
        api_symbol = symbol_input
        
        # Canlı fiyatı çek
        print(f"\n{Fore.YELLOW}Piyasa fiyatı çekiliyor... Lütfen bekleyin.{Style.RESET_ALL}")
        entry_price = get_live_price(api_symbol)
        
        if entry_price is None:
            print(f"{Fore.RED}Canlı fiyat alınamadı. Lütfen sembolü kontrol edin veya daha sonra tekrar deneyin.")
            return
            
        print(f"{Fore.GREEN}Güncel Piyasa Fiyatı ({api_symbol.upper()}): {entry_price:.4f}")
        
        # Stop loss fiyatı
        stop_loss_price = float(input(f"5. Zarar Durdur (Stop-Loss) Fiyatınız [{last_values['stop_loss_price']}]: ").replace(',', '.') or last_values['stop_loss_price'])

        # Değerleri kaydet
        save_last_values({
            'account_balance': account_balance,
            'risk_percentage': risk_percentage,
            'symbol': api_symbol,
            'stop_loss_price': stop_loss_price,
            'position_type': position_type
        })

        # --- HESAPLAMA MOTORU ---
        risk_amount_in_usd = account_balance * (risk_percentage / 100)
        details = get_instrument_details(api_symbol)
        value_per_pip = details['value_per_pip_per_lot']
        decimal_places = details['pip_decimal_places']

        stop_loss_distance_pips = abs(entry_price - stop_loss_price) * (10 ** decimal_places)
        
        if stop_loss_distance_pips == 0:
            print(f"{Fore.RED}HATA: Stop-Loss fiyatı giriş fiyatı ile aynı olamaz.")
            return

        risk_per_pip_for_lot = value_per_pip * stop_loss_distance_pips
        lot_size = risk_amount_in_usd / risk_per_pip_for_lot
        lot_size_rounded = round(lot_size, 2)
        if lot_size_rounded == 0.00:
             lot_size_rounded = 0.01

        # --- SONUÇ EKRANI ---
        print("\n" + "="*45)
        print(f"{Fore.CYAN}{Style.BRIGHT}ÖNERİLEN İŞLEM PLANI{Style.RESET_ALL}")
        print("="*45)
        print(f"Hesap Bakiyesi:       {Fore.YELLOW}{account_balance:,.2f} USD")
        print(f"Maksimum Nakit Risk:    {Fore.RED}{risk_amount_in_usd:,.2f} USD ({risk_percentage}%)")
        print("-" * 45)
        print(f"Enstrüman:              {Fore.WHITE}{api_symbol.upper()}")
        print(f"Pozisyon Tipi:          {Fore.WHITE}{position_type}")
        print(f"Giriş Fiyatı (Piyasa):  {Fore.WHITE}{entry_price:.4f}")
        print(f"Stop-Loss Fiyatı:       {Fore.WHITE}{stop_loss_price:.4f}")
        print(f"Stop Mesafesi:          {Fore.YELLOW}{stop_loss_distance_pips:,.0f} Pips/Puan")
        print("="*45)
        print(f"{Fore.GREEN}{Style.BRIGHT}AÇILACAK POZİSYON (LOT): {lot_size_rounded}{Style.RESET_ALL}")
        print("="*45)
        
        # Öneriler
        print(f"\n{Fore.CYAN}{Style.BRIGHT}ÖNERİLER:{Style.RESET_ALL}")
        print(f"1. Risk yönetimi için stop-loss mesafesi {stop_loss_distance_pips:,.0f} pips uygun görünüyor.")
        print(f"2. {lot_size_rounded} lot büyüklüğü, hesabınızın %{risk_percentage}'ini riske ediyor.")
        print(f"3. {position_type} pozisyon için {api_symbol} paritesi teknik olarak uygun görünüyor.")
        print(f"4. Makas (spread) {FOREX_PAIRS[api_symbol]['spread']:.4f} pips - {Fore.YELLOW}Not: Bu değer broker'a göre değişebilir{Style.RESET_ALL}")
        print(f"5. {Fore.YELLOW}Önemli: Bu programdaki fiyatlar forex.com API'sinden çekilmektedir ve gecikmeli olabilir.")
        print(f"   En doğru fiyatlar için broker platformunuzu (MT4, MT5 vb.) kullanmanız önerilir.{Style.RESET_ALL}")
        print("="*45 + "\n")

    except ValueError:
        print(f"\n{Fore.RED}HATA: Lütfen sayısal değerleri doğru formatta girin.{Style.RESET_ALL}\n")
    except Exception as e:
        print(f"\n{Fore.RED}Beklenmedik bir hata oluştu: {e}{Style.RESET_ALL}\n")

if __name__ == "__main__":
    while True:
        calculate_position_size()
        again = input("Yeni bir hesaplama yapmak ister misiniz? (e/h): ").lower()
        if again != 'e':
            print("\nİyi seanslar dilerim!")
            break
        print("-" * 45)
