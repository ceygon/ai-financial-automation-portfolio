"""
Kripto Para Pattern Bulucu

Bu program, kripto paraların tarihsel verilerini analiz ederek
tekrar eden paternleri tespit eder.

Özellikler:
1. Tarihsel Veri Analizi
   - Son 3 yıl günlük fiyat verileri
   - Aylık, mevsimsel trend analizi
   - Yıllık karşılaştırmalar

2. Pattern Tespiti
   - Aylık fiyat hareketleri
   - Düşüş/yükseliş/yatay trendler
   - Tekrar eden davranış kalıpları

3. İstatistiksel Analiz
   - Ortalama getiriler
   - Volatilite analizi
   - Başarı oranları

4. Raporlama
   - Detaylı pattern raporları
   - Öngörülebilir trendler
   - Risk analizi

Kullanım:
1. Programı çalıştırın
2. Analiz etmek istediğiniz kripto parayı seçin
3. Pattern analiz sonuçlarını inceleyin
"""

import ccxt
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import time
import json
import os
from colorama import Fore, Style, init
from tabulate import tabulate
import matplotlib.pyplot as plt
import seaborn as sns
from collections import defaultdict
import warnings
warnings.filterwarnings('ignore')

# Colorama başlat
init()

class CryptoPatternAnalyzer:
    def __init__(self):
        """Pattern Analyzer'ı başlat"""
        self.exchange = None
        self.data = None
        self.patterns = {}
        self.results = {}
        
        # Binance bağlantısı kur
        try:
            self.exchange = ccxt.binance({
                'enableRateLimit': True,
                'timeout': 30000,
            })
            print(Fore.GREEN + "✅ Binance bağlantısı başarılı" + Style.RESET_ALL)
        except Exception as e:
            print(Fore.RED + f"❌ Binance bağlantısı başarısız: {e}" + Style.RESET_ALL)
            raise

    def fetch_historical_data(self, symbol, days=1095):  # 3 yıl
        """Tarihsel veri çek"""
        print(Fore.CYAN + f"📊 {symbol} için {days} günlük tarihsel veri çekiliyor..." + Style.RESET_ALL)
        
        try:
            # Cache dosyası kontrolü
            cache_file = f"Pattern_Bulucu/cache_{symbol}_{days}d.json"
            if os.path.exists(cache_file):
                print(Fore.YELLOW + "📁 Cache'den veri yükleniyor..." + Style.RESET_ALL)
                with open(cache_file, 'r') as f:
                    data = json.load(f)
                    self.data = pd.DataFrame(data)
                    self.data['date'] = pd.to_datetime(self.data['date'])
                    self.data.set_index('date', inplace=True)
                    return True

            # API'dan veri çek
            since = int((datetime.now() - timedelta(days=days)).timestamp() * 1000)
            ohlcv = self.exchange.fetch_ohlcv(symbol, '1d', since=since, limit=days)
            
            if not ohlcv:
                print(Fore.RED + f"❌ {symbol} için veri bulunamadı" + Style.RESET_ALL)
                return False
            
            # DataFrame'e çevir
            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['date'] = pd.to_datetime(df['timestamp'], unit='ms')
            df.set_index('date', inplace=True)
            df.drop('timestamp', axis=1, inplace=True)
            
            # Ekstra hesaplamalar
            df['daily_return'] = df['close'].pct_change()
            df['volatility'] = df['daily_return'].rolling(window=7).std()
            df['month'] = df.index.month
            df['year'] = df.index.year
            df['week_of_year'] = df.index.isocalendar().week
            df['day_of_year'] = df.index.dayofyear
            
            self.data = df
            
            # Cache'e kaydet
            os.makedirs("Pattern_Bulucu", exist_ok=True)
            cache_data = df.reset_index().to_dict('records')
            with open(cache_file, 'w') as f:
                json.dump(cache_data, f, default=str)
            
            print(Fore.GREEN + f"✅ {len(df)} günlük veri başarıyla yüklendi" + Style.RESET_ALL)
            return True
            
        except Exception as e:
            print(Fore.RED + f"❌ Veri çekme hatası: {e}" + Style.RESET_ALL)
            return False

    def analyze_monthly_patterns(self):
        """Aylık paternleri analiz et"""
        print(Fore.CYAN + "📅 Aylık pattern analizi yapılıyor..." + Style.RESET_ALL)
        
        monthly_stats = {}
        
        for month in range(1, 13):
            month_data = self.data[self.data['month'] == month]
            
            if len(month_data) < 5:  # Yeterli veri yoksa atla
                continue
                
            # Aylık getiri hesapla
            monthly_returns = []
            for year in month_data['year'].unique():
                year_month_data = month_data[month_data['year'] == year]
                if len(year_month_data) > 0:
                    month_return = (year_month_data['close'].iloc[-1] / year_month_data['close'].iloc[0] - 1) * 100
                    monthly_returns.append(month_return)
            
            if monthly_returns:
                month_names = ['', 'Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran',
                              'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık']
                
                monthly_stats[month_names[month]] = {
                    'avg_return': np.mean(monthly_returns),
                    'min_return': np.min(monthly_returns),
                    'max_return': np.max(monthly_returns),
                    'positive_months': sum(1 for r in monthly_returns if r > 0),
                    'total_months': len(monthly_returns),
                    'success_rate': (sum(1 for r in monthly_returns if r > 0) / len(monthly_returns)) * 100,
                    'volatility': np.std(monthly_returns),
                    'returns': monthly_returns
                }
        
        self.patterns['monthly'] = monthly_stats
        return monthly_stats

    def analyze_trend_patterns(self):
        """Trend paternlerini analiz et"""
        print(Fore.CYAN + "📈 Trend pattern analizi yapılıyor..." + Style.RESET_ALL)
        
        # 7 günlük hareketli ortalama ile trend belirle
        self.data['ma7'] = self.data['close'].rolling(window=7).mean()
        self.data['ma30'] = self.data['close'].rolling(window=30).mean()
        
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
        trend_transitions = {}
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
        
        return self.patterns['trends']

    def analyze_seasonal_patterns(self):
        """Mevsimsel paternleri analiz et"""
        print(Fore.CYAN + "🍂 Mevsimsel pattern analizi yapılıyor..." + Style.RESET_ALL)
        
        # Mevsim tanımla
        def get_season(month):
            if month in [12, 1, 2]:
                return 'Kış'
            elif month in [3, 4, 5]:
                return 'İlkbahar'
            elif month in [6, 7, 8]:
                return 'Yaz'
            else:
                return 'Sonbahar'
        
        self.data['season'] = self.data['month'].apply(get_season)
        
        seasonal_stats = {}
        for season in ['Kış', 'İlkbahar', 'Yaz', 'Sonbahar']:
            season_data = self.data[self.data['season'] == season]
            
            if len(season_data) > 0:
                seasonal_stats[season] = {
                    'avg_return': season_data['daily_return'].mean() * 100,
                    'volatility': season_data['daily_return'].std() * 100,
                    'best_day': season_data['daily_return'].max() * 100,
                    'worst_day': season_data['daily_return'].min() * 100,
                    'positive_days': (season_data['daily_return'] > 0).sum(),
                    'total_days': len(season_data)
                }
        
        self.patterns['seasonal'] = seasonal_stats
        return seasonal_stats

    def find_recurring_patterns(self):
        """Tekrar eden paternleri bul"""
        print(Fore.CYAN + "🔄 Tekrar eden paternler aranıyor..." + Style.RESET_ALL)
        
        patterns_found = []
        
        # Büyük hareketleri tespit et
        significant_moves = self.data[abs(self.data['daily_return']) > 0.05]  # %5'ten büyük hareketler
        
        for idx, move in significant_moves.iterrows():
            move_date = idx
            move_return = move['daily_return'] * 100
            
            # Bu hareketin sonrasında ne oldu?
            future_data = self.data[self.data.index > move_date].head(30)  # Sonraki 30 gün
            
            if len(future_data) >= 30:
                # 30 günlük performans
                future_return = (future_data['close'].iloc[-1] / move['close'] - 1) * 100
                
                patterns_found.append({
                    'date': move_date,
                    'move': move_return,
                    'month': move_date.month,
                    'year': move_date.year,
                    'future_30d_return': future_return,
                    'trend_after': 'Pozitif' if future_return > 0 else 'Negatif'
                })
        
        self.patterns['recurring'] = patterns_found
        return patterns_found

    def generate_report(self, symbol):
        """Detaylı rapor oluştur"""
        print(Fore.GREEN + "📋 Pattern analiz raporu hazırlanıyor..." + Style.RESET_ALL)
        
        print(f"\n{Fore.YELLOW}{'='*80}{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}🔍 {symbol} PATTERN ANALİZ RAPORU{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}{'='*80}{Style.RESET_ALL}")
        
        # Veri özeti
        print(f"\n{Fore.CYAN}📊 VERİ ÖZETİ:{Style.RESET_ALL}")
        print(f"Analiz Dönemi: {self.data.index[0].strftime('%d/%m/%Y')} - {self.data.index[-1].strftime('%d/%m/%Y')}")
        print(f"Toplam Gün: {len(self.data)}")
        print(f"Başlangıç Fiyatı: ${self.data['close'].iloc[0]:.2f}")
        print(f"Son Fiyat: ${self.data['close'].iloc[-1]:.2f}")
        print(f"Toplam Getiri: {((self.data['close'].iloc[-1] / self.data['close'].iloc[0]) - 1) * 100:.2f}%")
        
        # Aylık pattern sonuçları
        if 'monthly' in self.patterns:
            print(f"\n{Fore.CYAN}📅 AYLIK PATTERN ANALİZİ:{Style.RESET_ALL}")
            
            monthly_table = []
            for month, stats in self.patterns['monthly'].items():
                monthly_table.append([
                    month,
                    f"{stats['avg_return']:.2f}%",
                    f"{stats['success_rate']:.1f}%",
                    f"{stats['min_return']:.2f}%",
                    f"{stats['max_return']:.2f}%",
                    f"{stats['total_months']} yıl"
                ])
            
            headers = ["Ay", "Ort. Getiri", "Başarı Oranı", "En Kötü", "En İyi", "Veri"]
            print(tabulate(monthly_table, headers=headers, tablefmt="grid"))
            
            # En iyi ve en kötü aylar
            best_month = max(self.patterns['monthly'].items(), key=lambda x: x[1]['avg_return'])
            worst_month = min(self.patterns['monthly'].items(), key=lambda x: x[1]['avg_return'])
            
            print(f"\n{Fore.GREEN}🏆 En İyi Ay: {best_month[0]} (Ort. %{best_month[1]['avg_return']:.2f}){Style.RESET_ALL}")
            print(f"{Fore.RED}📉 En Kötü Ay: {worst_month[0]} (Ort. %{worst_month[1]['avg_return']:.2f}){Style.RESET_ALL}")
        
        # Mevsimsel analiz
        if 'seasonal' in self.patterns:
            print(f"\n{Fore.CYAN}🍂 MEVSİMSEL PATTERN ANALİZİ:{Style.RESET_ALL}")
            
            seasonal_table = []
            for season, stats in self.patterns['seasonal'].items():
                seasonal_table.append([
                    season,
                    f"{stats['avg_return']:.3f}%",
                    f"{(stats['positive_days']/stats['total_days']*100):.1f}%",
                    f"{stats['volatility']:.3f}%",
                    f"{stats['best_day']:.2f}%",
                    f"{stats['worst_day']:.2f}%"
                ])
            
            headers = ["Mevsim", "Günlük Ort.", "Pozitif Gün %", "Volatilite", "En İyi Gün", "En Kötü Gün"]
            print(tabulate(seasonal_table, headers=headers, tablefmt="grid"))
        
        # Önemli bulgular
        print(f"\n{Fore.YELLOW}💡 ÖNEMLİ BULGULAR:{Style.RESET_ALL}")
        
        if 'monthly' in self.patterns:
            # En tutarlı pozitif aylar
            consistent_months = [month for month, stats in self.patterns['monthly'].items() 
                               if stats['success_rate'] >= 70]
            if consistent_months:
                print(f"✅ Tutarlı pozitif aylar: {', '.join(consistent_months)}")
            
            # Risk uyarıları
            risky_months = [month for month, stats in self.patterns['monthly'].items() 
                           if stats['avg_return'] < -5]
            if risky_months:
                print(f"⚠️ Riskli aylar: {', '.join(risky_months)}")
        
        print(f"\n{Fore.GREEN}✅ Analiz tamamlandı!{Style.RESET_ALL}")

def main():
    """Ana program"""
    print(Fore.GREEN + "🔍 Kripto Para Pattern Bulucu" + Style.RESET_ALL)
    print(Fore.GREEN + "================================" + Style.RESET_ALL)
    
    # Kullanıcıdan coin seçimini al
    print(f"\n{Fore.YELLOW}Hangi kripto paranın pattern analizini yapmak istiyorsunuz?{Style.RESET_ALL}")
    print("Örnekler: BTCUSDT, ETHUSDT, ADAUSDT, PAXGUSDT, SOLUSDT")
    
    symbol = input("Coin sembolü: ").strip().upper()
    if not symbol.endswith('USDT'):
        symbol += 'USDT'
    
    try:
        # Analyzer'ı başlat
        analyzer = CryptoPatternAnalyzer()
        
        # Veriyi çek
        if not analyzer.fetch_historical_data(symbol):
            print(Fore.RED + "Veri çekilemedi, program sonlandırılıyor." + Style.RESET_ALL)
            return
        
        # Analizleri yap
        analyzer.analyze_monthly_patterns()
        analyzer.analyze_seasonal_patterns()
        analyzer.analyze_trend_patterns()
        analyzer.find_recurring_patterns()
        
        # Raporu oluştur
        analyzer.generate_report(symbol)
        
    except KeyboardInterrupt:
        print(Fore.YELLOW + "\nProgram kullanıcı tarafından durduruldu." + Style.RESET_ALL)
    except Exception as e:
        print(Fore.RED + f"Hata oluştu: {e}" + Style.RESET_ALL)

if __name__ == "__main__":
    main()
