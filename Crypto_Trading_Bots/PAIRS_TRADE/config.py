# -*- coding: utf-8 -*-
"""
Tüm yapılandırma ayarları, sabitler ve trading profilleri bu dosyada bulunur.
"""

# =============================================================================
# TRADİNG PROFİLLERİ VE KRİTERLER
# =============================================================================

TRADING_PROFILES = {
    "STRICT": {
        "MIN_CORRELATION": 0.85,
        "MAX_P_VALUE": 0.01,
        "ZSCORE_THRESHOLD": 2.5,
        "ZSCORE_CLOSE_THRESHOLD": 0.3,
        "MIN_WIN_RATE": 70.0,
        "MIN_SHARPE_RATIO": 1.5,
        "MIN_TOTAL_RETURN": 8.0,
        "MAX_SYMBOLS": 15,
        "description": "Akademik seviye, maksimum güvenilirlik",
        "quality_score_weights": {
            "correlation": 25,
            "p_value": 20,
            "backtest_return": 25,
            "stability": 15,
            "mean_reversion": 15
        },
        "anomaly_checks": {
            "high_return_threshold": 50,
            "min_sharpe_for_high_return": 1.5,
            "suspicious_return_threshold": 100,
            "low_trade_count": 8,
            "min_return_for_low_trades": 30
        }
    },
    "ENHANCED": {
        "MIN_CORRELATION": 0.7,
        "MAX_P_VALUE": 0.03,
        "ZSCORE_THRESHOLD": 2.0,
        "ZSCORE_CLOSE_THRESHOLD": 0.4,
        "MIN_WIN_RATE": 60.0,
        "MIN_SHARPE_RATIO": 1.2,
        "MIN_TOTAL_RETURN": 5.0,
        "MAX_SYMBOLS": 20,
        "description": "Yüksek kalite, istatistiksel anlamlılık",
        "quality_score_weights": {
            "correlation": 25,
            "p_value": 20,
            "backtest_return": 25,
            "stability": 15,
            "mean_reversion": 15
        },
        "anomaly_checks": {
            "high_return_threshold": 50,
            "min_sharpe_for_high_return": 1.5,
            "suspicious_return_threshold": 100,
            "low_trade_count": 8,
            "min_return_for_low_trades": 30
        }
    },
    "BALANCED": {
        "MIN_CORRELATION": 0.6,
        "MAX_P_VALUE": 0.05,
        "ZSCORE_THRESHOLD": 1.8,
        "ZSCORE_CLOSE_THRESHOLD": 0.5,
        "MIN_WIN_RATE": 50.0,
        "MIN_SHARPE_RATIO": 1.0,
        "MIN_TOTAL_RETURN": 3.0,
        "MAX_SYMBOLS": 25,
        "description": "İstatistiksel güvenilirlik, dengeli risk",
        "quality_score_weights": {
            "correlation": 25,
            "p_value": 20,
            "backtest_return": 25,
            "stability": 15,
            "mean_reversion": 15
        },
        "anomaly_checks": {
            "high_return_threshold": 50,
            "min_sharpe_for_high_return": 1.5,
            "suspicious_return_threshold": 100,
            "low_trade_count": 8,
            "min_return_for_low_trades": 30
        }
    },
    "AGGRESSIVE": {
        "MIN_CORRELATION": 0.45,
        "MAX_P_VALUE": 0.05,
        "ZSCORE_THRESHOLD": 1.5,
        "ZSCORE_CLOSE_THRESHOLD": 0.5,
        "MIN_WIN_RATE": 40.0,
        "MIN_SHARPE_RATIO": 0.8,
        "MIN_TOTAL_RETURN": 2.0,
        "MAX_SYMBOLS": 30,
        "description": "Daha fazla fırsat, kontrollü risk",
        "quality_score_weights": {
            "correlation": 25,
            "p_value": 20,
            "backtest_return": 25,
            "stability": 15,
            "mean_reversion": 15
        },
        "anomaly_checks": {
            "high_return_threshold": 50,
            "min_sharpe_for_high_return": 1.5,
            "suspicious_return_threshold": 100,
            "low_trade_count": 8,
            "min_return_for_low_trades": 30
        }
    }
}

# ==============================================================================
# TEMEL AYARLAR (Globals)
# ==============================================================================
# En yüksek hacimli kaç sembolün analize dahil edileceği
TOP_N_SYMBOLS = 60

# Analiz için kaç günlük veri çekileceği
DAYS_OF_DATA = 250

# Veri çekme ve filtreleme sabitleri
TIMEFRAME = '4h'
MIN_VOLUME_USDT = 50_000_000

# Minimum ve maksimum kabul edilebilir fiyatlar (aşırı oynak veya değersiz varlıkları filtreler)
MIN_PRICE_USDT = 0.5
MAX_PRICE_USDT = 100000
MIN_DATA_POINTS = 50

# Analiz sabitleri
MIN_HEDGE_RATIO = 0.1
MAX_HEDGE_RATIO = 10.0
MAX_ZSCORE_ENTRY = 4.0
MIN_TOTAL_TRADES = 5

# Backtest sabitleri
FEE_RATE = 0.001  # %0.1 komisyon
INITIAL_CAPITAL = 10000.0
TRADE_SIZE_USD = 1000.0
MAX_ACCEPTED_DRAWDOWN = 20.0  # Yüzde olarak kabul edilebilir maksimum düşüş
MAX_LEVERAGE_CAP = 8.0      # Önerilebilecek maksimum kaldıraç

# Diğer
RESULTS_DIR = "Enhanced_Simulator_Results"
