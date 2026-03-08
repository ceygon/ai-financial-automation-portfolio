"""
================================================================================
                    USDC CARRY TRADE ARBITRAJ SİMÜLASYONU
================================================================================

Bu script, Binance'dan USDC borç alarak Türkiye'de PPF'ye yatırım yapma 
stratejisinin karlılığını analiz eder.

NASIL ÇALIŞIR:
--------------
1. Binance'dan düşük faizle USDC borç alırsınız
2. Bu USDC'yi TL'ye çevirip PPF'ye yatırırsınız  
3. Vade sonunda PPF'yi bozup TL'yi tekrar USDC'ye çevirirsiniz
4. Borcu öder ve kalan kârınız olur (veya zarar edersiniz)

GİRİLEN PARAMETRELER:
--------------------
- USDC Miktarı: Kaç USDC borç alacağınız
- Başlangıç Kuru: USDC/TRY satış kuru (USDC → TL çevirirken)
- Minimum Geri Dönüş Kuru: En iyi senaryoda TL → USDC kuru
- Maksimum Geri Dönüş Kuru: En kötü senaryoda TL → USDC kuru  
- PPF Faiz Oranı: Günlük PPF faiz oranı (%)
- USDC Faiz Oranı: Binance'daki USDC borçlanma faizi (saatlik %)

HESAPLANAN SENARYOLAR:
---------------------
📈 EN İYİ SENARYO: Kur minimum seviyede, faiz maksimum
📉 EN KÖTÜ SENARYO: Kur maksimum seviyede, faiz aynı
⚖️  BAŞABAŞ SENARYO: Net kârın sıfıra en yakın olduğu kur seviyesi

ÇIKTILAR:
---------
- Her vade için (7, 30, 90, 180, 365 gün) kar/zarar hesaplaması
- USDC ve TL bazında net getiri
- Yüzdesel analiz (faiz geliri vs faiz gideri)
- Kur şoku durumunda başabaş olmak için gereken süre

RİSKLER VE DİKKAT EDİLECEKLER:
-----------------------------
⚠️  Döviz kuru riski: TL/USDC kuru sizin aleyhinize değişebilir
⚠️  Faiz oranı riski: PPF faizleri düşebilir, Binance faizleri artabilir  
⚠️  Likidite riski: PPF'yi erken bozmak zorunda kalabilirsiniz
⚠️  Stopaj vergisi: PPF faizlerinden %15 stopaj kesilir
⚠️  İşlem maliyetleri: Döviz alım/satım spreadleri dahil değil

AYARLAR:
--------
Girdiğiniz değerler 'carry_trade_settings.json' dosyasında saklanır ve
bir sonraki çalıştırmada varsayılan değer olarak kullanılır.

================================================================================
"""

import numpy as np
import json
import os

try:
    from colorama import Fore, Style, init
    init()
except ImportError:
    class Dummy:
        def __getattr__(self, attr): return ''
    Fore = Style = Dummy()

# JSON dosyasını mevcut Python dosyasıyla aynı dizinde oluştur
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(CURRENT_DIR, "carry_trade_settings.json")

def load_settings():
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, 'r') as f:
                return json.load(f)
        except:
            return {}
    return {}

def save_settings(settings):
    with open(SETTINGS_FILE, 'w') as f:
        json.dump(settings, f, indent=4)

def get_float(prompt, default=None, settings_key=None):
    settings = load_settings()
    
    # Eğer settings_key verilmişse ve bu değer kayıtlıysa, onu varsayılan değer olarak kullan
    if settings_key and settings_key in settings:
        default = settings[settings_key]
    
    while True:
        # Eğer kayıtlı bir değer varsa, onu parantez içinde göster
        saved_value = settings.get(settings_key, None) if settings_key else None
        if saved_value is not None:
            prompt_text = f"{prompt} (Son kullanılan: {saved_value}, Varsayılan: {default}): "
        else:
            prompt_text = f"{prompt} (Varsayılan: {default}): "
            
        val = input(prompt_text)
        if val == "" and default is not None:
            result = float(default)
        else:
            try:
                result = float(val.replace(",", "."))
            except:
                print("Sayısal değer girin.")
                continue
        
        # Eğer settings_key verilmişse, girilen değeri kaydet
        if settings_key:
            settings[settings_key] = result
            save_settings(settings)
        
        return result

usdc_miktar = get_float("Kaç USDC borç çekeceksiniz?", 10000, "usdc_miktar")
kur_satis = get_float("Başlangıç USDC/TRY satış kuru?", 39, "kur_satis")
kur_alis_min = get_float("En düşük USDC/TRY (USDC'ye geri dönüş) kuru?", kur_satis, "kur_alis_min")
kur_alis_max = get_float("En yüksek USDC/TRY (USDC'ye geri dönüş) kuru?", kur_satis + 5, "kur_alis_max")
ppf = get_float("PPF günlük faiz oranı % (örn: 0.13)", 0.13, "ppf")
usdc_hourly_rate_pct = get_float("Binance USDC saatlik faiz oranı % (örn: 0.0007155)", 0.0007155, "usdc_hourly_rate")
stopaj = 0.15  # Sabit

vadeler = [7, 30, 90, 180, 365]

print(f"\n{Fore.CYAN}=== USDC CARRY TRADE GERÇEK ARBITRAJ SİMÜLASYONU (Çift Kurla) ==={Style.RESET_ALL}")
print(f"Borç: {usdc_miktar:.0f} USDC, Satış kur: {kur_satis}, USDC'ye geri dönüş kuru aralığı: {kur_alis_min} - {kur_alis_max}")
print(f"PPF faiz: %{ppf:.3g}, USDC faiz: %{usdc_hourly_rate_pct:.6g} saatlik\n")

def yuzde(x, y):
    return 100 * x / y if y != 0 else 0

def kur_soku_basabas(usdc_miktar, kur_satis, kur_alis, ppf, usdc_hourly_rate_pct, stopaj, sok_gun, max_gun=730):
    ppf_net = ppf * (1 - stopaj)
    tl_bakiye = usdc_miktar * kur_satis
    # 1. aşama: N gün bileşik faiziyle TL bakiyesi, toplam borç faizi
    tl_bakiye_1 = tl_bakiye * ((1 + (ppf_net / 100)) ** sok_gun)
    gunluk_usdc_faiz = usdc_miktar * (usdc_hourly_rate_pct / 100) * 24
    toplam_usdc_faiz = gunluk_usdc_faiz * sok_gun

    for ekgun in range(1, max_gun+1):
        tl_bakiye_2 = tl_bakiye_1 * ((1 + (ppf_net / 100)) ** ekgun)
        ek_faiz = gunluk_usdc_faiz * ekgun
        toplam_faiz = toplam_usdc_faiz + ek_faiz
        geri_usdc = (tl_bakiye_2 / kur_alis) - toplam_faiz
        if geri_usdc >= usdc_miktar:
            return ekgun, sok_gun + ekgun, geri_usdc
    return None, None, None

for vade in vadeler:
    # En iyi: kur en düşük, faiz en yüksek (burada faiz zaten sabit %0.13)
    kur_alis = kur_alis_min
    ppf_net = ppf * (1 - stopaj)
    tl_bakiye = usdc_miktar * kur_satis
    tl_bakiye_faizli = tl_bakiye * ((1 + (ppf_net / 100)) ** vade)
    gunluk_usdc_faiz = usdc_miktar * (usdc_hourly_rate_pct / 100) * 24
    toplam_usdc_faiz = gunluk_usdc_faiz * vade
    geri_usdc = (tl_bakiye_faizli / kur_alis) - toplam_usdc_faiz
    net_usdc_kar = geri_usdc - usdc_miktar
    net_tl_kar = net_usdc_kar * kur_alis
    best = (kur_alis, ppf, net_usdc_kar, net_tl_kar, geri_usdc, tl_bakiye_faizli, toplam_usdc_faiz, ppf_net)

    # En kötü: kur max, faiz de aynı yüksek (sabit) kalıyor!
    kur_alis = kur_alis_max
    tl_bakiye_faizli = tl_bakiye * ((1 + (ppf_net / 100)) ** vade)
    toplam_usdc_faiz = gunluk_usdc_faiz * vade
    geri_usdc = (tl_bakiye_faizli / kur_alis) - toplam_usdc_faiz
    net_usdc_kar = geri_usdc - usdc_miktar
    net_tl_kar = net_usdc_kar * kur_alis
    worst = (kur_alis, ppf, net_usdc_kar, net_tl_kar, geri_usdc, tl_bakiye_faizli, toplam_usdc_faiz, ppf_net)

    # Başabaş: kur ne olursa olsun, net kâr sıfıra en yakın sonucu bul
    best_kur_alis = None
    closest_to_zero = None
    for kur_alis_test in np.arange(kur_alis_min, kur_alis_max + 0.01, 0.01):
        tl_bakiye_faizli = tl_bakiye * ((1 + (ppf_net / 100)) ** vade)
        toplam_usdc_faiz = gunluk_usdc_faiz * vade
        geri_usdc = (tl_bakiye_faizli / kur_alis_test) - toplam_usdc_faiz
        net_usdc_kar = geri_usdc - usdc_miktar
        if closest_to_zero is None or abs(net_usdc_kar) < abs(closest_to_zero[2]):
            closest_to_zero = (kur_alis_test, ppf, net_usdc_kar, net_usdc_kar*kur_alis_test, geri_usdc, tl_bakiye_faizli, toplam_usdc_faiz, ppf_net)

    fark = best[2] - worst[2]

    ana_para_tl = usdc_miktar * kur_satis
    (_kurB, _faizB, _net_usdc_karB, _net_tl_karB, _son_usdcB, _faizli_tlB, _usdc_faizB, _ppf_netB) = best
    ppf_faiz_geliri_tlB = _faizli_tlB - ana_para_tl
    ppf_faiz_yuzdeB = yuzde(ppf_faiz_geliri_tlB, ana_para_tl)
    usdc_faiz_yuzdeB = yuzde(_usdc_faizB * _kurB, ana_para_tl)
    net_carry_yuzdeB = yuzde(_net_tl_karB, ana_para_tl)
    (_kurK, _faizK, _net_usdc_karK, _net_tl_karK, _son_usdcK, _faizli_tlK, _usdc_faizK, _ppf_netK) = worst
    ppf_faiz_geliri_tlK = _faizli_tlK - ana_para_tl
    ppf_faiz_yuzdeK = yuzde(ppf_faiz_geliri_tlK, ana_para_tl)
    usdc_faiz_yuzdeK = yuzde(_usdc_faizK * _kurK, ana_para_tl)
    net_carry_yuzdeK = yuzde(_net_tl_karK, ana_para_tl)
    (_kur0, _faiz0, _net_usdc_kar0, _net_tl_kar0, _son_usdc0, _faizli_tl0, _usdc_faiz0, _ppf_net0) = closest_to_zero
    ppf_faiz_geliri_tl0 = _faizli_tl0 - ana_para_tl
    ppf_faiz_yuzde0 = yuzde(ppf_faiz_geliri_tl0, ana_para_tl)
    usdc_faiz_yuzde0 = yuzde(_usdc_faiz0 * _kur0, ana_para_tl)
    net_carry_yuzde0 = yuzde(_net_tl_kar0, ana_para_tl)

    print(f"\n{Fore.YELLOW}--- {vade} GÜN: EN İYİ, EN KÖTÜ, BAŞABAŞ VE USDC'YE DÖNÜŞ SONUÇLARI ---{Style.RESET_ALL}")
    print(f"{Fore.GREEN}{'En İyi':<12}{Style.RESET_ALL}│ {best[0]:>22.2f} │ {best[1]:>7.3g} │ {best[2]:>14.4f} │ {best[3]:>14,.2f} │ {best[4]:>17.2f}")
    print(f"{Fore.RED}{'En Kötü':<12}{Style.RESET_ALL}│ {worst[0]:>22.2f} │ {worst[1]:>7.3g} │ {worst[2]:>14.4f} │ {worst[3]:>14,.2f} │ {worst[4]:>17.2f}")
    print(f"{Fore.BLUE}{'Başabaş':<12}{Style.RESET_ALL}│ {closest_to_zero[0]:>22.2f} │ {closest_to_zero[1]:>7.3g} │ {closest_to_zero[2]:>14.4f} │ {closest_to_zero[3]:>14,.2f} │ {closest_to_zero[4]:>17.2f}")
    print(f"{Fore.MAGENTA}En iyi ve en kötü USDC bakiyesi farkı: {fark:,.4f} USDC{Style.RESET_ALL}")

    print(f"\n{Fore.LIGHTCYAN_EX}--- {vade} Günlük Yüzdesel Analiz Özeti ---{Style.RESET_ALL}")
    print(f"{Fore.GREEN}En İyi Senaryo:{Style.RESET_ALL}   Faiz geliri: {ppf_faiz_geliri_tlB:,.2f} TL (%{ppf_faiz_yuzdeB:.4f}) | Binance USDC faiz gideri: {_usdc_faizB * _kurB:,.2f} TL (%{usdc_faiz_yuzdeB:.4f}) | Net carry getiri: {_net_tl_karB:,.2f} TL (%{net_carry_yuzdeB:.4f})")
    print(f"{Fore.RED}En Kötü Senaryo:{Style.RESET_ALL}  Faiz geliri: {ppf_faiz_geliri_tlK:,.2f} TL (%{ppf_faiz_yuzdeK:.4f}) | Binance USDC faiz gideri: {_usdc_faizK * _kurK:,.2f} TL (%{usdc_faiz_yuzdeK:.4f}) | Net carry getiri: {_net_tl_karK:,.2f} TL (%{net_carry_yuzdeK:.4f})")
    print(f"{Fore.BLUE}Başabaş Senaryo:{Style.RESET_ALL} Faiz geliri: {ppf_faiz_geliri_tl0:,.2f} TL (%{ppf_faiz_yuzde0:.4f}) | Binance USDC faiz gideri: {_usdc_faiz0 * _kur0:,.2f} TL (%{usdc_faiz_yuzde0:.4f}) | Net carry getiri: {_net_tl_kar0:,.2f} TL (%{net_carry_yuzde0:.4f})")

    # Kur şoku başabaş gün hesapla (ör: 7 gün, 30 gün, 90 gün vs.)
    basabas_ekgun, toplam_gun, bakiye = kur_soku_basabas(
        usdc_miktar, kur_satis, kur_alis=kur_alis_max, ppf=ppf,
        usdc_hourly_rate_pct=usdc_hourly_rate_pct, stopaj=stopaj,
        sok_gun=vade, max_gun=730
    )
    if basabas_ekgun:
        print(f"{Fore.LIGHTYELLOW_EX}Kötü senaryoda ({vade} gün sonra kur {kur_alis_max} TL'ye çıkarsa, faiz sabit kalırsa):\n"
              f"  O noktadan sonra {basabas_ekgun} gün beklemen gerek.\n"
              f"  Toplam {toplam_gun} gün sonra başabaş olursun. (USDC bakiyesi: {bakiye:,.2f}){Style.RESET_ALL}")
    else:
        print(f"{Fore.LIGHTRED_EX}Kötü senaryoda ({vade} gün sonra kur {kur_alis_max} TL, faiz sabit) başabaş noktası 2 yıl içinde bile oluşmuyor!{Style.RESET_ALL}")

print(f"\n{Fore.LIGHTBLACK_EX}Not: Başlangıçta USDC → TL (satış kuru), vade sonunda TL → USDC (geri dönüş kuru). Net carry getirisi USDC bazındadır.{Style.RESET_ALL}")
