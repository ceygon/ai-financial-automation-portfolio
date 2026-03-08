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

# Modüllerden gerekli fonksiyonları ve değişkenleri import et
try:
    # Paket olarak çalıştırıldığında (python -m)
    from .config import TRADING_PROFILES, RESULTS_DIR, INITIAL_CAPITAL
    from .data_handler import get_futures_exchange, get_top_futures_symbols, fetch_price_data, fallback_symbols
    from .analysis import analyze_pair
except ImportError:
    # Doğrudan veya başka bir script'ten import edildiğinde
    from config import TRADING_PROFILES, RESULTS_DIR, INITIAL_CAPITAL
    from data_handler import get_futures_exchange, get_top_futures_symbols, fetch_price_data, fallback_symbols
    from analysis import analyze_pair


# Ayarlar
init(autoreset=True)
warnings.filterwarnings('ignore')

# =============================================================================
# RAPORLAMA FONKSİYONLARI
# =============================================================================

def print_detailed_analysis(results, profile_name):
    """Detaylı pair analizi ve işlem talimatları"""
    profile = TRADING_PROFILES[profile_name]
    print(f"\n{Fore.CYAN}{'='*100}\n{Fore.CYAN}📋 DETAYLI PAİR ANALİZİ VE İŞLEM TALİMATLARI ({profile_name} profili)\n{Fore.CYAN}{'='*100}")
    
    for i, result in enumerate(results[:3]): # En iyi 3 pair
        pair_name = f"{result['symbol1']}-{result['symbol2']}"
        print(f"\n{Fore.YELLOW}🔥 {i+1}. PAIR: {pair_name}\n{Fore.YELLOW}{'='*60}")
        
        # Seçilme Kriterleri
        print(f"{Fore.GREEN}✅ SEÇİLME KRİTERLERİ:")
        print(f"   📊 Korelasyon: {result['correlation']:.3f} (≥{profile['MIN_CORRELATION']} ✓)")
        print(f"   🔬 P-Value: {result['p_value']:.4f} (≤{profile['MAX_P_VALUE']} ✓)")
        print(f"   📈 Backtest Return: {result['backtest']['total_return']:+.1f}% (≥{profile['MIN_TOTAL_RETURN']}% ✓)")
        print(f"   🎯 Win Rate: {result['backtest']['win_rate']:.1f}% (≥{profile['MIN_WIN_RATE']}% ✓)")

        # Gelişmiş Analiz
        print(f"\n{Fore.MAGENTA}🔬 GELİŞMİŞ ANALİZ:")
        print(f"   🔗 Korelasyon Stabilitesi: {result.get('correlation_stability', 0):.2f}")
        print(f"   🔄 Mean Reversion Hızı: {result.get('mean_reversion_speed', 0):.2f}")
        print(f"   🏆 Kalite Skoru: {result.get('quality_score', 0):.1f}/100")

        # Anomali Uyarısı
        if result.get('anomaly_flag', False):
            print(f"\n{Fore.RED}⚠️  ANOMALİ UYARISI: {result['anomaly_reason']}")
        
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

def report_results(analysis_results, profile_name, total_pairs_analyzed):
    """Sonuçları özet tablo olarak yazdırır."""
    analysis_results.sort(key=lambda x: x.get('quality_score', 0), reverse=True)
    
    print(f"{Fore.GREEN}\n✅ {len(analysis_results)} uygun pair bulundu. Analiz edilen {total_pairs_analyzed} pair içinden.")
    
    anomaly_count = sum(1 for r in analysis_results if r.get('anomaly_flag', False))
    if anomaly_count > 0:
        print(f"{Fore.RED}⚠️  DİKKAT: {anomaly_count} pair'de anomali tespit edildi! (Yüksek getiri/düşük Sharpe vb.)")

    print(f"\n{Fore.CYAN}🏆 EN İYİ PAIRS ({profile_name} profili) - Kalite Skoruna Göre\n{Fore.CYAN}{'='*80}")
    
    headers = ["Sıra", "Pair", "Z-Score", "Korelasyon", "P-Value", "Backtest %", "Kalite", "Stabilite"]
    table_data = [[
        i+1, f"{r['symbol1']}-{r['symbol2']}", f"{r['current_zscore']:+.2f}",
        f"{r['correlation']:.3f}", f"{r['p_value']:.4f}", f"{r['backtest']['total_return']:+.1f}%",
        f"{r.get('quality_score', 0):.1f}/100", f"{r.get('correlation_stability', 0):.2f}"
    ] for i, r in enumerate(analysis_results[:10])]
    
    print(tabulate(table_data, headers=headers, tablefmt="grid"))
    
    print_detailed_analysis(analysis_results, profile_name)

# =============================================================================
# ANA ÇALIŞTIRICI
# =============================================================================

def main():
    """Ana program - Tüm süreci yönetir"""
    try:
        os.makedirs(RESULTS_DIR, exist_ok=True)
        use_dynamic_symbols = True # ADIM 2: Dinamik sembol seçimi ayarı
        
        print(f"\n{Fore.CYAN}{'='*80}\n{Fore.CYAN}🚀 ENHANCED PAIRS TRADING SIMULATOR (MODULAR) 🚀\n{Fore.CYAN}{'='*80}")
        
        # Veri Toplama
        exchange = get_futures_exchange()
        
        if use_dynamic_symbols:
            symbols = get_top_futures_symbols(exchange, limit=60)
        else:
            print(f"{Fore.YELLOW}ℹ️  Güvenli mod aktif: Sabit sembol listesi kullanılıyor.")
            symbols = fallback_symbols
            
        price_data = fetch_price_data(exchange, symbols, days=250)
        
        # Profil Tarama
        profile_order = ["STRICT", "ENHANCED", "BALANCED", "AGGRESSIVE"]
        for profile_name in profile_order:
            print(f"\n{Fore.CYAN}{'='*80}\n{Fore.CYAN}🔍 Profil deneniyor: {profile_name}")
            
            active_profile = TRADING_PROFILES[profile_name]
            pairs = [(symbols[i], symbols[j]) for i in range(len(symbols)) for j in range(i+1, len(symbols))]
            
            analysis_results = []
            for i, (s1, s2) in enumerate(pairs):
                if i % 200 == 0 and i > 0:
                    print(f"{Fore.YELLOW}⏳ İlerleme: {i}/{len(pairs)} pair analiz edildi ({profile_name})")
                
                result = analyze_pair(price_data, s1, s2, active_profile)
                if result:
                    analysis_results.append(result)
            
            if analysis_results:
                print(f"\n{Fore.GREEN}🎉 BAŞARILI! {profile_name} profilinde {len(analysis_results)} uygun pair bulundu.")
                skipped = profile_order[:profile_order.index(profile_name)]
                if skipped:
                    print(f"{Fore.YELLOW}ℹ️  Not: {', '.join(skipped)} profillerinde sonuç bulunamadı.")
                
                report_results(analysis_results, profile_name, len(pairs))
                return # Başarılı olunca bitir

            print(f"{Fore.RED}❌ {profile_name} profilinde uygun pair bulunamadı.")

        print(f"\n{Fore.RED}❌ Tüm profiller denendi, hiçbirinde kriterlere uygun sonuç bulunamadı.")

    except Exception as e:
        print(f"\n{Fore.RED}❌ GENEL HATA: {e}")
        traceback.print_exc()
    finally:
        print(f"\n{Fore.CYAN}🎉 Analiz tamamlandı!")

if __name__ == "__main__":
    main()
