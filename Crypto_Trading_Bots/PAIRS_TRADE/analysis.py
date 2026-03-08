# -*- coding: utf-8 -*-
"""
Tüm istatistiksel analiz, hesaplama ve pair değerlendirme fonksiyonları.
"""
import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import coint
import statsmodels.api as sm
from statsmodels.regression.linear_model import OLS
from statsmodels.tools.tools import add_constant
from colorama import Fore

# Diğer modüllerden gerekli fonksiyonları ve sabitleri import et
try:
    from .backtester import run_portfolio_backtest
    from .config import MIN_HEDGE_RATIO, MAX_HEDGE_RATIO, MAX_ZSCORE_ENTRY, MIN_DATA_POINTS, MIN_TOTAL_TRADES, MAX_ACCEPTED_DRAWDOWN, MAX_LEVERAGE_CAP
except ImportError:
    from backtester import run_portfolio_backtest
    from config import MIN_HEDGE_RATIO, MAX_HEDGE_RATIO, MAX_ZSCORE_ENTRY, MIN_DATA_POINTS, MIN_TOTAL_TRADES, MAX_ACCEPTED_DRAWDOWN, MAX_LEVERAGE_CAP

# =============================================================================
# HESAPLAMA FONKSİYONLARI
# =============================================================================

def calculate_zscore(spread, window=20):
    """Z-score hesapla"""
    rolling_mean = spread.rolling(window=window).mean()
    rolling_std = spread.rolling(window=window).std()
    return (spread - rolling_mean) / rolling_std

def calculate_garch_volatility(prices, fallback_window=20):
    """GARCH yerine basit rolling volatilite hesaplama"""
    try:
        returns = prices.pct_change().dropna()
        if len(returns) < 10:
            return returns.std() * 100
        
        volatility = returns.rolling(window=min(fallback_window, len(returns))).std()
        current_vol = volatility.iloc[-1] * 100
        
        return current_vol if not np.isnan(current_vol) else 5.0
    except:
        return 5.0

def calculate_correlation_stability(S1, S2, window=20):
    """Korelasyon stabilitesi hesaplama"""
    try:
        if len(S1) < window or len(S2) < window: return 0.0
        recent_corr = np.corrcoef(S1[-window:], S2[-window:])[0, 1]
        full_corr = np.corrcoef(S1, S2)[0, 1]
        stability = 1.0 - abs(recent_corr - full_corr)
        return max(0.0, stability)
    except:
        return 0.0

def calculate_mean_reversion_speed(spread):
    """Mean reversion hızı hesaplama"""
    try:
        mean_spread = spread.mean()
        deviations = abs(spread - mean_spread)
        if len(deviations) < 10: return 0.5
        
        recent_dev = deviations[-10:].mean()
        overall_dev = deviations.mean()
        reversion_speed = max(0.1, 1.0 - (recent_dev / overall_dev))
        return min(1.0, reversion_speed)
    except:
        return 0.5

def calculate_hedge_ratio_stability(S1, S2, window=10):
    """Hedge ratio stabilitesi"""
    try:
        if len(S1) < window * 2: return 0.5
        
        hedge_ratios = []
        for i in range(window, len(S1), 5):
            s1_w, s2_w = S1[i-window:i], S2[i-window:i]
            if len(s1_w) >= window:
                X = sm.add_constant(s2_w)
                try:
                    model = sm.OLS(s1_w, X).fit()
                    hedge_ratios.append(model.params[1])
                except: continue
        
        if len(hedge_ratios) < 3: return 0.5
        
        hr_std, hr_mean = np.std(hedge_ratios), np.mean(hedge_ratios)
        if hr_mean == 0: return 0.0
        
        variation_pct = (hr_std / abs(hr_mean)) * 100
        stability = max(0.0, (20.0 - variation_pct) / 20.0)
        return min(1.0, stability)
    except:
        return 0.5

def calculate_pair_quality_score(correlation, pvalue, backtest, corr_stability, reversion_speed, hedge_stability, profile):
    """Pair kalite skoru (dinamik ağırlıklarla)"""
    try:
        weights = profile["quality_score_weights"]
        corr_score = min(weights["correlation"], abs(correlation) * weights["correlation"])
        pvalue_score = max(0, weights["p_value"] * (1 - pvalue))
        bt_score = min(weights["backtest_return"], max(0, backtest.get('total_return', 0))) if backtest else 0
        stability_score = (corr_stability + hedge_stability) / 2 * weights["stability"]
        reversion_score = reversion_speed * weights["mean_reversion"]
        
        total_score = corr_score + pvalue_score + bt_score + stability_score + reversion_score
        return min(100, total_score)
    except:
        return 0.0

def check_backtest_anomaly(bt, profile):
    """Backtest anomali tespiti (dinamik eşiklerle)"""
    checks = profile["anomaly_checks"]
    if bt['total_return'] > checks["high_return_threshold"] and bt['sharpe'] < checks["min_sharpe_for_high_return"]:
        return True, f"Yüksek getiri ({bt['total_return']:.1f}%) ama düşük Sharpe ({bt['sharpe']:.2f})"
    if bt['total_return'] > checks["suspicious_return_threshold"]:
        return True, f"Şüpheli yüksek getiri ({bt['total_return']:.1f}%)"
    if bt['total_trades'] <= checks["low_trade_count"] and bt['total_return'] > checks["min_return_for_low_trades"]:
        return True, f"Az işlem ({bt['total_trades']}) ile yüksek getiri ({bt['total_return']:.1f}%)"
    return False, ""

def calculate_suggested_leverage(result):
    """Maksimum düşüş ve volatiliteye göre akıllı kaldıraç önerisi"""
    try:
        max_drawdown = result['backtest'].get('max_drawdown', 100.0)
        if max_drawdown <= 1.0:  # Sıfır veya çok küçük drawdown için
            max_drawdown = 1.0
        
        # Drawdown'a göre kaldıraç belirle (ters orantılı)
        leverage_from_dd = MAX_ACCEPTED_DRAWDOWN / max_drawdown
        
        # Volatiliteye göre kaldıraç belirle (düşük volatilite = daha yüksek kaldıraç)
        avg_volatility = (result.get('volatility1', 5) + result.get('volatility2', 5)) / 2
        # Ortalama volatilite %3 ise 10/3=3.3x, %5 ise 10/5=2x gibi bir mantık
        leverage_from_vol = 10 / avg_volatility if avg_volatility > 0 else 1

        # İki hesaplamadan daha güvenli (düşük) olanı seç
        suggested_leverage = min(leverage_from_dd, leverage_from_vol)
        
        # Sonucu 1x ile maksimum kapak arasında sınırla ve en yakın tam sayıya yuvarla
        final_leverage = round(max(1.0, min(suggested_leverage, MAX_LEVERAGE_CAP)))
        
        return int(final_leverage)
    except:
        return 1 # Hata durumunda en güvenli kaldıraç

# =============================================================================
# ANA ANALİZ FONKSİYONU
# =============================================================================

def analyze_pair(price_data, symbol1, symbol2, profile):
    """Pair analizi yap (tüm adımları içerir)"""
    try:
        if symbol1 not in price_data.columns or symbol2 not in price_data.columns: return None
        
        S1, S2 = price_data[symbol1].dropna(), price_data[symbol2].dropna()
        common_index = S1.index.intersection(S2.index)
        if len(common_index) < MIN_DATA_POINTS: return None
        
        S1, S2 = S1.loc[common_index], S2.loc[common_index]
        
        # 1. Korelasyon Kontrolü
        correlation = S1.corr(S2)
        if abs(correlation) < profile['MIN_CORRELATION']:
            if abs(correlation) > profile['MIN_CORRELATION'] - 0.05: # Neredeyse Sınırı
                return {
                    'pair': (symbol1, symbol2), 'correlation': correlation, 'p_value': 99,
                    'zscore': 0, 'signal': 'Bekle', 'backtest': {'total_return_pct': 0},
                    'quality_score': 0, 'leverage': 0, 'status': 'NEAR_MISS',
                    'reason': f"Korelasyon ({correlation:.2f}) düşük."
                }
            return None

        # 2. Eşbütünleşme Testi (Cointegration) - P-değeri
        score, pvalue, _ = coint(S1, S2)
        if pvalue > profile['MAX_P_VALUE']:
            if pvalue < profile['MAX_P_VALUE'] + 0.04: # Neredeyse Sınırı
                 return {
                    'pair': (symbol1, symbol2), 'correlation': correlation, 'p_value': pvalue,
                    'zscore': 0, 'signal': 'Bekle', 'backtest': {'total_return_pct': 0},
                    'quality_score': 0, 'leverage': 0, 'status': 'NEAR_MISS',
                    'reason': f"P-degeri ({pvalue:.2f}) yüksek."
                }
            return None

        # 3. Hedge Oranı ve Spread Hesaplama
        model = OLS(S1, add_constant(S2)).fit()
        hedge_ratio = model.params[1]
        
        if not (MIN_HEDGE_RATIO <= abs(hedge_ratio) <= MAX_HEDGE_RATIO): return None
        
        spread = S1 - hedge_ratio * S2
        zscore = calculate_zscore(spread, window=min(30, len(spread)//3))
        current_zscore = zscore.iloc[-1] if not zscore.empty else 0
        
        bt = run_portfolio_backtest(S1, S2, hedge_ratio, zscore, profile)
        
        if bt['total_return_pct'] < profile['MIN_TOTAL_RETURN']:
            if bt['total_return_pct'] > profile['MIN_TOTAL_RETURN'] - 5: # Neredeyse Sınırı
                # Z-skor ve diğer veriler zaten hesaplandı, bunları kullanabiliriz
                current_zscore = zscore.iloc[-1]
                signal, _ = get_signal(current_zscore, profile)
                return {
                    'pair': (symbol1, symbol2), 'correlation': correlation, 'p_value': pvalue,
                    'zscore': current_zscore, 'signal': signal, 'backtest': bt,
                    'quality_score': 0, 'leverage': 0, 'status': 'NEAR_MISS',
                    'reason': f"Getiri (%{bt['total_return_pct']:.1f}) düşük."
                }
            return None
        
        if bt['sharpe_ratio'] < profile['MIN_SHARPE_RATIO']:
            if bt['sharpe_ratio'] > profile['MIN_SHARPE_RATIO'] - 0.3: # Neredeyse Sınırı
                current_zscore = zscore.iloc[-1]
                signal, _ = get_signal(current_zscore, profile)
                return {
                    'pair': (symbol1, symbol2), 'correlation': correlation, 'p_value': pvalue,
                    'zscore': current_zscore, 'signal': signal, 'backtest': bt,
                    'quality_score': 0, 'leverage': 0, 'status': 'NEAR_MISS',
                    'reason': f"Sharpe ({bt['sharpe_ratio']:.1f}) düşük."
                }
            return None

        # ANOMALİ KONTROLÜ
        anomaly_flag, anomaly_reason = check_backtest_anomaly(bt, profile)
        
        # Sonuçları standart bir formatta topla
        final_result = {
            'pair': (symbol1, symbol2),
            'correlation': correlation,
            'p_value': pvalue,
            'zscore': current_zscore,
            'signal': signal,
            'hedge_ratio': hedge_ratio,
            'backtest': backtest_results,
            'quality_score': quality_score,
            'leverage': suggested_leverage,
            'anomaly_flag': anomaly_flag,
            'status': 'SIGNAL',
            'reason': 'Tüm kriterler karşılandı.'
        }

        return final_result
        
    except Exception:
        return None
