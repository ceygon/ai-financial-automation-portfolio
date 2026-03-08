import ccxt
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from statsmodels.tsa.stattools import coint
import datetime
import warnings
from tabulate import tabulate
from colorama import Fore, Back, Style, init
import os
warnings.filterwarnings('ignore')

# Colorama'yı başlat
init()

# Sonuçlar için klasör oluştur
results_dir = "resultsabacus"
os.makedirs(results_dir, exist_ok=True)

# Binance bağlantısı (API anahtarı olmadan)
exchange = ccxt.binance({
    'enableRateLimit': True,
})

# Sadece Futures piyasasında işlem gören coinleri alma
def get_futures_symbols(exchange, limit=25):
    try:
        # Futures piyasasını kullanmak için
        futures_exchange = ccxt.binance({
            'enableRateLimit': True,
            'options': {
                'defaultType': 'future',  # Futures piyasasını kullan
            }
        })

        # Futures marketleri yükle
        futures_markets = futures_exchange.load_markets()

        # Perpetual kontratları filtrele (USDT çiftleri)
        perpetual_symbols = []
        for symbol in futures_markets:
            if symbol.endswith('/USDT:USDT') and 'PERP' in futures_markets[symbol].get('info', {}).get('contractType', ''):
                base_symbol = symbol.split('/')[0]
                perpetual_symbols.append(base_symbol)

        # Tickers'ı al ve hacme göre sırala
        tickers = futures_exchange.fetch_tickers()

        volumes = []
        for symbol, ticker in tickers.items():
            if symbol.endswith('/USDT:USDT'):
                base_currency = symbol.split('/')[0]
                if base_currency in perpetual_symbols:
                    volumes.append({
                        'symbol': base_currency,
                        'volume': ticker['quoteVolume'] if 'quoteVolume' in ticker and ticker['quoteVolume'] else 0
                    })

        volumes.sort(key=lambda x: x['volume'], reverse=True)
        return [v['symbol'] for v in volumes[:limit]]
    except Exception as e:
        print(f"Hata: Futures sembolleri alınamadı - {e}")
        # Hata durumunda en popüler futures coinleri manuel olarak döndür
        return ['BTC', 'ETH', 'BNB', 'SOL', 'XRP', 'ADA', 'DOGE', 'AVAX', 'DOT', 'MATIC',
                'LINK', 'LTC', 'UNI', 'ATOM', 'ETC', 'XLM', 'BCH', 'NEAR', 'FIL', 'VET',
                'ALGO', 'ICP', 'APE', 'SAND', 'MANA']

# Kullanıcıdan gün sayısını alma
days = int(input("Kaç günlük veri analiz edilsin? (örn: 200): "))

# Tarih hesaplama
since = int((datetime.datetime.now() - datetime.timedelta(days=days)).timestamp() * 1000)

# Futures piyasasında işlem gören coinleri al
top_symbols = get_futures_symbols(exchange, limit=25)
print(f"Futures piyasasında işlem gören en yüksek hacimli 25 coin: {', '.join(top_symbols)}")

# Futures veri çekme ve işleme
pairs_data = {}
futures_exchange = ccxt.binance({
    'enableRateLimit': True,
    'options': {
        'defaultType': 'future',  # Futures piyasasını kullan
    }
})

for symbol in top_symbols:
    try:
        print(f"{symbol}/USDT futures verileri çekiliyor...")
        ohlcv = futures_exchange.fetch_ohlcv(f'{symbol}/USDT:USDT', '1d', since)
        df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df.set_index('timestamp', inplace=True)
        pairs_data[symbol] = df['close']
    except Exception as e:
        print(f"Hata: {symbol} futures verisi çekilemedi - {e}")

# Veri çerçevesini oluştur
price_data = pd.DataFrame(pairs_data)

# Eksik verileri doldur
price_data = price_data.fillna(method='ffill').fillna(method='bfill')

# Sonsuz değerleri temizle
price_data = price_data.replace([np.inf, -np.inf], np.nan).dropna()

# Veri kontrolü
if price_data.empty or price_data.shape[0] < 30:
    print("Yeterli veri yok veya veriler geçersiz. Lütfen daha uzun bir süre seçin.")
    exit()

print(f"Veri boyutu: {price_data.shape}")

# Korelasyon matrisi oluştur ve kaydet
plt.figure(figsize=(16, 14))
corr_matrix = price_data.corr()
mask = np.triu(np.ones_like(corr_matrix, dtype=bool))
sns.heatmap(corr_matrix, mask=mask, annot=True, cmap='coolwarm', fmt=".2f", linewidths=0.5)
plt.title('Futures Coinleri Korelasyon Matrisi', fontsize=16)
plt.tight_layout()
plt.savefig(f"{results_dir}/korelasyon_matrisi.png", dpi=300, bbox_inches='tight')
plt.close()

# Tüm olası ikilileri oluştur
pairs = []
for i in range(len(price_data.columns)):
    for j in range(i+1, len(price_data.columns)):
        pairs.append((price_data.columns[i], price_data.columns[j]))

# Pairs trading analizi
results = []

for pair in pairs:
    symbol1, symbol2 = pair

    try:
        # Verileri al
        S1 = price_data[symbol1].values
        S2 = price_data[symbol2].values

        # Veri kontrolü
        if np.isnan(S1).any() or np.isnan(S2).any() or np.isinf(S1).any() or np.isinf(S2).any():
            continue

        # Korelasyon hesapla
        correlation = np.corrcoef(S1, S2)[0, 1]

        # Kointegrasyon testi
        try:
            score, pvalue, _ = coint(S1, S2)
        except Exception as e:
            continue

        # Spread hesapla
        S1_normalized = (S1 - np.mean(S1)) / np.std(S1)
        S2_normalized = (S2 - np.mean(S2)) / np.std(S2)
        spread = S1_normalized - S2_normalized

        # Z-score hesapla
        z_score = (spread - np.mean(spread)) / np.std(spread)
        current_z = z_score[-1]

        # Backtest
        # Z-score eşikleri (endüstri standardı ±2)
        entry_threshold = 2.0
        exit_threshold = 0.0

        # Pozisyonları izle
        positions = np.zeros(len(z_score))
        for i in range(1, len(z_score)):
            # Pozisyon açma
            if positions[i-1] == 0:
                if z_score[i-1] > entry_threshold:
                    positions[i] = -1  # Short S1, Long S2
                elif z_score[i-1] < -entry_threshold:
                    positions[i] = 1   # Long S1, Short S2
            # Pozisyon kapatma
            elif positions[i-1] == 1 and z_score[i-1] >= exit_threshold:
                positions[i] = 0
            elif positions[i-1] == -1 and z_score[i-1] <= -exit_threshold:
                positions[i] = 0
            else:
                positions[i] = positions[i-1]

        # Getiri hesapla
        S1_returns = np.diff(S1) / S1[:-1]
        S2_returns = np.diff(S2) / S2[:-1]

        # Pozisyonları getirilerle eşleştir
        positions = positions[:-1]  # Son pozisyonu kaldır (getiri yok)

        # Strateji getirisi
        strategy_returns = positions * S1_returns - positions * S2_returns

        # Kazanma oranı
        winning_rate = np.sum(strategy_returns > 0) / len(strategy_returns) * 100

        # Sharpe oranı
        sharpe_ratio = np.mean(strategy_returns) / np.std(strategy_returns) * np.sqrt(252) if np.std(strategy_returns) > 0 else 0

        # Toplam getiri
        total_return = np.sum(strategy_returns) * 100

        # Tavsiye
        recommendation = "Nötr"
        action_detail = ""

        if abs(current_z) > entry_threshold:
            if current_z > entry_threshold:
                recommendation = "İşlem Aç"
                action_detail = f"{symbol1} SHORT, {symbol2} LONG"
            else:
                recommendation = "İşlem Aç"
                action_detail = f"{symbol1} LONG, {symbol2} SHORT"

        # Güvenlik skoru (volatilite ve korelasyon bazlı)
        volatility_s1 = np.std(S1_returns) * np.sqrt(252)
        volatility_s2 = np.std(S2_returns) * np.sqrt(252)
        avg_volatility = (volatility_s1 + volatility_s2) / 2

        safety_score = 0
        # Düşük volatilite daha güvenli
        if avg_volatility < 0.5:
            safety_score += 3
        elif avg_volatility < 1.0:
            safety_score += 2
        elif avg_volatility < 1.5:
            safety_score += 1

        # Yüksek korelasyon daha güvenli
        if abs(correlation) > 0.8:
            safety_score += 3
        elif abs(correlation) > 0.6:
            safety_score += 2
        elif abs(correlation) > 0.4:
            safety_score += 1

        # Düşük p-value daha güvenli (istatistiksel olarak anlamlı)
        if pvalue < 0.01:
            safety_score += 3
        elif pvalue < 0.05:
            safety_score += 2
        elif pvalue < 0.1:
            safety_score += 1

        # Karlılık skoru (P-Value, Sharpe Ratio ve Total Return'e göre)
        profitability_score = 0
        if pvalue < 0.05:  # İstatistiksel olarak anlamlı
            profitability_score += 3
        if sharpe_ratio > 1:  # İyi risk-getiri oranı
            profitability_score += 2
        if total_return > 10:  # İyi toplam getiri
            profitability_score += 1
        if winning_rate > 55:  # İyi kazanma oranı
            profitability_score += 1
        if recommendation == "İşlem Aç":  # Şu anda işlem sinyali var
            profitability_score += 3

        # Toplam skor (karlılık ve güvenlik)
        total_score = profitability_score * 0.7 + safety_score * 0.3

        # Mevcut fiyatları al
        current_price1 = price_data[symbol1].iloc[-1]
        current_price2 = price_data[symbol2].iloc[-1]

        results.append({
            'Pair': f"{symbol1}-{symbol2}",
            'Correlation': correlation,
            'P-Value': pvalue,
            'Current Z-Score': current_z,
            'Winning Rate (%)': winning_rate,
            'Sharpe Ratio': sharpe_ratio,
            'Total Return (%)': total_return,
            'Recommendation': recommendation,
            'Action': action_detail,
            'Profitability Score': profitability_score,
            'Safety Score': safety_score,
            'Total Score': total_score,
            'Price1': current_price1,
            'Price2': current_price2,
            'Volatility': avg_volatility
        })
    except Exception as e:
        continue

# Sonuçları DataFrame'e dönüştür
if not results:
    print("Hiçbir geçerli sonuç bulunamadı. Lütfen daha fazla veri ile tekrar deneyin.")
    exit()

results_df = pd.DataFrame(results)

# Toplam skora göre sırala (yüksekten düşüğe)
results_df = results_df.sort_values('Total Score', ascending=False)

# Karlılık analizi grafiği
plt.figure(figsize=(14, 8))
top_10_results = results_df.head(10)
x = range(len(top_10_results))
width = 0.35

plt.bar(x, top_10_results['Profitability Score'], width, label='Karlılık Skoru', color='green', alpha=0.7)
plt.bar([i + width for i in x], top_10_results['Safety Score'], width, label='Güvenlik Skoru', color='blue', alpha=0.7)

plt.xlabel('Pairs')
plt.ylabel('Skor')
plt.title('En İyi 10 Pairs Trading Fırsatı - Karlılık ve Güvenlik Analizi')
plt.xticks([i + width/2 for i in x], top_10_results['Pair'], rotation=45)
plt.legend()
plt.tight_layout()
plt.savefig(f"{results_dir}/karlilik_analizi.png", dpi=300, bbox_inches='tight')
plt.close()

# Sadece en karlı 5 işlemi al
top_5_results = results_df.head(5)

# Tablo için verileri hazırla
table_data = []
for idx, row in top_5_results.iterrows():
    pair = row['Pair']
    symbol1, symbol2 = pair.split('-')

    # İşlem tavsiyesi
    if row['Recommendation'] == 'İşlem Aç':
        recommendation = f"{Fore.LIGHTBLUE_EX}İşlem Aç{Style.RESET_ALL}"
    else:
        recommendation = f"{Fore.LIGHTBLACK_EX}Nötr{Style.RESET_ALL}"  # LIGHTGRAY_EX yerine LIGHTBLACK_EX kullanıldı

    # İşlem detayı
    action = row['Action']

    # Korelasyon renklendirme
    correlation = row['Correlation']
    if abs(correlation) > 0.7:
        correlation_text = f"{Fore.LIGHTBLUE_EX}{correlation:.4f}{Style.RESET_ALL}"
    elif abs(correlation) > 0.4:
        correlation_text = f"{Fore.LIGHTBLACK_EX}{correlation:.4f}{Style.RESET_ALL}"  # LIGHTGRAY_EX yerine LIGHTBLACK_EX kullanıldı
    else:
        correlation_text = f"{Fore.LIGHTRED_EX}{correlation:.4f}{Style.RESET_ALL}"

    # P-Value renklendirme
    pvalue = row['P-Value']
    if pvalue < 0.05:
        pvalue_text = f"{Fore.LIGHTBLUE_EX}{pvalue:.6f}{Style.RESET_ALL}"
    elif pvalue < 0.1:
        pvalue_text = f"{Fore.LIGHTBLACK_EX}{pvalue:.6f}{Style.RESET_ALL}"  # LIGHTGRAY_EX yerine LIGHTBLACK_EX kullanıldı
    else:
        pvalue_text = f"{Fore.LIGHTRED_EX}{pvalue:.6f}{Style.RESET_ALL}"

    # Z-Score renklendirme
    zscore = row['Current Z-Score']
    if abs(zscore) > 2.0:
        zscore_text = f"{Fore.LIGHTBLUE_EX}{zscore:.4f}{Style.RESET_ALL}"
    elif abs(zscore) > 1.0:
        zscore_text = f"{Fore.LIGHTBLACK_EX}{zscore:.4f}{Style.RESET_ALL}"  # LIGHTGRAY_EX yerine LIGHTBLACK_EX kullanıldı
    else:
        zscore_text = f"{Fore.LIGHTRED_EX}{zscore:.4f}{Style.RESET_ALL}"

    # Winning Rate renklendirme
    winning_rate = row['Winning Rate (%)']
    if winning_rate > 60:
        winning_text = f"{Fore.LIGHTBLUE_EX}{winning_rate:.2f}%{Style.RESET_ALL}"
    elif winning_rate > 50:
        winning_text = f"{Fore.LIGHTBLACK_EX}{winning_rate:.2f}%{Style.RESET_ALL}"  # LIGHTGRAY_EX yerine LIGHTBLACK_EX kullanıldı
    else:
        winning_text = f"{Fore.LIGHTRED_EX}{winning_rate:.2f}%{Style.RESET_ALL}"

    # Sharpe Ratio renklendirme
    sharpe_ratio = row['Sharpe Ratio']
    if sharpe_ratio > 1.0:
        sharpe_text = f"{Fore.LIGHTBLUE_EX}{sharpe_ratio:.4f}{Style.RESET_ALL}"
    elif sharpe_ratio > 0:
        sharpe_text = f"{Fore.LIGHTBLACK_EX}{sharpe_ratio:.4f}{Style.RESET_ALL}"  # LIGHTGRAY_EX yerine LIGHTBLACK_EX kullanıldı
    else:
        sharpe_text = f"{Fore.LIGHTRED_EX}{sharpe_ratio:.4f}{Style.RESET_ALL}"

    # Total Return renklendirme
    total_return = row['Total Return (%)']
    if total_return > 20:
        return_text = f"{Fore.LIGHTBLUE_EX}{total_return:.4f}%{Style.RESET_ALL}"
    elif total_return > 0:
        return_text = f"{Fore.LIGHTBLACK_EX}{total_return:.4f}%{Style.RESET_ALL}"  # LIGHTGRAY_EX yerine LIGHTBLACK_EX kullanıldı
    else:
        return_text = f"{Fore.LIGHTRED_EX}{total_return:.4f}%{Style.RESET_ALL}"

    # Tabloya ekle
    table_data.append([
        idx + 1,
        pair,
        correlation_text,
        pvalue_text,
        zscore_text,
        winning_text,
        sharpe_text,
        return_text,
        recommendation,
        action,
        f"{row['Total Score']:.2f}"
    ])

    # Her bir top 5 çift için grafik oluştur
    try:
        # Verileri al
        S1 = price_data[symbol1].values
        S2 = price_data[symbol2].values

        # Normalize et
        S1_normalized = (S1 - np.mean(S1)) / np.std(S1)
        S2_normalized = (S2 - np.mean(S2)) / np.std(S2)

        # Spread hesapla
        spread = S1_normalized - S2_normalized

        # Z-score hesapla
        z_score = (spread - np.mean(spread)) / np.std(spread)

        # Grafik çiz
        plt.figure(figsize=(14, 10))

        # Fiyat grafiği
        plt.subplot(2, 1, 1)
        plt.plot(price_data.index, S1_normalized, label=symbol1, linewidth=2)
        plt.plot(price_data.index, S2_normalized, label=symbol2, linewidth=2)
        plt.title(f'{pair} Normalize Fiyatlar', fontsize=14)
        plt.legend(fontsize=12)
        plt.grid(True)

        # Z-score grafiği
        plt.subplot(2, 1, 2)
        plt.plot(price_data.index, z_score, color='purple', linewidth=2)
        plt.axhline(y=2.0, color='r', linestyle='-', label='Üst Eşik (2.0)', linewidth=1.5)
        plt.axhline(y=-2.0, color='g', linestyle='-', label='Alt Eşik (-2.0)', linewidth=1.5)
        plt.axhline(y=0.0, color='b', linestyle='--', label='Orta Çizgi (0.0)', linewidth=1)
        plt.title(f'{pair} Z-Score (Mevcut: {row["Current Z-Score"]:.4f})', fontsize=14)
        plt.legend(fontsize=12)
        plt.grid(True)

        # Grafik bilgileri ekle
        plt.figtext(0.02, 0.02,
                   f"Korelasyon: {correlation:.4f} | P-Value: {pvalue:.6f} | Kazanma Oranı: {winning_rate:.2f}% | Sharpe: {sharpe_ratio:.4f} | Toplam Getiri: {total_return:.2f}%",
                   fontsize=10, bbox=dict(facecolor='white', alpha=0.8))

        plt.tight_layout()
        plt.savefig(f"{results_dir}/{pair}_analiz.png", dpi=300, bbox_inches='tight')
        plt.close()
    except Exception as e:
        print(f"Hata: {pair} için grafik oluşturulamadı - {e}")

# Tablo başlıkları
headers = [
    "Sıra", "Pair", "Korelasyon", "P-Value", "Z-Score",
    "Kazanma Oranı", "Sharpe Ratio", "Toplam Getiri",
    "Tavsiye", "İşlem", "Toplam Skor"
]

# Tabloyu yazdır
print("\n" + "="*120)
print(" "*40 + "FUTURES - EN KARLI 5 PAIRS TRADING FIRSATI")
print("="*120 + "\n")

print(tabulate(table_data, headers=headers, tablefmt="grid"))

print("\n" + "="*120)

# Detaylı işlem talimatları
print("\n" + "="*120)
print(" "*45 + "DETAYLI İŞLEM TALİMATLARI")
print("="*120)

for idx, row in top_5_results.iterrows():
    pair = row['Pair']
    z_score = row['Current Z-Score']
    action = row['Action']
    total_score = row['Total Score']

    symbol1, symbol2 = pair.split('-')
    current_price1 = row['Price1']
    current_price2 = row['Price2']

    print(f"\n{idx+1}. {pair} İçin İşlem Talimatları (Toplam Skor: {total_score:.2f}):")
    print(f"   Mevcut Z-Score: {z_score:.4f}")

    if row['Recommendation'] == 'İşlem Aç' and "SHORT" in action and "LONG" in action:
        short_symbol = action.split(" ")[0]
        long_symbol = action.split(" ")[2]

        short_price = current_price1 if short_symbol == symbol1 else current_price2
        long_price = current_price2 if long_symbol == symbol2 else current_price1

        # Önerilen kaldıraç
        leverage = min(5, 10 / abs(z_score)) if abs(z_score) > 0 else 3
        leverage = max(2, min(round(leverage), 10))  # 2 ile 10 arasında sınırla

        print(f"   a. {short_symbol}/USDT perpetual kontratında {short_price:.4f} fiyatından SHORT pozisyon açın.")
        print(f"   b. {long_symbol}/USDT perpetual kontratında {long_price:.4f} fiyatından LONG pozisyon açın.")
        print(f"   c. Önerilen kaldıraç: {leverage}x (risk toleransınıza göre ayarlayın)")
        print(f"   d. Z-Score 0'a yaklaştığında (şu anki değer: {z_score:.4f}) her iki pozisyonu da kapatın.")
        print(f"   e. Pozisyonlarınızı eşit değerde açın (örn. her biri için 100 USDT).")
        print(f"   f. Stop-loss: Z-Score {3.0 if z_score > 0 else -3.0:.1f} seviyesine ulaşırsa pozisyonları kapatın.")
    else:
        print(f"   Şu anda bu çift için işlem önerilmiyor.")