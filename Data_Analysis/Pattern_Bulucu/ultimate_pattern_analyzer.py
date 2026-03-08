# ----------------------------------------------------------------------------
# |                      ULTIMATE CRYPTO PATTERN ANALYZER                    |
# |                      ----------------------------------                    |
# | Bu script, genel istatistiksel analizler ile spesifik hipotez testini  |
# | birleştiren güçlü bir kripto para patern bulucudur.                      |
# |                                                                          |
# | Özellikler:                                                              |
# |   - Genel Analiz: Aylık, mevsimsel ve trend istatistikleri.              |
# |   - Hipotez Testi: "Eğer X olursa, sonra Y olur mu?" analizi.            |
# |   - Profesyonel Raporlama: Renkli ve tablolu terminal çıktıları.         |
# |   - Güvenilir Veri: `ccxt` ile doğrudan Binance'ten veri çeker.          |
# |   - Veri Önbellekleme: API çağrılarını azaltmak için veriyi kaydeder.    |
# |   - İnteraktif Hipotez Seçimi: Kullanıcı kendi senaryolarını test eder.  |
# ----------------------------------------------------------------------------

import ccxt
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json
import os
from colorama import Fore, Style, init
from tabulate import tabulate
from collections import defaultdict
import warnings

warnings.filterwarnings('ignore')

# Colorama'yı başlat
init(autoreset=True)

class UltimatePatternAnalyzer:
    """
    Kapsamlı ve esnek bir kripto para patern analiz aracı.
    Genel istatistiksel analizler ile spesifik hipotez testini birleştirir.
    """
    def __init__(self):
        """Pattern Analyzer'ı başlat"""
        self.exchange = None
        self.data = None
        self.patterns = {}
        self.custom_event_results = None

        # Binance bağlantısı kur
        try:
            self.exchange = ccxt.binance({
                'enableRateLimit': True,
                'timeout': 30000,
            })
            print(Fore.GREEN + "✅ Binance bağlantısı başarılı")
        except Exception as e:
            print(Fore.RED + f"❌ Binance bağlantısı başarısız: {e}")
            raise

    def get_data_period(self):
        """Kullanıcıdan kaç yıllık veri istediğini sor"""
        print(f"\n{Fore.YELLOW}📅 Kaç yıllık geçmiş veriyi analiz etmek istiyorsunuz?{Style.RESET_ALL}")
        print("Öneriler:")
        print("  • 1 yıl  - Hızlı analiz, güncel trendler")
        print("  • 2 yıl  - Dengeli analiz")
        print("  • 3 yıl  - Detaylı pattern analizi (önerilen)")
        print("  • 5 yıl  - Kapsamlı uzun vadeli analiz")
        
        try:
            years = float(input("Yıl sayısı (1-5): "))
            if years < 0.5 or years > 5:
                raise ValueError
            days = int(years * 365)
            print(f"{Fore.GREEN}✅ {years} yıl ({days} gün) seçildi{Style.RESET_ALL}")
            return days
        except:
            print(Fore.YELLOW + "Geçersiz değer, 3 yıl (1095 gün) seçildi.")
            return 1095

    def fetch_historical_data(self, symbol, days):
        """Tarihsel veri çek veya cache'den yükle"""
        years = round(days / 365, 1)
        print(Fore.CYAN + f"📊 {symbol} için {years} yıllık ({days} günlük) tarihsel veri çekiliyor...")
        
        cache_dir = "Pattern_Bulucu_Cache"
        cache_file = os.path.join(cache_dir, f"cache_{symbol.replace('/', '_')}_{days}d.json")
        
        try:
            # Cache dosyası kontrolü
            if os.path.exists(cache_file):
                print(Fore.YELLOW + "📁 Cache'den veri yükleniyor...")
                self.data = pd.read_json(cache_file, orient='split')
                return True

            # API'dan veri çek
            since = int((datetime.now() - timedelta(days=days)).timestamp() * 1000)
            ohlcv = self.exchange.fetch_ohlcv(symbol, '1d', since=since, limit=days)
            
            if not ohlcv:
                print(Fore.RED + f"❌ {symbol} için veri bulunamadı")
                return False
            
            # DataFrame'e çevir ve işle
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['date'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('date', inplace=True)
            df.drop('timestamp', axis=1, inplace=True)
            
            # Temel özellikleri hesapla
            df['daily_return'] = df['close'].pct_change()
            df['month'] = df.index.month
            df['year'] = df.index.year
            df['week_of_year'] = df.index.isocalendar().week
            
            # Hareketli ortalamalar
            df['ma7'] = df['close'].rolling(window=7).mean()
            df['ma30'] = df['close'].rolling(window=30).mean()
            df['ma90'] = df['close'].rolling(window=90).mean()
            
            # Volatilite
            df['volatility_7d'] = df['daily_return'].rolling(window=7).std()
            df['volatility_30d'] = df['daily_return'].rolling(window=30).std()
            
            self.data = df
            
            # Cache'e kaydet
            os.makedirs(cache_dir, exist_ok=True)
            self.data.to_json(cache_file, orient='split')
            
            print(Fore.GREEN + f"✅ {len(df)} günlük veri başarıyla yüklendi ve cache'lendi.")
            return True
            
        except Exception as e:
            print(Fore.RED + f"❌ Veri çekme hatası: {e}")
            return False

    def analyze_monthly_patterns(self):
        """Aylık istatistiksel paternleri analiz et"""
        print(Fore.CYAN + "\n📅 Aylık pattern analizi yapılıyor...")
        monthly_returns = self.data['close'].resample('M').ffill().pct_change()
        
        stats = {}
        for month in range(1, 13):
            month_returns = monthly_returns[monthly_returns.index.month == month]
            if month_returns.empty:
                continue
            
            month_names = ['', 'Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık']
            
            stats[month_names[month]] = {
                'avg_return': month_returns.mean() * 100,
                'success_rate': (month_returns > 0).mean() * 100,
                'min_return': month_returns.min() * 100,
                'max_return': month_returns.max() * 100,
                'volatility': month_returns.std() * 100,
                'total_months': len(month_returns),
            }
        self.patterns['monthly'] = stats

    def analyze_seasonal_patterns(self):
        """Mevsimsel istatistiksel paternleri analiz et"""
        print(Fore.CYAN + "🍂 Mevsimsel pattern analizi yapılıyor...")
        
        def get_season(month):
            if month in [12, 1, 2]: return 'Kış'
            if month in [3, 4, 5]: return 'İlkbahar'
            if month in [6, 7, 8]: return 'Yaz'
            return 'Sonbahar'

        self.data['season'] = self.data['month'].apply(get_season)
        daily_returns = self.data.groupby('season')['daily_return']
        
        stats = {
            season: {
                'avg_daily_return': group.mean() * 100,
                'volatility': group.std() * 100,
                'positive_days_rate': (group > 0).mean() * 100,
                'best_day': group.max() * 100,
                'worst_day': group.min() * 100
            } for season, group in daily_returns
        }
        self.patterns['seasonal'] = stats

    def analyze_trend_patterns(self):
        """Trend geçiş paternlerini analiz et"""
        print(Fore.CYAN + "📈 Trend pattern analizi yapılıyor...")
        
        # Trend sınıflandırması
        def classify_trend(row):
            if pd.isna(row['ma7']) or pd.isna(row['ma30']):
                return 'Belirsiz'
            
            price = row['close']
            ma7 = row['ma7']
            ma30 = row['ma30']
            
            if price > ma7 > ma30:
                return 'Güçlü Yükseliş'
            elif price > ma7 and ma7 < ma30:
                return 'Zayıf Yükseliş'
            elif price < ma7 < ma30:
                return 'Güçlü Düşüş'
            elif price < ma7 and ma7 > ma30:
                return 'Zayıf Düşüş'
            else:
                return 'Yatay'
        
        self.data['trend'] = self.data.apply(classify_trend, axis=1)
        
        # Trend geçiş analizi
        prev_trend = None
        transition_count = defaultdict(int)
        
        for idx, row in self.data.iterrows():
            current_trend = row['trend']
            if prev_trend and prev_trend != current_trend:
                transition = f"{prev_trend} → {current_trend}"
                transition_count[transition] += 1
            prev_trend = current_trend
        
        self.patterns['trends'] = {
            'trend_distribution': self.data['trend'].value_counts().to_dict(),
            'trend_transitions': dict(transition_count)
        }

    def analyze_custom_event_pattern(self, condition_month, condition_return_threshold, outcome_period_days):
        """
        Spesifik "Eğer-Sonra" hipotezlerini test eder.
        Örnek: "Eğer Ocak'ta %5'ten fazla düşüş olursa, sonraki 60 gün ne olur?"

        Args:
            condition_month (int): Koşulun gerçekleşeceği ay (1-12).
            condition_return_threshold (float): Koşul için aylık getiri eşiği (örn: -0.05).
            outcome_period_days (int): Sonucun inceleneceği gün sayısı (örn: 60).
        """
        print(Fore.CYAN + f"\n✨ Özel Hipotez Testi: Ay {condition_month}, Getiri < {condition_return_threshold:.1%}, Sonuç Periyodu {outcome_period_days} gün")

        monthly_returns = self.data['close'].resample('M').ffill().pct_change()
        events = monthly_returns[(monthly_returns.index.month == condition_month) & (monthly_returns < condition_return_threshold)]
        
        results = []
        if events.empty:
            print(Fore.YELLOW + "Belirtilen koşulu sağlayan hiçbir olay bulunamadı.")
            self.custom_event_results = []
            return

        print(f"{Fore.GREEN}{len(events)} adet olay bulundu. Sonuçlar inceleniyor...")

        for event_date, event_return in events.items():
            outcome_start_date = event_date + pd.DateOffset(days=1)
            outcome_end_date = outcome_start_date + pd.DateOffset(days=outcome_period_days - 1)

            if outcome_end_date > self.data.index.max():
                continue

            outcome_data = self.data.loc[outcome_start_date:outcome_end_date]
            if outcome_data.empty:
                continue

            # Sonuç metriklerini hesapla
            outcome_total_return = (outcome_data['close'].iloc[-1] / outcome_data['close'].iloc[0] - 1) * 100
            outcome_volatility = outcome_data['daily_return'].std() * 100  # Yüzde olarak volatilite
            
            # Yatay piyasa tanımı: Volatilitenin belirli bir eşikten düşük olması (örn: günlük %2.5)
            is_sideways = outcome_volatility < 2.5
            
            # Max drawdown hesapla
            cumulative = (1 + outcome_data['daily_return']).cumprod()
            running_max = cumulative.expanding().max()
            drawdown = (cumulative / running_max - 1).min() * 100

            results.append({
                'Event Date': event_date.strftime('%Y-%m'),
                'Condition Return (%)': event_return * 100,
                'Outcome Period': f"{outcome_period_days} gün",
                'Outcome Return (%)': outcome_total_return,
                'Outcome Volatility (%)': outcome_volatility,
                'Max Drawdown (%)': drawdown,
                'Sideways?': 'EVET' if is_sideways else 'HAYIR'
            })
        
        self.custom_event_results = results

    def get_interactive_hypothesis(self):
        """Kullanıcıdan interaktif olarak hipotez parametrelerini al"""
        print(f"\n{Fore.YELLOW}🔬 ÖZEL HİPOTEZ TESTİ KURULUMU{Style.RESET_ALL}")
        print("Kendi hipotezinizi test edin!")
        
        # Ay seçimi
        print(f"\n{Fore.CYAN}1. Hangi ayı test etmek istiyorsunuz?{Style.RESET_ALL}")
        print("1-Ocak, 2-Şubat, 3-Mart, 4-Nisan, 5-Mayıs, 6-Haziran")
        print("7-Temmuz, 8-Ağustos, 9-Eylül, 10-Ekim, 11-Kasım, 12-Aralık")
        
        try:
            month = int(input("Ay (1-12): "))
            if month < 1 or month > 12:
                raise ValueError
        except:
            print(Fore.RED + "Geçersiz ay, Ocak (1) seçildi.")
            month = 1
        
        # Getiri eşiği
        print(f"\n{Fore.CYAN}2. Koşul: Bu ayda ne kadar düşüş olsun?{Style.RESET_ALL}")
        print("Örnek: -5 (yüzde -5 düşüş), -10 (yüzde -10 düşüş)")
        
        try:
            threshold_percent = float(input("Düşüş yüzdesi (-5, -10, vb): "))
            threshold = threshold_percent / 100
        except:
            print(Fore.RED + "Geçersiz değer, %5 düşüş seçildi.")
            threshold = -0.05
        
        # Sonuç periyodu
        print(f"\n{Fore.CYAN}3. Sonuç: Kaç gün sonrasına bakılsın?{Style.RESET_ALL}")
        print("Örnek: 30 (1 ay), 60 (2 ay), 90 (3 ay)")
        
        try:
            days = int(input("Gün sayısı: "))
            if days < 1:
                raise ValueError
        except:
            print(Fore.RED + "Geçersiz değer, 60 gün seçildi.")
            days = 60
        
        month_names = ['', 'Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık']
        print(f"\n{Fore.GREEN}✅ Hipotez: 'Eğer {month_names[month]} ayında %{abs(threshold*100):.0f}'ten fazla düşüş olursa, sonraki {days} gün ne olur?'{Style.RESET_ALL}")
        
        return month, threshold, days

    def find_significant_events(self):
        """Büyük fiyat hareketlerini ve sonuçlarını analiz et"""
        print(Fore.CYAN + "⚡ Büyük fiyat hareketleri analiz ediliyor...")
        
        # %5'ten büyük günlük hareketleri bul
        significant_moves = self.data[abs(self.data['daily_return']) > 0.05]
        
        events = []
        for idx, move in significant_moves.iterrows():
            # Sonraki 30 günü analiz et
            future_data = self.data[self.data.index > idx].head(30)
            
            if len(future_data) >= 30:
                future_return = (future_data['close'].iloc[-1] / move['close'] - 1) * 100
                
                events.append({
                    'date': idx.strftime('%Y-%m-%d'),
                    'move_percent': move['daily_return'] * 100,
                    'move_type': 'Düşüş' if move['daily_return'] < 0 else 'Yükseliş',
                    'future_30d_return': future_return,
                    'month': idx.month
                })
        
        self.patterns['significant_events'] = events

    def generate_report(self, symbol):
        """Tüm analiz sonuçlarını birleştirerek detaylı bir rapor oluşturur."""
        print(f"\n{Fore.YELLOW}{'='*90}{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}🔍 {symbol.upper()} | ULTIMATE PATTERN ANALYZER RAPORU{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}{'='*90}{Style.RESET_ALL}")
        
        # Veri özeti
        print(f"\n{Fore.MAGENTA}📊 VERİ ÖZETİ{Style.RESET_ALL}")
        print(f"Analiz Dönemi: {self.data.index[0].strftime('%d/%m/%Y')} - {self.data.index[-1].strftime('%d/%m/%Y')}")
        print(f"Toplam Gün: {len(self.data)}")
        print(f"Başlangıç Fiyatı: ${self.data['close'].iloc[0]:.2f}")
        print(f"Son Fiyat: ${self.data['close'].iloc[-1]:.2f}")
        total_return = ((self.data['close'].iloc[-1] / self.data['close'].iloc[0]) - 1) * 100
        print(f"Toplam Getiri: {Fore.GREEN if total_return > 0 else Fore.RED}{total_return:.2f}%{Style.RESET_ALL}")
        
        # --- 1. GENEL İSTATİSTİKSEL ANALİZLER ---
        print(f"\n{Fore.MAGENTA}--- 1. GENEL İSTATİSTİKSEL ANALİZLER ---{Style.RESET_ALL}")
        
        if 'monthly' in self.patterns:
            print(f"\n{Fore.CYAN}📅 AYLIK PERFORMANS{Style.RESET_ALL}")
            monthly_table = [[
                month, f"{stats['avg_return']:.2f}%", f"{stats['success_rate']:.1f}%", 
                f"{stats['min_return']:.2f}%", f"{stats['max_return']:.2f}%", f"{stats['volatility']:.2f}%"
            ] for month, stats in self.patterns['monthly'].items()]
            print(tabulate(monthly_table, headers=["Ay", "Ort. Getiri", "Başarı Oranı", "En Kötü", "En İyi", "Volatilite"], tablefmt="grid"))
            
            # En iyi ve en kötü aylar
            best_month = max(self.patterns['monthly'].items(), key=lambda x: x[1]['avg_return'])
            worst_month = min(self.patterns['monthly'].items(), key=lambda x: x[1]['avg_return'])
            
            print(f"\n{Fore.GREEN}🏆 En İyi Ay: {best_month[0]} (Ort. %{best_month[1]['avg_return']:.2f}){Style.RESET_ALL}")
            print(f"{Fore.RED}📉 En Kötü Ay: {worst_month[0]} (Ort. %{worst_month[1]['avg_return']:.2f}){Style.RESET_ALL}")

        if 'seasonal' in self.patterns:
            print(f"\n{Fore.CYAN}🍂 MEVSİMSEL PERFORMANS{Style.RESET_ALL}")
            seasonal_table = [[
                season, f"{stats['avg_daily_return']:.3f}%", f"{stats['positive_days_rate']:.1f}%", 
                f"{stats['volatility']:.3f}%", f"{stats['best_day']:.2f}%", f"{stats['worst_day']:.2f}%"
            ] for season, stats in self.patterns['seasonal'].items()]
            print(tabulate(seasonal_table, headers=["Mevsim", "Günlük Ort.", "Pozitif Gün %", "Volatilite", "En İyi Gün", "En Kötü Gün"], tablefmt="grid"))

        # Trend analizi
        if 'trends' in self.patterns:
            print(f"\n{Fore.CYAN}📈 TREND DAĞILIMI{Style.RESET_ALL}")
            trend_table = [[trend, count] for trend, count in self.patterns['trends']['trend_distribution'].items()]
            print(tabulate(trend_table, headers=["Trend Tipi", "Gün Sayısı"], tablefmt="grid"))
        
        # --- 2. ÖZEL HİPOTEZ TESTİ SONUÇLARI ---
        print(f"\n{Fore.MAGENTA}--- 2. ÖZEL HİPOTEZ TESTİ SONUÇLARI ---{Style.RESET_ALL}")
        if self.custom_event_results is not None:
            if not self.custom_event_results:
                 print(Fore.YELLOW + "Bu hipotez için test edilecek olay bulunamadı.")
            else:
                summary_df = pd.DataFrame(self.custom_event_results)
                headers = [col.replace(' (%)', ' %') for col in summary_df.columns]
                print(tabulate(summary_df, headers=headers, tablefmt="grid", floatfmt=".2f"))

                # Özet istatistikler
                avg_outcome_return = summary_df['Outcome Return (%)'].mean()
                avg_outcome_volatility = summary_df['Outcome Volatility (%)'].mean()
                avg_drawdown = summary_df['Max Drawdown (%)'].mean()
                sideways_rate = (summary_df['Sideways?'] == 'EVET').mean() * 100
                
                print("\n" + Fore.YELLOW + "🎯 Hipotez Özeti:")
                print(f"  - Olay {len(summary_df)} kez gerçekleşti.")
                print(f"  - Ortalama Sonuç Getirisi: {Fore.GREEN if avg_outcome_return > 0 else Fore.RED}{avg_outcome_return:.2f}%{Style.RESET_ALL}")
                print(f"  - Ortalama Sonuç Volatilitesi: {avg_outcome_volatility:.2f}%")
                print(f"  - Ortalama Max Düşüş: {Fore.RED}{avg_drawdown:.2f}%{Style.RESET_ALL}")
                print(f"  - Yatay Seyir Oranı (%2.5 vol. eşiğine göre): {sideways_rate:.1f}%")
                
                # Performans değerlendirmesi
                positive_outcomes = (summary_df['Outcome Return (%)'] > 0).sum()
                print(f"  - Pozitif Sonuç Oranı: {(positive_outcomes/len(summary_df)*100):.1f}%")

        # Büyük hareketler analizi
        if 'significant_events' in self.patterns:
            print(f"\n{Fore.CYAN}⚡ BÜYÜK HAREKET ANALİZİ (Son 10 Olay){Style.RESET_ALL}")
            recent_events = self.patterns['significant_events'][-10:]
            events_table = [[
                event['date'], f"{event['move_percent']:.2f}%", 
                event['move_type'], f"{event['future_30d_return']:.2f}%"
            ] for event in recent_events]
            print(tabulate(events_table, headers=["Tarih", "Hareket %", "Tip", "30 Gün Sonuç"], tablefmt="grid"))

        # Öneriler ve yorumlar bölümü
        self.generate_insights_and_recommendations(symbol)
        
        print(f"\n{Fore.GREEN}{'='*40} ANALİZ TAMAMLANDI {'='*40}{Style.RESET_ALL}")

    def generate_insights_and_recommendations(self, symbol):
        """Analiz sonuçlarına dayalı öneriler ve yorumlar"""
        print(f"\n{Fore.MAGENTA}--- 3. ÖNERILER VE YORUMLAR ---{Style.RESET_ALL}")
        
        if 'monthly' not in self.patterns:
            return
            
        monthly_stats = self.patterns['monthly']
        
        # En iyi ve en kötü ayları belirle
        best_months = sorted(monthly_stats.items(), key=lambda x: x[1]['avg_return'], reverse=True)
        worst_months = sorted(monthly_stats.items(), key=lambda x: x[1]['avg_return'])
        
        # Tutarlı performans gösteren aylar
        consistent_positive = [month for month, stats in monthly_stats.items() 
                             if stats['success_rate'] >= 70 and stats['avg_return'] > 0]
        consistent_negative = [month for month, stats in monthly_stats.items() 
                             if stats['success_rate'] <= 30 or stats['avg_return'] < -3]
        
        print(f"\n{Fore.CYAN}💡 PATTERN-BASED ÖNERİLER:{Style.RESET_ALL}")
        
        # Yatırım stratejisi önerileri
        if consistent_positive:
            print(f"{Fore.GREEN}✅ Güçlü Alım Dönemleri:{Style.RESET_ALL}")
            for month in consistent_positive[:3]:  # En iyi 3
                stats = monthly_stats[month]
                print(f"   📈 {month}: Ort. %{stats['avg_return']:.1f} getiri, %{stats['success_rate']:.0f} başarı oranı")
            print(f"   💰 Strateji: Bu aylarda DCA (Dollar Cost Averaging) ya da toplu alım düşünülebilir.")
        
        if consistent_negative:
            print(f"\n{Fore.RED}⚠️ Dikkatli Olunması Gereken Dönemler:{Style.RESET_ALL}")
            for month in consistent_negative[:2]:  # En kötü 2
                stats = monthly_stats[month]
                print(f"   📉 {month}: Ort. %{stats['avg_return']:.1f} getiri, %{stats['success_rate']:.0f} başarı oranı")
            print(f"   🛡️ Strateji: Bu aylarda pozisyon azaltma veya kâr realizasyonu düşünülebilir.")
        
        # Volatilite analizi
        high_vol_months = [month for month, stats in monthly_stats.items() 
                          if stats.get('volatility', 0) > 25]
        
        if high_vol_months:
            print(f"\n{Fore.YELLOW}🎢 Yüksek Volatilite Dönemleri:{Style.RESET_ALL}")
            for month in high_vol_months[:3]:
                vol = monthly_stats[month]['volatility']
                print(f"   ⚡ {month}: %{vol:.1f} volatilite")
            print(f"   📊 Strateji: Bu dönemlerde risk yönetimi kritik. Stop-loss kullanımı önerilir.")
        
        # Mevsimsel öneriler
        if 'seasonal' in self.patterns:
            seasonal_stats = self.patterns['seasonal']
            best_season = max(seasonal_stats.items(), key=lambda x: x[1]['avg_daily_return'])
            worst_season = min(seasonal_stats.items(), key=lambda x: x[1]['avg_daily_return'])
            
            print(f"\n{Fore.CYAN}🍂 MEVSİMSEL STRATEJİ:{Style.RESET_ALL}")
            print(f"   🏆 En İyi Mevsim: {best_season[0]} (günlük ort. %{best_season[1]['avg_daily_return']:.3f})")
            print(f"   📉 En Zor Mevsim: {worst_season[0]} (günlük ort. %{worst_season[1]['avg_daily_return']:.3f})")
        
        # Risk profili
        print(f"\n{Fore.CYAN}🎯 RİSK PROFİLİ VE TAVSİYELER:{Style.RESET_ALL}")
        
        total_positive_months = sum(1 for stats in monthly_stats.values() if stats['avg_return'] > 0)
        total_months = len(monthly_stats)
        success_rate = (total_positive_months / total_months) * 100
        
        if success_rate >= 70:
            risk_level = "DÜŞÜK"
            risk_color = Fore.GREEN
            advice = "Uzun vadeli HODL stratejisi uygun. DCA ile pozisyon büyütme düşünülebilir."
        elif success_rate >= 50:
            risk_level = "ORTA"
            risk_color = Fore.YELLOW
            advice = "Dengeli yaklaşım. Teknik analiz ile giriş-çıkış zamanlaması önemli."
        else:
            risk_level = "YÜKSEK"
            risk_color = Fore.RED
            advice = "Dikkatli pozisyon alma. Kısa vadeli işlemler ve sıkı stop-loss gerekli."
        
        print(f"   📊 Genel Başarı Oranı: %{success_rate:.1f}")
        print(f"   🎚️ Risk Seviyesi: {risk_color}{risk_level}{Style.RESET_ALL}")
        print(f"   💡 Tavsiye: {advice}")
        
        # Hipotez testi açıklaması
        print(f"\n{Fore.CYAN}🔬 HİPOTEZ TESTİ NEDİR?{Style.RESET_ALL}")
        print("Hipotez testi, 'Eğer X olursa, sonra Y olur mu?' sorusunu yanıtlar.")
        print("Örnekler:")
        print("  • 'Eğer Mart'ta %8+ düşüş olursa, sonraki 60 gün toparlanma var mı?'")
        print("  • 'Eğer Aralık'ta %15+ yükseliş olursa, sonraki ay düşüş mü yaşanır?'")
        print("  • 'Eğer büyük düşüş olursa, ne kadar sürede eski seviyeye döner?'")
        print(f"{Fore.YELLOW}Bu test ile geçmiş verilere dayalı gelecek tahminleri yapabilirsiniz!{Style.RESET_ALL}")
        
        # Son tavsiyeler
        print(f"\n{Fore.MAGENTA}⭐ GENEL TAVSİYELER:{Style.RESET_ALL}")
        print("1. 📊 Bu analiz geçmiş verilere dayanır, gelecek garanti değildir")
        print("2. 💼 Portföy çeşitlendirmesi her zaman önemlidir")
        print("3. 🎯 Sadece kaybetmeyi göze alabileceğiniz miktarla yatırım yapın")
        print("4. 📈 Uzun vadeli perspektif ile yaklaşın")
        print("5. 🔄 Düzenli analiz tekrarı ile güncel kalın")

def main():
    """Ana program akışı"""
    print(Fore.GREEN + "✨ Ultimate Crypto Pattern Analyzer'a Hoş Geldiniz! ✨" + Style.RESET_ALL)
    print("="*60)
    
    symbol = input(f"{Fore.YELLOW}Lütfen analiz edilecek coin sembolünü girin (örn: BTC/USDT): {Style.RESET_ALL}").strip().upper()
    
    # USDT eklemeyi otomatikleştir
    if not ('/' in symbol or symbol.endswith('USDT')):
        symbol += '/USDT'
    elif not '/' in symbol and symbol.endswith('USDT'):
        symbol = symbol[:-4] + '/USDT'
    
    try:
        analyzer = UltimatePatternAnalyzer()
        
        # Veri periyodu seçimi
        days = analyzer.get_data_period()
        
        if not analyzer.fetch_historical_data(symbol, days):
            return

        # 1. Genel Analizleri Çalıştır
        analyzer.analyze_monthly_patterns()
        analyzer.analyze_seasonal_patterns()
        analyzer.analyze_trend_patterns()
        analyzer.find_significant_events()
        
        # 2. Hipotez testi seçimi
        print(f"\n{Fore.YELLOW}Hipotez testi yapmak istiyor musunuz? (e/h): {Style.RESET_ALL}", end="")
        if input().lower().startswith('e'):
            condition_month, condition_return_threshold, outcome_period_days = analyzer.get_interactive_hypothesis()
            analyzer.analyze_custom_event_pattern(condition_month, condition_return_threshold, outcome_period_days)
        else:
            print(Fore.CYAN + "Hipotez testi atlandı, genel analiz raporu gösteriliyor.")
        
        # 3. Raporu Oluştur
        analyzer.generate_report(symbol)
        
    except KeyboardInterrupt:
        print(Fore.YELLOW + "\nProgram kullanıcı tarafından durduruldu.")
    except Exception as e:
        print(Fore.RED + f"\n❌ Beklenmedik bir hata oluştu: {e}")

if __name__ == "__main__":
    main()
