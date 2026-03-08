# Configuration file for V10_Improved_Pairs_Trading.py

# API Keys - Store securely, e.g., in environment variables or a secure vault in production
# For this example, we'll keep the structure for reading from a file, but emphasize security.
API_KEYS_FILE = "api_keys.txt" # Ensure this file is in .gitignore if using version control

# Telegram Configuration
TELEGRAM_BOT_TOKEN = "7714520726:AAGGGyZmHQw1rEyss5Lw2hfzD7ILga1Sza0"  # Replace with your actual token or load from env
TELEGRAM_CHAT_ID = "1647470077"    # Replace with your actual chat ID or load from env

# Cache Settings
PRICE_DATA_CACHE_FILE = "resultsabacus/price_data_cache_v10.pkl"
PAIR_ANALYSIS_CACHE_DIR = "pair_analysis_cache_v10"
CACHE_DURATION_HOURS = 4
MAX_CACHE_AGE_SECONDS = 3600 # For individual symbol data

# Logging Configuration
LOG_FILE = "resultsabacus/pairs_trading_v10_improved.log"
LOG_LEVEL = "INFO" # e.g., DEBUG, INFO, WARNING, ERROR, CRITICAL

# Directory Definitions
RESULTS_DIR = "resultsabacus"
OPEN_PAIRS_FILE = "open_pairs_v10.json"
CORRELATION_HISTORY_FILE = "correlation_history_v10.json"

# Trading Profiles
PROFILES = {
    "strict": {
        "MIN_CORRELATION": 0.65,
        "MAX_P_VALUE": 0.1,
        "ZSCORE_THRESHOLD": 1.8,
        "MIN_BACKTEST_PNL": 5.0,
        "HEDGE_STABILITY_THRESHOLD": 0.2,
        "CORRELATION_WINDOW": 60,
        "RECENT_CORR_THRESHOLD": 0.1, # as a factor of overall_corr, e.g. 0.1 means recent_corr must be >= overall_corr * 0.1
    },
    "balanced": {
        "MIN_CORRELATION": 0.05, # Original was 0.05, suggested report mentioned 0.6 or 0.7 for risk labels
        "MAX_P_VALUE": 0.8, # Original was 0.8, suggested report mentioned 0.15 or 0.2 for risk labels
        "ZSCORE_THRESHOLD": 1.0,
        "MIN_BACKTEST_PNL": 0.0,
        "HEDGE_STABILITY_THRESHOLD": 2.0,
        "CORRELATION_WINDOW": 8,
        "RECENT_CORR_THRESHOLD": 0.05,
    },
    "aggressive": {
        "MIN_CORRELATION": 0.3,
        "MAX_P_VALUE": 0.5,
        "ZSCORE_THRESHOLD": 1.0,
        "MIN_BACKTEST_PNL": 0.2,
        "HEDGE_STABILITY_THRESHOLD": 1.0,
        "CORRELATION_WINDOW": 20,
        "RECENT_CORR_THRESHOLD": 0.05,
    },
}
ACTIVE_PROFILE_NAME = "balanced"

# General Trading Parameters (can be overridden by profiles if structured differently)
TIMEFRAME = "1d"
FEE_RATE = 0.001
ZSCORE_CLOSE_THRESHOLD = 0.5
MIN_DATA_POINTS_GENERAL = 8 # General minimum, specific uses might need more (e.g., correlation window)
MAX_LEVERAGE = 10
MIN_LEVERAGE = 2 # Ensure this is used or integrated with position sizing
HEDGE_RATIO_MIN = 0.005 # Original: 0.005. Suggested report: 0.1
HEDGE_RATIO_MAX = 200.0 # Original: 200.0. Suggested report: 10
MAX_POSITION_PER_SYMBOL = 1.0 # This seems like a percentage of portfolio, clarify usage
SLIPPAGE_TOLERANCE = 0.01
MIN_POSITION_SIZE_USD = 5.0 # USDT
POSITION_TIME_LIMIT_HOURS = 24
STOP_LOSS_MULTIPLIER_ATR = 1.5 # Based on ATR, needs ATR calculation for symbols
TAKE_PROFIT_THRESHOLD_ZSCORE = 0.2 # e.g. close if Z-score reaches this value from the mean
NOTIFICATION_THRESHOLD_PNL = 5.0 # PnL in USDT for notifications

# Symbol Exclusions
EXCLUDED_SYMBOLS = {"SUI", "WIF", "POPCAT"}
MIN_QUOTE_VOLUME_USDT = 5_000_000
TOP_N_SYMBOLS_BY_VOLUME = 50

# Backtesting Parameters
BACKTEST_DAYS = 100

# API Rate Limits
CCXT_RATE_LIMIT_DELAY = 0.1 # seconds

# Other constants
DEFAULT_RETRY_ATTEMPTS = 3
DEFAULT_RETRY_WAIT_SECONDS = 2

