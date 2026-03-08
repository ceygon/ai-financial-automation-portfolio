# -*- coding: utf-8 -*-
"""
ENHANCED PAIRS TRADING SIMULATOR - ANA ÇALIŞTIRICI
=====================================================
Bu dosya, modüler yapıyı bir araya getirerek tüm analiz sürecini yönetir.
"""
import os
import warnings
import traceback
from colorama import Fore, Style, init
from tabulate import tabulate
from tqdm import tqdm

# Modüllerden gerekli fonksiyonları ve değişkenleri import et
try:
    # Paket olarak çalıştırıldığında (python -m)
    from .config import TRADING_PROFILES, RESULTS_DIR, INITIAL_CAPITAL, TOP_N_SYMBOLS, DAYS_OF_DATA
    from .data_handler import get_futures_exchange, get_top_futures_symbols, fetch_price_data, fallback_symbols
    from .analysis import analyze_pair, calculate_suggested_leverage
    from .database import save_analysis_results # Veritabanı fonksiyonunu ekle
except ImportError:
    # Doğrudan veya başka bir script'ten import edildiğinde
    from config import TRADING_PROFILES, RESULTS_DIR
    from data_handler import get_futures_exchange, get_top_futures_symbols, fetch_price_data, fallback_symbols
    from analysis import analyze_pair, calculate_suggested_leverage
    from database import save_analysis_results # Veritabanı fonksiyonunu ekle


# Ayarlar
init(autoreset=True)
warnings.filterwarnings('ignore')

# =============================================================================
# RAPORLAMA FONKSİYONLARI
# =============================================================================

def generate_rationale(result, profile):
    """Bir çiftin neden seçildiğine dair mantıklı bir açıklama oluşturur."""
    rationale = f"   📈 Bu çift, {result['symbol1']} ve {result['symbol2']} arasında istatistiksel olarak anlamlı bir ilişki gösterdiği için seçildi.\n"
    rationale += f"   - {result['correlation']:.2f} gibi güçlü bir korelasyon, fiyatların birlikte hareket etme eğiliminde olduğunu gösteriyor.\n"
    rationale += f"   - {result['p_value']:.4f} olan düşük p-değeri, bu ilişkinin tesadüfi olmadığını ve fiyat farkının ortalamaya dönme ihtimalinin yüksek olduğunu ima ediyor.\n"
    
    bt = result['backtest']
    rationale += f"   - Geçmişe dönük testler de bu potansiyeli doğruluyor: son 250 günde, strateji {bt['total_trades']} işlemde %{bt['win_rate']:.0f} kazanma oranıyla yaklaşık %{bt['total_return']:.1f} getiri sağlamıştır.\n"
    
    if result.get('anomaly_flag', False):
        rationale += f"   - {Fore.YELLOW}Ancak, '{result['anomaly_reason']}' olarak belirtilen anomaliye dikkat edilmelidir. Bu durum, stratejinin dikkatle izlenmesi gerektiğini gösterir.{Style.RESET_ALL}\n"

    return rationale

def print_detailed_analysis(results, profile_name):
    """Detaylı pair analizi ve işlem talimatları"""
    profile = TRADING_PROFILES[profile_name]
    print(f"\n{Fore.CYAN}{'='*110}\n{Fore.CYAN}📋 DETAYLI PAİR ANALİZİ VE İŞLEM TALİMATLARI ({profile_name} profili)\n{Fore.CYAN}{'='*110}")
    
    for i, result in enumerate(results[:3]): # En iyi 3 pair
        pair_name = f"{result['symbol1']}-{result['symbol2']}"
        print(f"\n{Fore.YELLOW}🔥 {i+1}. PAIR: {pair_name}\n{Fore.YELLOW}{'='*60}")
        
        # Gerekçe
        print(f"\n{Fore.GREEN}✅ SEÇİLME GEREKÇESİ:")
        print(generate_rationale(result, profile))

        # Gelişmiş Analiz
        suggested_leverage = calculate_suggested_leverage(result)
        print(f"{Fore.MAGENTA}🔬 GELİŞMİŞ ANALİZ VE RİSK:")
        print(f"   - Kalite Skoru: {result.get('quality_score', 0):.1f}/100 | Korelasyon Stabilitesi: {result.get('correlation_stability', 0):.2f}")
        print(f"   - Backtest Max Drawdown: {result['backtest']['max_drawdown']:.1f}%")
        print(f"   - {Fore.CYAN}Önerilen Güvenli Kaldıraç: {suggested_leverage}x (Max Düşüş ve Volatiliteye göre hesaplandı)")
        
        # Güncel Durum ve Sinyal
        z_score = result['current_zscore']
        print(f"\n{Fore.CYAN}📊 GÜNCEL DURUM:")
        print(f"   💰 {result['symbol1']} Fiyat: {result['current_price1']:.4f} | {result['symbol2']} Fiyat: {result['current_price2']:.4f}")
        print(f"   📈 Z-Score: {z_score:+.2f}")

        z_thresh = profile["ZSCORE_THRESHOLD"]
        if abs(z_score) >= z_thresh:
            signal = "SHORT spread" if z_score > 0 else "LONG spread"
            print(f"   🚨 {Fore.RED if z_score > 0 else Fore.GREEN}SİNYAL VAR: {signal} (|{z_score:.2f}| ≥ {z_thresh})")
        else:
            print(f"   ⏸️  SİNYAL YOK: |{z_score:.2f}| < {z_thresh}")

def print_actionable_summary(results, profile_name):
    """İşlem yapılabilecek çiftler için özet bilgi sunar."""
    
    print(f"\n{Fore.CYAN}{'='*30} İŞLEM ÖZETİ ({profile_name}) {'='*30}")
    
    actionable_results = [r for r in results if r.get('status') == 'SIGNAL' and "Bekle" not in r.get('signal', '')]
    
    if not actionable_results:
        print(f"{Fore.YELLOW} Şu anda işlem için uygun, aktif bir sinyal bulunmuyor.")
        print("="*80 + "\n")
        return

    for result in actionable_results:
        rationale = generate_rationale(result, TRADING_PROFILES[profile_name])
        print(f"\n{Fore.WHITE}Çift: {Fore.CYAN}{'/'.join(result['pair'])}")
        print(f"{Fore.WHITE}Sinyal: {Fore.GREEN if 'LONG' in result['signal'] else Fore.RED}{result['signal']}")
        print(f"{Fore.WHITE}Önerilen Kaldıraç: {Fore.YELLOW}{result['leverage']:.1f}x")
        print(f"{Fore.CYAN} Strateji: {Fore.WHITE}{rationale}")
        print("-" * 60)

    print(f"\n{Fore.YELLOW}[UYARI] Bu bir yatırım tavsiyesi değildir. Her zaman kendi araştırmanızı yapın ve risk yönetimi uygulayın.")
    print("="*80 + "\n")


def report_results(analysis_results, profile_name, total_pairs_analyzed):
    """Bulunan sonuçları terminale detaylı bir şekilde raporlar."""
    
    print(f"{Fore.GREEN}\n[SONUÇ] {len(analysis_results)} uygun pair bulundu. Analiz edilen {total_pairs_analyzed} pair içinden.")

    # Kalite skoruna göre sırala
    sorted_results = sorted(analysis_results, key=lambda x: x['quality_score'], reverse=True)
    
    headers = [
        "Sıra", "Çift", "Profil", "Kalite Skoru", "Mevcut Z-Score", 
        "Sinyal Durumu", "Önerilen Kaldıraç", "Backtest Getirisi (%)", "Not/Sebep"
    ]
    
    table_data = []
    for i, result in enumerate(sorted_results):
        status = result.get('status', 'NO_SIGNAL')
        
        # Sinyal durumuna göre renklendirme
        if status == 'SIGNAL':
            signal_colored = f"{Fore.GREEN}{result['signal']}{Fore.RESET}"
            row_prefix = ""
        elif status == 'NEAR_MISS':
            signal_colored = f"{Fore.BLUE}{result['signal']}{Fore.RESET}"
            row_prefix = Fore.BLUE
        else:
            signal_colored = result['signal']
            row_prefix = ""

        table_data.append([
            f"{row_prefix}{i + 1}",
            f"{row_prefix}{'/'.join(result['pair'])}",
            f"{row_prefix}{profile_name}",
            f"{row_prefix}{result['quality_score']:.2f}",
            f"{row_prefix}{result['zscore']:.2f}",
            signal_colored,
            f"{row_prefix}{result['leverage']:.1f}x",
            f"{row_prefix}{result.get('backtest', {}).get('total_return_pct', 0):.2f}%",
            f"{row_prefix}{result.get('reason', '')}{Fore.RESET}"
        ])
        
    print(tabulate(table_data, headers=headers, tablefmt="grid"))
    print("\n" + "="*80)

# =============================================================================
# ANA ÇALIŞTIRICI
# =============================================================================

def main():
    """Ana analiz fonksiyonu. Tüm profilleri tarar ve sonuçları raporlar."""
    try:
        print("--- PAIRS_TRADE.main modülü çalıştırıldı. Analiz başlıyor... ---")
        
        # Her çalıştırmada en iyi sembolleri yeniden belirle
        print("Binance Futures exchange nesnesi oluşturuluyor...")
        exchange = get_futures_exchange()
        print("Exchange nesnesi oluşturuldu.")

        print(f"En yüksek hacimli ilk {TOP_N_SYMBOLS} sembol alınıyor...")
        symbols = get_top_futures_symbols(exchange, limit=TOP_N_SYMBOLS)

        print(f"{len(symbols)} sembol için fiyat verileri çekiliyor ({DAYS_OF_DATA} gün)...")
        price_data = fetch_price_data(exchange, symbols, days=DAYS_OF_DATA)
        print("Fiyat verileri başarıyla çekildi.")

        if price_data.shape[1] < 2:
            print(f"Analiz için yeterli sembol verisi bulunamadı ({price_data.shape[1]} adet). Mevcut semboller: {list(price_data.columns)}")

        # Profil Tarama
        profile_order = ["STRICT", "ENHANCED", "BALANCED", "AGGRESSIVE"]
        for profile_name in profile_order:
            print(f"\n{'='*40}\nANALİZ EDİLİYOR: {profile_name.upper()} PROFILI\n{'='*40}")
            profile = TRADING_PROFILES[profile_name]
            print(profile['description'])

            print(f"{len(symbols)} sembol için fiyat verileri çekiliyor ({DAYS_OF_DATA} gün)...")
            price_data = fetch_price_data(exchange, symbols, days=DAYS_OF_DATA)
            print("Fiyat verileri başarıyla çekildi.")

            if price_data.shape[1] < 2:
                print(f"Analiz için yeterli sembol verisi bulunamadı ({price_data.shape[1]} adet). Mevcut semboller: {list(price_data.columns)}")

            active_profile = TRADING_PROFILES[profile_name]
            pairs = [(symbols[i], symbols[j]) for i in range(len(symbols)) for j in range(i+1, len(symbols))]
            
            analysis_results = []
            
            # Analiz döngüsü için ilerleme çubuğu
            with tqdm(total=len(pairs), desc=f"{Fore.MAGENTA}Analiz Ediliyor ({profile_name})", unit=" pair") as pbar:
                for s1, s2 in pairs:
                    result = analyze_pair(price_data, s1, s2, active_profile)
                    if result:
                        analysis_results.append(result)
                    pbar.update(1)
            
            if analysis_results:
                print(f"\n{Fore.GREEN}[BASARILI] {profile_name} profilinde {len(analysis_results)} uygun pair bulundu.")
                skipped = profile_order[:profile_order.index(profile_name)]
                if skipped:
                    print(f"{Fore.YELLOW}[NOT] {', '.join(skipped)} profillerinde sonuç bulunamadı.")
                
                # Terminal raporlaması ve veritabanına kaydetme
                report_results(analysis_results, profile_name, len(pairs))
                print_actionable_summary(analysis_results, profile_name)
                
                print(f"\n{Fore.BLUE}[DB] Sonuçlar veritabanına kaydediliyor...")
                save_analysis_results(analysis_results, profile_name)
                print(f"{Fore.GREEN}[DB] Veritabanı güncellendi.")

                return # Başarılı olunca bitir

            print(f"{Fore.RED}[HATA] {profile_name} profilinde uygun pair bulunamadı.")

        print(f"\n{Fore.RED}[HATA] Tüm profiller denendi, hiçbirinde kriterlere uygun sonuç bulunamadı.")

    except Exception as e:
        # Traceback'i bir string olarak al ve yazdırılabilir hale getir
        tb_str = traceback.format_exc()
        sanitized_tb = tb_str.encode('ascii', 'ignore').decode('ascii')
        
        print(f"\n{Fore.RED}[HATA] GENEL HATA RAPORU:")
        print(sanitized_tb)
    finally:
        print(f"\n{Fore.CYAN}Analiz tamamlandı!")

if __name__ == "__main__":
    main()
