# 📈 Binance Carry Trade Bot

An automated Python script designed to execute and monitor Carry Trade strategies on Binance Futures. This tool scans the market for optimal interest rate differentials and automates hedging to capture yield with market-neutral risk.

## ✨ Features

- 🔄 **Market Neutral Strategy** - Hedges spot holdings with perpetual futures to capture funding rate yields.
- 📊 **Real-Time Data Parsing** - Connects to Binance public endpoints to calculate dynamic yields.
- ⚙️ **Custom Configuration** - Adjustable parameters via `carry_trade_settings.json`.
- 🛡️ **Risk Management** - Includes built-in mechanisms for liquidation awareness and margin calculation.

## 🚀 How It Works

Carry trading in crypto involves buying an asset in the spot market while simultaneously shorting it in the futures market when the funding rate is positive. This bot continuously monitors:
1. Current Spot vs Futures price premiums.
2. The implied Annual Percentage Yield (APY) of the funding rates.
3. Automatically evaluates the most profitable pairs for carry trade execution.

## 🛠️ Usage

1. Configure your preferences directly inside the `carry_trade_settings.json` file.
2. Run the main scanner script:
```bash
python BinanceCarry.py
```
*(Note: To ensure security, this showcase version relies on public API read-only endpoints and does not include active trading keys by default).*

## ⚠️ Disclaimer
This script is for educational and simulation purposes. Cryptocurrency derivatives carry significant risk. Always monitor your margin balances carefully.
