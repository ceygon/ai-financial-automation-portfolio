# -*- coding: utf-8 -*-
"""
Backtest motoru. Basit ve portföy tabanlı simülasyonları içerir.
"""
import numpy as np
import pandas as pd
try:
    from .config import FEE_RATE
except ImportError:
    from config import FEE_RATE


def run_portfolio_backtest(s1, s2, hedge_ratio, zscore, profile, initial_capital=10000, trade_size_usd=1000):
    """
    Portföy dinamiklerini simüle eden gelişmiş backtest motoru. (ADIM 4)
    """
    cash = initial_capital
    asset1_units = 0
    asset2_units = 0
    portfolio_history = []
    trades = []
    position = None

    zscore_threshold = profile["ZSCORE_THRESHOLD"]
    zscore_close_threshold = profile["ZSCORE_CLOSE_THRESHOLD"]

    for i in range(len(zscore)):
        s1_price = s1.iloc[i]
        s2_price = s2.iloc[i]
        z = zscore.iloc[i]
        
        portfolio_value = cash + (asset1_units * s1_price) + (asset2_units * s2_price)
        portfolio_history.append(portfolio_value)

        if np.isnan(z):
            continue

        # Pozisyon açma
        if position is None:
            if z > zscore_threshold: # Short spread: S1 sat, S2 al
                position = 'short_spread'
                
                # S1 Short
                s1_units_to_trade = trade_size_usd / s1_price
                asset1_units -= s1_units_to_trade
                cash += s1_units_to_trade * s1_price * (1 - FEE_RATE)

                # S2 Long
                s2_units_to_trade = (trade_size_usd * hedge_ratio) / s2_price
                asset2_units += s2_units_to_trade
                cash -= s2_units_to_trade * s2_price * (1 + FEE_RATE)

            elif z < -zscore_threshold: # Long spread: S1 al, S2 sat
                position = 'long_spread'

                # S1 Long
                s1_units_to_trade = trade_size_usd / s1_price
                asset1_units += s1_units_to_trade
                cash -= s1_units_to_trade * s1_price * (1 + FEE_RATE)

                # S2 Short
                s2_units_to_trade = (trade_size_usd * hedge_ratio) / s2_price
                asset2_units -= s2_units_to_trade
                cash += s2_units_to_trade * s2_price * (1 - FEE_RATE)

        # Pozisyon kapama
        elif position is not None:
            should_close = False
            if position == 'short_spread' and z < zscore_close_threshold:
                should_close = True
            elif position == 'long_spread' and z > -zscore_close_threshold:
                should_close = True

            if should_close:
                trade_pnl = portfolio_value - (portfolio_history[-2] if len(portfolio_history) > 1 else initial_capital)
                
                # Tüm pozisyonları kapat
                cash += asset1_units * s1_price * (1 - FEE_RATE)
                cash += asset2_units * s2_price * (1 - FEE_RATE)
                asset1_units = 0
                asset2_units = 0
                
                trades.append({'pnl': trade_pnl})
                position = None

    # Sonuçları hesapla
    if not trades:
        return {'total_return': 0, 'total_trades': 0, 'win_rate': 0, 'sharpe': 0, 'max_drawdown': 0}

    final_pnl = portfolio_history[-1] - initial_capital
    total_return_pct = (final_pnl / initial_capital) * 100
    winning_trades = len([t for t in trades if t['pnl'] > 0])
    win_rate = (winning_trades / len(trades)) * 100 if trades else 0

    returns = pd.Series([t['pnl'] for t in trades]).pct_change().dropna()
    sharpe = np.mean(returns) / np.std(returns) * np.sqrt(252) if np.std(returns) > 0 else 0 # Yıllık Sharpe

    # Max Drawdown
    portfolio_series = pd.Series(portfolio_history)
    rolling_max = portfolio_series.cummax()
    drawdown = (portfolio_series - rolling_max) / rolling_max
    max_drawdown = abs(drawdown.min()) * 100

    return {
        'total_return': total_return_pct,
        'total_trades': len(trades),
        'win_rate': win_rate,
        'sharpe': sharpe,
        'max_drawdown': max_drawdown
    }
