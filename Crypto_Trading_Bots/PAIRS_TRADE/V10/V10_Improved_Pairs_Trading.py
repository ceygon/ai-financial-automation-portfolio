# V10_Improved_Pairs_Trading.py
# Rewritten based on improvement suggestions for V9_Enhanced_Pairs_Trading1MAYSON.py

import asyncio
import json
import logging
import os
import sys
import warnings
from datetime import datetime, timedelta, timezone
import io
import pickle
import time
from itertools import combinations

import ccxt.async_support as ccxt
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
import telegram
import tenacity
from arch import arch_model
from colorama import Fore, Style, init as colorama_init
from statsmodels.tsa.stattools import coint
from tabulate import tabulate
from tqdm import tqdm
from scipy.stats import pearsonr
# RandomForestClassifier was imported in the original but not used. Will omit for now unless a specific use case arises.
# import seaborn as sns # Seaborn was used for a plot in a function not directly called in main, will add if that function is re-implemented

# --- Configuration Import --- #
try:
    import config_v10 as cfg
except ImportError:
    print("ERROR: Configuration file config_v10.py not found. Please ensure it exists in the same directory.")
    sys.exit(1)

# --- Directory and File Management --- #
def ensure_directories():
    """Ensures all necessary directories from config exist."""
    os.makedirs(cfg.RESULTS_DIR, exist_ok=True)
    if cfg.PRICE_DATA_CACHE_FILE:
        os.makedirs(os.path.dirname(cfg.PRICE_DATA_CACHE_FILE), exist_ok=True)
    os.makedirs(cfg.PAIR_ANALYSIS_CACHE_DIR, exist_ok=True)
    # logger.info("Required directories ensured.") # Removed to avoid potential error

# --- Initializations --- #
colorama_init(autoreset=True)
warnings.filterwarnings("ignore", category=UserWarning) # Filter specific warnings if needed

# Önce klasörleri oluştur
ensure_directories()
# Sonra loglamayı başlat
setup_logging()
logger = logging.getLogger(__name__)

# --- Constants from Config (with fallbacks or direct use) --- #
# Profiles
ACTIVE_PROFILE = cfg.PROFILES.get(cfg.ACTIVE_PROFILE_NAME, cfg.PROFILES["balanced"]) # Default to balanced if not found
MIN_CORRELATION = ACTIVE_PROFILE["MIN_CORRELATION"]
MAX_P_VALUE = ACTIVE_PROFILE["MAX_P_VALUE"]
ZSCORE_THRESHOLD = ACTIVE_PROFILE["ZSCORE_THRESHOLD"]
MIN_BACKTEST_PNL = ACTIVE_PROFILE["MIN_BACKTEST_PNL"]
HEDGE_STABILITY_THRESHOLD = ACTIVE_PROFILE["HEDGE_STABILITY_THRESHOLD"]
CORRELATION_WINDOW = ACTIVE_PROFILE["CORRELATION_WINDOW"]
RECENT_CORR_THRESHOLD_FACTOR = ACTIVE_PROFILE["RECENT_CORR_THRESHOLD"]

# --- Helper Functions --- #

def get_config_value(key, default=None):
    """Safely retrieves a value from the configuration."""
    return getattr(cfg, key, default)

# --- API Key Management --- #
def read_api_keys(file_path=cfg.API_KEYS_FILE):
    """Reads API keys from the specified file."""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        api_key = None
        api_secret = None
        for line in lines:
            line = line.strip()
            if line.startswith("API_KEY="):
                api_key = line.split("=", 1)[1]
            elif line.startswith("API_SECRET="):
                api_secret = line.split("=", 1)[1]
        
        if not api_key or not api_secret:
            logger.error(f"API_KEY or API_SECRET not found or empty in {file_path}.")
            raise ValueError("API keys are missing or invalid in the key file.")
        logger.info("API keys read successfully.")
        return api_key, api_secret
    except FileNotFoundError:
        logger.error(f"API key file not found: {file_path}. Please create it with your API_KEY and API_SECRET.")
        raise
    except ValueError as e:
        logger.error(f"Error processing API key file: {e}")
        raise
    except Exception as e:
        logger.error(f"An unexpected error occurred while reading API keys: {e}")
        raise

# --- Telegram Notifications --- #
async def send_telegram_message(message, chat_id=None, bot_token=None, thread_id=None):
    """Sends a message to Telegram."""
    chat_id = chat_id or get_config_value("TELEGRAM_CHAT_ID")
    bot_token = bot_token or get_config_value("TELEGRAM_BOT_TOKEN")

    if not bot_token or not chat_id or bot_token == "YOUR_TELEGRAM_BOT_TOKEN":
        logger.warning("Telegram bot token or chat ID is not configured. Skipping notification.")
        return

    try:
        bot = telegram.Bot(token=bot_token)
        await bot.send_message(
            chat_id=chat_id,
            text=message,
            message_thread_id=thread_id,
            parse_mode=telegram.constants.ParseMode.MARKDOWN # Or HTML, if preferred
        )
        logger.info(f"Telegram notification sent: {message[:50]}...")
    except telegram.error.TelegramError as e:
        logger.error(f"Telegram API error: {e} - Failed to send notification: {message[:50]}...")
    except Exception as e:
        logger.error(f"Failed to send Telegram notification: {e} - Message: {message[:50]}...")

async def send_telegram_photo(photo_buffer, caption="", chat_id=None, bot_token=None, thread_id=None):
    """Sends a photo to Telegram."""
    chat_id = chat_id or get_config_value("TELEGRAM_CHAT_ID")
    bot_token = bot_token or get_config_value("TELEGRAM_BOT_TOKEN")

    if not bot_token or not chat_id or bot_token == "YOUR_TELEGRAM_BOT_TOKEN":
        logger.warning("Telegram bot token or chat ID is not configured. Skipping photo notification.")
        return

    try:
        bot = telegram.Bot(token=bot_token)
        photo_buffer.seek(0)
        await bot.send_photo(
            chat_id=chat_id,
            photo=photo_buffer,
            caption=caption,
            message_thread_id=thread_id
        )
        logger.info(f"Telegram photo sent with caption: {caption[:50]}...")
    except telegram.error.TelegramError as e:
        logger.error(f"Telegram API error: {e} - Failed to send photo: {caption[:50]}...")
    except Exception as e:
        logger.error(f"Failed to send Telegram photo: {e} - Caption: {caption[:50]}...")

async def send_spread_graph_telegram(spread_data, pair_name, thread_id=None):
    """Generates and sends a spread graph to Telegram."""
    if not isinstance(spread_data, (pd.Series, np.ndarray, list)) or len(spread_data) == 0:
        logger.warning(f"Spread data for {pair_name} is empty or invalid. Cannot send graph.")
        return

    try:
        plt.figure(figsize=(12, 6))
        plt.plot(spread_data, label="Spread")
        mean_spread = np.mean(spread_data)
        plt.axhline(y=mean_spread, color="r", linestyle="--", label=f"Mean: {mean_spread:.4f}")
        
        # Add Z-score thresholds if applicable and available
        # Example: plt.axhline(y=mean_spread + ZSCORE_THRESHOLD * np.std(spread_data), color='g', linestyle=':', label='Upper Z-Score')
        # plt.axhline(y=mean_spread - ZSCORE_THRESHOLD * np.std(spread_data), color='g', linestyle=':', label='Lower Z-Score')
        
        plt.title(f"{pair_name} Spread Chart")
        plt.xlabel("Time Period")
        plt.ylabel("Spread Value")
        plt.legend()
        plt.grid(True)
        
        buf = io.BytesIO()
        plt.savefig(buf, format="png", bbox_inches="tight")
        plt.close() # Close the plot to free memory
        
        await send_telegram_photo(buf, caption=f"Spread chart for {pair_name}", thread_id=thread_id)
        logger.info(f"Spread graph for {pair_name} sent to Telegram.")
    except Exception as e:
        logger.error(f"Error generating or sending spread graph for {pair_name}: {e}")
        await send_telegram_message(f"Error generating spread graph for {pair_name}: {e}", thread_id=thread_id)

# --- Cache Management --- #
# Price Data Cache (Single file for all symbols, as in original)
def load_price_data_cache():
    """Loads the main price data cache if fresh."""
    cache_file = get_config_value("PRICE_DATA_CACHE_FILE")
    cache_duration_hours = get_config_value("CACHE_DURATION_HOURS", 4)
    if not os.path.exists(cache_file):
        logger.info(f"Price data cache file {cache_file} not found.")
        return None
    try:
        with open(cache_file, "rb") as f:
            cached_content = pickle.load(f)
        
        cache_timestamp = cached_content.get("timestamp")
        if cache_timestamp.tzinfo is None:
            cache_timestamp = cache_timestamp.replace(tzinfo=timezone.utc)
        
        now_utc = datetime.now(timezone.utc)
        if (now_utc - cache_timestamp).total_seconds() / 3600 < cache_duration_hours:
            logger.info(f"Price data cache {cache_file} is fresh and loaded.")
            return cached_content.get("data")
        else:
            logger.info(f"Price data cache {cache_file} is stale.")
            return None
    except (EOFError, pickle.UnpicklingError) as e:
        logger.error(f"Error loading or unpickling price data cache {cache_file}: {e}. Cache will be rebuilt.")
        return None
    except Exception as e:
        logger.error(f"Unexpected error loading price data cache {cache_file}: {e}")
        return None

def save_price_data_cache(data_df):
    """Saves the main price data to cache."""
    cache_file = get_config_value("PRICE_DATA_CACHE_FILE")
    try:
        with open(cache_file, "wb") as f:
            pickle.dump({"timestamp": datetime.now(timezone.utc), "data": data_df}, f)
        logger.info(f"Price data saved to cache: {cache_file}")
    except Exception as e:
        logger.error(f"Error saving price data to cache {cache_file}: {e}")

# Individual Symbol Cache (More granular, for fetch_historical_data)
def get_symbol_cache_path(symbol, timeframe):
    cache_dir = os.path.dirname(get_config_value("PRICE_DATA_CACHE_FILE")) # Store in same dir for simplicity
    return os.path.join(cache_dir, f"{symbol.replace('/', '_')}_{timeframe}_cache.pkl")

def load_symbol_from_cache(symbol, timeframe):
    path = get_symbol_cache_path(symbol, timeframe)
    max_age_seconds = get_config_value("MAX_CACHE_AGE_SECONDS", 3600)
    if os.path.exists(path):
        try:
            file_mod_time = datetime.fromtimestamp(os.path.getmtime(path), tz=timezone.utc)
            if (datetime.now(timezone.utc) - file_mod_time).total_seconds() < max_age_seconds:
                df = pd.read_pickle(path)
                logger.debug(f"Loaded {symbol} {timeframe} data from fresh cache: {path}")
                return df
            else:
                logger.debug(f"Cache for {symbol} {timeframe} is stale: {path}")
        except Exception as e:
            logger.warning(f"Could not load {symbol} {timeframe} from cache file {path}: {e}")
    return None

def save_symbol_to_cache(df, symbol, timeframe):
    path = get_symbol_cache_path(symbol, timeframe)
    try:
        df.to_pickle(path)
        logger.debug(f"Saved {symbol} {timeframe} data to cache: {path}")
    except Exception as e:
        logger.warning(f"Could not save {symbol} {timeframe} to cache file {path}: {e}")

# Pair Analysis Cache (To avoid re-analyzing same pairs frequently)
def get_pair_analysis_cache_path(pair_key):
    return os.path.join(cfg.PAIR_ANALYSIS_CACHE_DIR, f"{pair_key.replace('-', '_')}_analysis.json")

def load_pair_analysis_cache(pair_key):
    path = get_pair_analysis_cache_path(pair_key)
    cache_duration_hours = get_config_value("CACHE_DURATION_HOURS", 1) # Shorter cache for analysis
    if os.path.exists(path):
        try:
            with open(path, "r") as f:
                data = json.load(f)
            timestamp_str = data.get("timestamp")
            if timestamp_str:
                cache_time = datetime.fromisoformat(timestamp_str)
                if (datetime.now(timezone.utc) - cache_time).total_seconds() / 3600 < cache_duration_hours:
                    logger.debug(f"Loaded fresh analysis for {pair_key} from cache.")
                    return data.get("analysis_result")
                else:
                    logger.debug(f"Analysis cache for {pair_key} is stale.")
        except Exception as e:
            logger.warning(f"Error loading pair analysis cache for {pair_key}: {e}")
    return None

def save_pair_analysis_cache(analysis_result, pair_key):
    path = get_pair_analysis_cache_path(pair_key)
    try:
        with open(path, "w") as f:
            json.dump({"timestamp": datetime.now(timezone.utc).isoformat(), "analysis_result": analysis_result}, f, indent=2)
        logger.debug(f"Saved analysis for {pair_key} to cache.")
    except Exception as e:
        logger.warning(f"Error saving pair analysis cache for {pair_key}: {e}")

# ... (More functions will be added here for CCXT interaction, data fetching, analysis, trading logic, etc.) ...

async def main():
    logger.info("Starting V10 Improved Pairs Trading Bot")
    await send_telegram_message("🚀 V10 Pairs Trading Bot Started")
    
    try:
        api_key, api_secret = read_api_keys()
    except Exception as e:
        logger.critical(f"Failed to initialize API keys: {e}. Bot cannot continue.")
        await send_telegram_message(f"CRITICAL: Bot failed to start. API key issue: {e}")
        return

    # Initialize CCXT exchange
    # ... (To be implemented: get_futures_exchange)

    # Fetch symbols
    # ... (To be implemented: get_tradable_symbols)

    # Fetch historical data
    # ... (To be implemented: fetch_all_historical_data_improved)

    # Main trading loop or logic
    # ... (To be implemented)
    
    logger.info("V10 Improved Pairs Trading Bot finished its run (or main logic placeholder reached).")
    await send_telegram_message("🏁 V10 Pairs Trading Bot run completed (placeholder).")

if __name__ == "__main__":
    # Windows specific asyncio policy (from original)
    if sys.platform.startswith("win"):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot shutdown requested by user (KeyboardInterrupt).")
    except Exception as e:
        logger.critical(f"Unhandled exception in main: {e}", exc_info=True)
        # Try to send a final Telegram message if possible
        asyncio.run(send_telegram_message(f"CRITICAL: Bot crashed with unhandled exception: {e}"))
    finally:
        logger.info("Bot shutting down.")




# --- CCXT Exchange Interaction --- #
@tenacity.retry(
    stop=tenacity.stop_after_attempt(get_config_value("DEFAULT_RETRY_ATTEMPTS", 3)),
    wait=tenacity.wait_fixed(get_config_value("DEFAULT_RETRY_WAIT_SECONDS", 2)),
    before_sleep=tenacity.before_sleep_log(logger, logging.INFO),
    reraise=True
)
async def get_futures_exchange(api_key, api_secret):
    """Initializes and returns a CCXT Binance Futures exchange instance."""
    logger.info("Initializing Binance Futures exchange...")
    try:
        exchange = ccxt.binance({
            "apiKey": api_key,
            "secret": api_secret,
            "enableRateLimit": True,
            "options": {"defaultType": "future"},
        })
        await exchange.load_markets(True) # Force reload markets
        # exchange.check_required_credentials() # This might raise an error if keys are wrong but connection is ok
        logger.info("Binance Futures exchange initialized successfully.")
        return exchange
    except ccxt.AuthenticationError as e:
        logger.error(f"CCXT Authentication Error: {e}. Please check your API keys.")
        raise
    except ccxt.NetworkError as e:
        logger.error(f"CCXT Network Error: {e}. Check internet connection or Binance status.")
        raise
    except Exception as e:
        logger.error(f"Failed to initialize Binance Futures exchange: {e}")
        raise

@tenacity.retry(
    stop=tenacity.stop_after_attempt(get_config_value("DEFAULT_RETRY_ATTEMPTS", 3)),
    wait=tenacity.wait_fixed(get_config_value("DEFAULT_RETRY_WAIT_SECONDS", 2)),
    before_sleep=tenacity.before_sleep_log(logger, logging.INFO),
    reraise=True
)
async def get_tradable_symbols(exchange, limit=None, min_volume_usdt=None):
    """Fetches and filters tradable USDT-margined futures symbols based on volume."""
    limit = limit or get_config_value("TOP_N_SYMBOLS_BY_VOLUME", 50)
    min_volume_usdt = min_volume_usdt or get_config_value("MIN_QUOTE_VOLUME_USDT", 5000000)
    excluded_symbols = get_config_value("EXCLUDED_SYMBOLS", set())
    logger.info(f"Fetching tradable symbols. Limit: {limit}, Min Volume: {min_volume_usdt}, Excluded: {excluded_symbols}")

    try:
        markets = await exchange.load_markets()
        futures_markets = [
            market for market in markets.values()
            if market.get("type") == "future" and 
               market.get("active") and 
               market.get("quote", "").upper() == "USDT" and 
               market.get("linear") # Ensure they are linear contracts (USDT margined)
        ]
        
        symbols_with_volume = []
        for market_data in tqdm(futures_markets, desc="Fetching Tickers for Volume"):
            try:
                if not market_data or not market_data.get("symbol"):
                    logger.debug(f"Skipping market due to missing data: {market_data}")
                    continue

                market_symbol_ccxt = market_data["symbol"] # e.g., BTC/USDT:USDT
                base_currency = market_data.get("base") # e.g., BTC

                if not base_currency or base_currency in excluded_symbols:
                    logger.debug(f"Skipping excluded or invalid base symbol: {base_currency}")
                    continue

                # Check if already processed to avoid duplicate API calls for same base if multiple contracts exist
                if any(s["symbol"] == base_currency for s in symbols_with_volume):
                    logger.debug(f"Base symbol {base_currency} already processed for volume.")
                    continue

                ticker = await exchange.fetch_ticker(market_symbol_ccxt)
                quote_volume = ticker.get("quoteVolume")
                
                if quote_volume is not None and quote_volume > min_volume_usdt:
                    symbols_with_volume.append({"symbol": base_currency, "volume": quote_volume, "market_symbol_ccxt": market_symbol_ccxt})
                else:
                    logger.debug(f"Symbol {base_currency} ({market_symbol_ccxt}) volume {quote_volume} below threshold {min_volume_usdt}")
                await asyncio.sleep(get_config_value("CCXT_RATE_LIMIT_DELAY", 0.1))

            except ccxt.NetworkError as e:
                logger.warning(f"Network error fetching ticker for {market_data.get('symbol', 'N/A')}: {e}. Skipping symbol.")
                await asyncio.sleep(get_config_value("CCXT_RATE_LIMIT_DELAY", 0.1) * 5) # Longer sleep on network error
            except ccxt.ExchangeError as e:
                logger.warning(f"Exchange error fetching ticker for {market_data.get('symbol', 'N/A')}: {e}. Skipping symbol.")
            except Exception as e:
                logger.warning(f"Error fetching ticker for {market_data.get('symbol', 'N/A')}: {e}. Skipping symbol.")
        
        symbols_with_volume.sort(key=lambda x: x["volume"], reverse=True)
        
        top_symbols_data = symbols_with_volume[:limit]
        top_symbols_list = [s["symbol"] for s in top_symbols_data]
        
        logger.info(f"Found {len(top_symbols_list)} tradable symbols meeting criteria: {top_symbols_list}")
        if not top_symbols_list:
            logger.warning("No symbols met the trading criteria. Check volume thresholds or market conditions.")
            await send_telegram_message("⚠️ No tradable symbols found meeting criteria. Bot may not find pairs.")
        
        return top_symbols_data # Return list of dicts with symbol and market_symbol_ccxt

    except Exception as e:
        logger.error(f"Failed to get tradable symbols: {e}", exc_info=True)
        await send_telegram_message(f"❌ Error fetching tradable symbols: {e}")
        return []

# --- Historical Data Fetching --- #
@tenacity.retry(
    stop=tenacity.stop_after_attempt(get_config_value("DEFAULT_RETRY_ATTEMPTS", 3)),
    wait=tenacity.wait_fixed(get_config_value("DEFAULT_RETRY_WAIT_SECONDS", 2)),
    before_sleep=tenacity.before_sleep_log(logger, logging.INFO),
    reraise=True
)
async def fetch_historical_data_for_symbol(exchange, market_symbol_ccxt, base_symbol, timeframe, days, min_data_points):
    """Fetches historical OHLCV data for a single symbol, using cache."""
    logger.debug(f"Fetching historical data for {base_symbol} ({market_symbol_ccxt}), Timeframe: {timeframe}, Days: {days}")
    
    cached_df = load_symbol_from_cache(base_symbol, timeframe)
    if cached_df is not None and len(cached_df) >= min_data_points:
        # Ensure index is datetime and UTC localized if loaded from cache
        if not isinstance(cached_df.index, pd.DatetimeIndex):
            cached_df.index = pd.to_datetime(cached_df.index, utc=True)
        elif cached_df.index.tzinfo is None:
            cached_df.index = cached_df.index.tz_localize("UTC")
        logger.info(f"Loaded {base_symbol} data from fresh cache.")
        return cached_df

    since = exchange.parse8601((datetime.now(timezone.utc) - timedelta(days=days)).isoformat())
    all_klines = []
    limit_per_fetch = 1000 # Max limit for Binance

    while True:
        try:
            logger.debug(f"Fetching klines for {market_symbol_ccxt} since {exchange.iso8601(since)}")
            klines = await exchange.fetch_ohlcv(market_symbol_ccxt, timeframe, since, limit_per_fetch)
            if not klines:
                logger.debug(f"No more klines returned for {market_symbol_ccxt} at {exchange.iso8601(since)}.")
                break
            
            all_klines.extend(klines)
            new_since = klines[-1][0] + exchange.parse_timeframe(timeframe) * 1000 # Next millisecond after last kline
            
            if new_since == since: # No new data, break to avoid infinite loop
                 logger.debug(f"No new timestamp progression for {market_symbol_ccxt}, breaking fetch loop.")
                 break
            since = new_since

            if len(klines) < limit_per_fetch:
                logger.debug(f"Fetched last batch of klines for {market_symbol_ccxt} (less than limit).")
                break
            
            await asyncio.sleep(get_config_value("CCXT_RATE_LIMIT_DELAY", 0.1))
        except ccxt.RateLimitExceeded as e:
            logger.warning(f"Rate limit exceeded for {market_symbol_ccxt}: {e}. Sleeping for {e.args[0] if e.args else 60}s...")
            await asyncio.sleep(e.args[0] if e.args and isinstance(e.args[0], (int, float)) else 60)
        except ccxt.NetworkError as e:
            logger.warning(f"Network error fetching OHLCV for {market_symbol_ccxt}: {e}. Retrying as per tenacity.")
            raise # Reraise to let tenacity handle retries
        except Exception as e:
            logger.error(f"Error fetching OHLCV for {market_symbol_ccxt}: {e}", exc_info=True)
            # Decide if this should break or retry. For now, break specific symbol fetch.
            return pd.DataFrame() # Return empty if error for this symbol

    if not all_klines:
        logger.warning(f"No historical data fetched for {base_symbol} ({market_symbol_ccxt}).")
        return pd.DataFrame()

    df = pd.DataFrame(all_klines, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df.set_index("timestamp", inplace=True)
    df.rename(columns={"close": base_symbol, 
                       "open": f"{base_symbol}_open", 
                       "high": f"{base_symbol}_high", 
                       "low": f"{base_symbol}_low", 
                       "volume": f"{base_symbol}_volume"}, inplace=True)
    
    # Keep only necessary columns for pair trading (close, high, low for ATR)
    df = df[[base_symbol, f"{base_symbol}_high", f"{base_symbol}_low"]]

    if len(df) < min_data_points:
        logger.warning(f"Insufficient data points for {base_symbol} after fetch: {len(df)} < {min_data_points}")
        return pd.DataFrame() # Return empty if not enough data

    save_symbol_to_cache(df, base_symbol, timeframe)
    logger.info(f"Fetched and cached {len(df)} data points for {base_symbol}.")
    return df

async def fetch_all_historical_data_improved(exchange, symbols_data, days, timeframe, min_data_points_pair_analysis):
    """Fetches historical data for all symbols, combining results into a single DataFrame."""
    logger.info(f"Fetching historical data for {len(symbols_data)} symbols. Days: {days}, Timeframe: {timeframe}")
    
    # Try loading from the main cache first (as in original logic)
    # This part can be enhanced or removed if individual symbol caching is preferred as primary
    cached_main_df = load_price_data_cache()
    if cached_main_df is not None:
        # Check if cached_main_df contains all required symbols and has enough data
        # This check needs to be robust. For now, assume if it exists and is fresh, it's usable.
        # A more robust check would verify columns and data length per symbol.
        logger.info("Main price data cache loaded. Using it as a base.")
        # Potentially, one could still update this cache with newer data for symbols.
        # For now, if main cache is fresh, we might return it directly if it covers all symbols.
        # However, the original logic updated it, so we'll follow that pattern.

    all_symbol_dfs = []
    # Use tqdm for progress bar
    for symbol_info in tqdm(symbols_data, desc="Fetching Historical Data"):
        base_symbol = symbol_info["symbol"]
        market_symbol_ccxt = symbol_info["market_symbol_ccxt"]
        try:
            # min_data_points should be at least CORRELATION_WINDOW for analysis
            df_symbol = await fetch_historical_data_for_symbol(exchange, market_symbol_ccxt, base_symbol, timeframe, days, min_data_points_pair_analysis)
            if not df_symbol.empty:
                # Ensure the column name is just the base_symbol for the 'close' price for easier merging
                # The fetch_historical_data_for_symbol already renames 'close' to base_symbol
                all_symbol_dfs.append(df_symbol)
        except Exception as e:
            logger.error(f"Failed to fetch data for {base_symbol}: {e}. Skipping this symbol.")
            await send_telegram_message(f"⚠️ Error fetching data for {base_symbol}: {e}. It will be excluded from this run.")
            continue # Skip to next symbol
    
    if not all_symbol_dfs:
        logger.error("No historical data could be fetched for any symbol.")
        await send_telegram_message("❌ Critical: No historical data fetched for any symbol. Bot cannot proceed.")
        return pd.DataFrame()

    # Combine all dataframes. Use outer join to keep all timestamps, then ffill/bfill for NaNs if appropriate.
    # For close prices used in pair trading, usually, we need aligned timestamps.
    # Concatenating on axis=1 and selecting only the close prices (named by base_symbol).
    
    # Select only the 'close' price columns (which are named as base_symbol)
    close_price_dfs = []
    for df in all_symbol_dfs:
        base_sym = [col for col in df.columns if not (
equirement_col.endswith("_high") or col.endswith("_low"))][0]
        close_price_dfs.append(df[[base_sym]])
        
    if not close_price_dfs:
        logger.error("No close price dataframes to merge.")
        return pd.DataFrame()

    combined_df = pd.concat(close_price_dfs, axis=1)
    
    # Handle NaNs: forward fill then backward fill to fill gaps reasonably
    # This is a common approach but might not be ideal for all strategies.
    # Consider interpolation or other methods if needed.
    # For pairs trading, it's often better to drop pairs with too many NaNs after alignment.
    # combined_df.fillna(method=	ext"ffill", inplace=True)
    # combined_df.fillna(method=	ext"bfill", inplace=True)
    # For now, we will rely on pair analysis to handle NaNs by dropping series with insufficient common data points.

    # Filter columns (symbols) that still have too few data points after merging
    # This is important because outer join might introduce many NaNs for symbols with different start/end dates
    final_columns = []
    for col in combined_df.columns:
        if combined_df[col].dropna().shape[0] >= min_data_points_pair_analysis:
            final_columns.append(col)
        else:
            logger.warning(f"Symbol {col} has insufficient data ({combined_df[col].dropna().shape[0]}) after merge, removing.")

    if not final_columns:
        logger.error("No symbols have sufficient data after merging all historical data.")
        return pd.DataFrame()
        
    final_df = combined_df[final_columns]

    # Save the newly combined and potentially updated data to the main cache
    save_price_data_cache(final_df)
    logger.info(f"Successfully fetched and combined historical data for {len(final_df.columns)} symbols.")
    return final_df


# Update main function to use these
async def main():
    logger.info("Starting V10 Improved Pairs Trading Bot")
    await send_telegram_message("🚀 V10 Pairs Trading Bot Started")
    
    try:
        api_key, api_secret = read_api_keys()
    except Exception as e:
        logger.critical(f"Failed to initialize API keys: {e}. Bot cannot continue.")
        await send_telegram_message(f"CRITICAL: Bot failed to start. API key issue: {e}")
        return

    exchange = None
    try:
        exchange = await get_futures_exchange(api_key, api_secret)
    except Exception as e:
        logger.critical(f"Failed to initialize CCXT exchange: {e}. Bot cannot continue.")
        await send_telegram_message(f"CRITICAL: Bot failed to start. Exchange connection issue: {e}")
        return

    min_data_points_for_analysis = max(get_config_value("MIN_DATA_POINTS_GENERAL", 8), CORRELATION_WINDOW)
    
    tradable_symbols_data = await get_tradable_symbols(exchange)
    if not tradable_symbols_data or len(tradable_symbols_data) < 2:
        logger.error("Not enough tradable symbols found (<2). Bot cannot form pairs.")
        await send_telegram_message("❌ Not enough tradable symbols found (<2). Bot will exit.")
        return

    price_data_df = await fetch_all_historical_data_improved(
        exchange, 
        tradable_symbols_data, 
        days=get_config_value("BACKTEST_DAYS", 100), 
        timeframe=get_config_value("TIMEFRAME", "1d"),
        min_data_points_pair_analysis=min_data_points_for_analysis
    )

    if price_data_df.empty or len(price_data_df.columns) < 2:
        logger.error("Failed to fetch/process historical price data for at least 2 symbols. Bot cannot form pairs.")
        await send_telegram_message("❌ Failed to get sufficient price data. Bot will exit.")
        return
    
    logger.info(f"Price data for {len(price_data_df.columns)} symbols ready. Shape: {price_data_df.shape}")

    # --- Generate Pairs and Analyze --- #
    # Ensure symbols in price_data_df are used for pairing, as some might have been dropped
    available_symbols_for_pairing = [s_info for s_info in tradable_symbols_data if s_info["symbol"] in price_data_df.columns]
    if len(available_symbols_for_pairing) < 2:
        logger.error("Not enough symbols with data for pairing (<2). Bot cannot proceed.")
        await send_telegram_message("❌ Not enough symbols with data for pairing (<2). Bot will exit.")
        return

    logger.info(f"Generating pairs from {len(available_symbols_for_pairing)} symbols with data.")
    potential_pairs = list(combinations(available_symbols_for_pairing, 2))
    logger.info(f"Generated {len(potential_pairs)} potential pairs.")

    trading_signals = []
    for pair_symbols_data in tqdm(potential_pairs, desc="Analyzing Pairs"):
        s1_data, s2_data = pair_symbols_data
        try:
            analysis_result = await analyze_pair_v10(
                exchange,
                price_data_df,
                s1_data["symbol"],
                s2_data["symbol"],
                s1_data["market_symbol_ccxt"],
                s2_data["market_symbol_ccxt"]
            )
            if analysis_result and analysis_result.get("action") != "NONE":
                trading_signals.append(analysis_result)
        except Exception as e:
            logger.error(f"Error analyzing pair {s1_data['symbol']}-{s2_data['symbol']}: {e}", exc_info=True)
            await send_telegram_message(f"⚠️ Error analyzing {s1_data['symbol']}-{s2_data['symbol']}: {e}")
        await asyncio.sleep(0.05) # Small delay between analyses

    if trading_signals:
        logger.info(f"Found {len(trading_signals)} trading signals:")
        for signal in trading_signals:
            logger.info(f"  - {signal['pair_key']}: {signal['action']}, Z-Score: {signal['current_zscore']:.2f}")
            # Attempt to execute trade for each signal
            # Portfolio balance needs to be managed if multiple trades are opened
            await execute_trade_v10(exchange, signal, 1000.0) # Pass current balance
    else:
        logger.info("No trading signals found in this run.")
        await send_telegram_message("ℹ️ No new trading signals found in this analysis cycle.")

    # --- Placeholder for ongoing position management --- #
    # open_positions = get_open_pairs_v10() # Load from file
    # if open_positions:
    #    await check_open_positions_v10(exchange, open_positions, price_data_df)

    logger.info("V10 Improved Pairs Trading Bot - Main analysis cycle completed.")
    await send_telegram_message("🏁 V10 Pairs Trading Bot - Analysis cycle finished.")




# --- Trade Execution and Position Management (Stubs and Basic Structure) --- #

def get_open_pairs_v10():
    """Loads currently open pairs from the JSON file."""
    open_pairs_file = os.path.join(cfg.RESULTS_DIR, cfg.OPEN_PAIRS_FILE)
    try:
        if not os.path.exists(open_pairs_file):
            return []
        with open(open_pairs_file, "r", encoding="utf-8") as f:
            open_pairs = json.load(f)
        # Deduplication logic from original, good practice
        seen_pairs_keys = set()
        cleaned_pairs = []
        for p_data in open_pairs:
            # Ensure essential keys exist before forming pair_key
            if "symbol1_base" in p_data and "symbol2_base" in p_data:
                pair_key = f"{p_data["symbol1_base"]}-{p_data["symbol2_base"]}"
                if pair_key not in seen_pairs_keys:
                    seen_pairs_keys.add(pair_key)
                    cleaned_pairs.append(p_data)
                else:
                    logger.warning(f"Duplicate open pair {pair_key} found and removed during load.")
            else:
                logger.warning(f"Malformed pair data in open_pairs file: {p_data}")
        
        if len(cleaned_pairs) != len(open_pairs):
             # If duplicates were removed, re-save the cleaned list
            with open(open_pairs_file, "w", encoding="utf-8") as f:
                json.dump(cleaned_pairs, f, indent=2, ensure_ascii=False)
            logger.info("Open pairs file cleaned of duplicates.")
        return cleaned_pairs
    except json.JSONDecodeError as e:
        logger.error(f"Error decoding JSON from {open_pairs_file}: {e}. Returning empty list.")
        # Optionally, rename the corrupted file to allow a fresh start
        # os.rename(open_pairs_file, open_pairs_file + ".corrupted_" + datetime.now().strftime("%Y%m%d%H%M%S"))
        return []
    except Exception as e:
        logger.error(f"Error loading open pairs from {open_pairs_file}: {e}")
        return []

async def save_open_pair_v10(pair_analysis_result, position_details):
    """Saves a newly opened pair trade to the JSON file."""
    open_pairs_file = os.path.join(cfg.RESULTS_DIR, cfg.OPEN_PAIRS_FILE)
    open_pairs = get_open_pairs_v10() # Load existing

    # Check if pair already exists (should ideally not happen if logic is correct)
    pair_key = pair_analysis_result["pair_key"]
    if any(p.get("pair_key") == pair_key for p in open_pairs):
        logger.warning(f"Attempted to save an already open pair: {pair_key}. Skipping save.")
        # This might indicate a need to update an existing entry rather than add a new one
        # For now, we prevent duplicates.
        return

    new_pair_entry = {
        **pair_analysis_result, # Spread all analysis results
        "position_details": position_details, # e.g., entry prices, sizes, order IDs
        "open_timestamp": datetime.now(timezone.utc).isoformat(),
        "status": "OPEN",
        "current_pnl": 0.0,
        "max_drawdown_session": 0.0, # Tracks drawdown for this specific open position
        "max_profit_session": 0.0
    }
    open_pairs.append(new_pair_entry)

    try:
        with open(open_pairs_file, "w", encoding="utf-8") as f:
            json.dump(open_pairs, f, indent=2, ensure_ascii=False)
        logger.info(f"Successfully saved open pair: {pair_key}")
        await send_telegram_message(f"✅ Position Opened: {pair_key} | {pair_analysis_result['action']}")
    except Exception as e:
        logger.error(f"Error saving open pair {pair_key} to {open_pairs_file}: {e}")
        await send_telegram_message(f"⚠️ Error saving open pair {pair_key}: {e}")

def remove_closed_pair_v10(pair_key_to_close):
    """Removes a closed pair from the JSON file."""
    open_pairs_file = os.path.join(cfg.RESULTS_DIR, cfg.OPEN_PAIRS_FILE)
    open_pairs = get_open_pairs_v10()
    
    updated_pairs = [p for p in open_pairs if p.get("pair_key") != pair_key_to_close]
    
    if len(updated_pairs) == len(open_pairs):
        logger.warning(f"Attempted to remove non-existent or already removed pair: {pair_key_to_close}")
        return False # Not found

    try:
        with open(open_pairs_file, "w", encoding="utf-8") as f:
            json.dump(updated_pairs, f, indent=2, ensure_ascii=False)
        logger.info(f"Successfully removed closed pair: {pair_key_to_close}")
        # Telegram notification for closure would typically happen in the closing function itself with PnL details
        return True
    except Exception as e:
        logger.error(f"Error removing pair {pair_key_to_close} from {open_pairs_file}: {e}")
        return False

async def calculate_position_size(exchange, symbol_base, symbol_mkt_ccxt, available_capital_usd, risk_per_trade_pct, atr_value, current_price):
    """Calculates position size based on ATR and risk percentage. (Simplified)"""
    if atr_value == 0 or pd.isna(atr_value) or current_price == 0 or pd.isna(current_price):
        logger.warning(f"Invalid ATR ({atr_value}) or price ({current_price}) for {symbol_base}. Cannot size position.")
        return 0, 0

    stop_loss_distance = atr_value * get_config_value("STOP_LOSS_MULTIPLIER_ATR", 1.5)
    risk_amount_usd = available_capital_usd * (risk_per_trade_pct / 100.0)
    
    if stop_loss_distance == 0:
        logger.warning(f"Stop loss distance is zero for {symbol_base}. Cannot size position.")
        return 0,0

    # Quantity of the asset
    quantity = risk_amount_usd / stop_loss_distance
    
    # Adjust for leverage and contract size (minContractAmount, precision)
    # This part needs market info from CCXT
    try:
        market_info = await exchange.market(symbol_mkt_ccxt)
        min_qty = market_info.get("limits", {}).get("amount", {}).get("min")
        precision_amount = market_info.get("precision", {}).get("amount")

        if precision_amount is not None:
             quantity = exchange.amount_to_precision(symbol_mkt_ccxt, quantity)
        
        quantity = float(quantity) # Ensure it's float after precision adjustment

        if min_qty is not None and quantity < min_qty:
            logger.warning(f"Calculated quantity {quantity} for {symbol_base} is below min contract size {min_qty}. Adjusting or skipping.")
            # Depending on strategy, either skip or adjust to min_qty if capital allows
            # For now, let's say we would skip if it's below min_qty and not 0.
            if quantity > 1e-9: # if it was not essentially zero already
                return 0,0 # Skip if calc qty is positive but less than min
            # if quantity was already ~0, it remains 0

    except Exception as e:
        logger.error(f"Error fetching market info for {symbol_mkt_ccxt} during position sizing: {e}")
        return 0,0 # Cannot size without market info

    position_value_usd = quantity * current_price
    min_pos_size_usd = get_config_value("MIN_POSITION_SIZE_USD", 5.0)

    if position_value_usd < min_pos_size_usd and quantity > 1e-9:
        logger.warning(f"Calculated position value {position_value_usd:.2f} USD for {symbol_base} is below min size {min_pos_size_usd} USD. Skipping.")
        return 0,0
        
    return quantity, position_value_usd

async def execute_trade_v10(exchange, signal_data, portfolio_balance_usd):
    """Executes a trade based on the signal. (Placeholder - complex)"""
    pair_key = signal_data["pair_key"]
    s1_base = signal_data["symbol1_base"]
    s2_base = signal_data["symbol2_base"]
    s1_mkt = signal_data["symbol1_mkt_ccxt"]
    s2_mkt = signal_data["symbol2_mkt_ccxt"]
    action = signal_data["action"]
    hedge_ratio = signal_data["hedge_ratio"]
    s1_price_current = signal_data["price1_current"]
    s2_price_current = signal_data["price2_current"]
    s1_atr = signal_data.get("avg_atr") # This was avg_atr, need individual ATRs for sizing
                                      # Let's assume avg_atr is a proxy for now, or fetch individual ATRs
                                      # For proper sizing, individual ATRs are better.
                                      # For simplicity, we might use avg_atr for both legs or a fixed risk.

    logger.info(f"Attempting to execute trade for {pair_key}: {action}")

    # 0. Check if pair is already open
    open_pairs = get_open_pairs_v10()
    if any(p.get("pair_key") == pair_key for p in open_pairs):
        logger.info(f"Pair {pair_key} is already open. Skipping new trade execution.")
        return False

    # 1. Determine sides and symbols for legs
    # Example: "LONG BTC / SHORT ETH"
    parts = action.split(" / ")
    leg1_action_full, leg2_action_full = parts[0], parts[1]
    
    leg1_side, leg1_sym_base = leg1_action_full.split(" ")
    leg2_side, leg2_sym_base = leg2_action_full.split(" ")

    # Ensure correct mapping to s1/s2 from signal_data
    if leg1_sym_base == s1_base:
        leg1_mkt, leg1_price, leg1_atr_proxy = s1_mkt, s1_price_current, signal_data.get("avg_atr") # Simplified ATR
        leg2_mkt, leg2_price, leg2_atr_proxy = s2_mkt, s2_price_current, signal_data.get("avg_atr")
    else: # leg1_sym_base must be s2_base
        leg1_mkt, leg1_price, leg1_atr_proxy = s2_mkt, s2_price_current, signal_data.get("avg_atr")
        leg2_mkt, leg2_price, leg2_atr_proxy = s1_mkt, s1_price_current, signal_data.get("avg_atr")

    # 2. Calculate position sizes (this is a very simplified example)
    # Assume 50% of risk capital allocated to each leg, or size one leg and derive the other via hedge ratio.
    # For simplicity, let's try to size leg1 and then leg2 based on hedge_ratio value.
    # This needs careful thought on capital allocation per trade.
    capital_per_trade = portfolio_balance_usd * 0.02 # Example: Risk 2% of portfolio per trade
    
    # Size leg1
    qty1, val1_usd = await calculate_position_size(exchange, leg1_sym_base, leg1_mkt, capital_per_trade, 1, leg1_atr_proxy, leg1_price) # Risk 1% for this leg
    if qty1 == 0:
        logger.warning(f"Could not size leg 1 ({leg1_sym_base}) for {pair_key}. Aborting trade.")
        return False

    # Size leg2 based on leg1 value and hedge ratio (value-based hedge)
    # If S1 = H * S2 + C, then $Value(S1) approx H * $Value(S2) if prices are normalized or similar scale.
    # Or, qty2 = qty1 / hedge_ratio (if hedge_ratio is S1/S2 quantity ratio)
    # If hedge_ratio is from OLS(S1 ~ S2), it means 1 unit of S1 is hedged by H units of S2.
    # So, if we trade Q1 of S1, we trade Q1 * H of S2 (if H is S2_qty/S1_qty)
    # If H is from OLS(S1 on S2) (price_s1 = const + H * price_s2), then for Q1 of S1, we need Q2 of S2 such that Q1*P1 is offset by Q2*P2.
    # The hedge ratio from `model.params.iloc[1]` where model = sm.OLS(s1_windowed, sm.add_constant(s2_windowed)).fit()
    # implies P_s1 = c + H * P_s2.  So, d(P_s1) = H * d(P_s2).
    # To make the change in portfolio value zero for price changes: dV = Q1*dP1 + Q2*dP2 = 0
    # Q1*(H*dP2) + Q2*dP2 = 0  => (Q1*H + Q2)*dP2 = 0 => Q2 = -Q1*H (if H is price ratio based)
    # This means if you are long Q1 of S1, you should be short Q1*H of S2 (in terms of base units)
    
    qty2 = qty1 * abs(hedge_ratio) # Quantity of S2. abs() because side is separate.
    # We need to ensure qty2 is also valid (min size, precision)
    # For now, let's assume this qty2 is then passed to a similar validation as qty1
    # This part is tricky and critical for correct hedging.
    # Let's re-validate qty2 using calculate_position_size logic but with a target value or fixed qty.
    # For now, a simplified check:
    try:
        market_info_s2 = await exchange.market(leg2_mkt)
        min_qty_s2 = market_info_s2.get("limits", {}).get("amount", {}).get("min")
        if min_qty_s2 is not None and qty2 < min_qty_s2:
            logger.warning(f"Calculated qty2 {qty2} for {leg2_sym_base} is below min {min_qty_s2}. Aborting trade.")
            return False
        qty2 = float(exchange.amount_to_precision(leg2_mkt, qty2))
        if qty2 == 0:
            logger.warning(f"Qty2 for {leg2_sym_base} became zero after precision. Aborting trade.")
            return False
    except Exception as e:
        logger.error(f"Error validating qty2 for {leg2_sym_base}: {e}. Aborting trade.")
        return False

    val2_usd = qty2 * leg2_price
    logger.info(f"Trade {pair_key}: Leg 1 ({leg1_sym_base} {leg1_side}): Qty={qty1:.4f}, Val={val1_usd:.2f} USD")
    logger.info(f"Trade {pair_key}: Leg 2 ({leg2_sym_base} {leg2_side}): Qty={qty2:.4f}, Val={val2_usd:.2f} USD, HedgeRatio={hedge_ratio:.4f}")

    # 3. Execute orders (Market orders for simplicity, consider limit orders for better execution)
    # This is a STUB - actual order placement needs error handling, retries, confirmation.
    order1_id, order2_id = None, None
    entry_price1, entry_price2 = None, None
    try:
        logger.info(f"Placing {leg1_side} order for {qty1} {leg1_sym_base} ({leg1_mkt})")
        # order1 = await exchange.create_market_order(leg1_mkt, leg1_side.lower(), qty1)
        # order1_id = order1["id"]
        # entry_price1 = order1["average"] or order1["price"]
        # logger.info(f"Leg 1 order placed: {order1_id}, Entry Price: {entry_price1}")
        # await asyncio.sleep(0.5) # Small delay
        # logger.info(f"Placing {leg2_side} order for {qty2} {leg2_sym_base} ({leg2_mkt})")
        # order2 = await exchange.create_market_order(leg2_mkt, leg2_side.lower(), qty2)
        # order2_id = order2["id"]
        # entry_price2 = order2["average"] or order2["price"]
        # logger.info(f"Leg 2 order placed: {order2_id}, Entry Price: {entry_price2}")
        
        # --- STUBBED SUCCESS FOR TESTING --- 
        order1_id, entry_price1 = "stub_order1_" + str(int(time.time())), leg1_price
        order2_id, entry_price2 = "stub_order2_" + str(int(time.time())), leg2_price
        logger.warning("Using STUBBED order execution. No real trades placed.")
        # --- END STUB --- 

        position_details = {
            "leg1": {"symbol_base": leg1_sym_base, "market_ccxt": leg1_mkt, "side": leg1_side, "quantity": qty1, "entry_price": entry_price1, "order_id": order1_id, "value_usd": val1_usd},
            "leg2": {"symbol_base": leg2_sym_base, "market_ccxt": leg2_mkt, "side": leg2_side, "quantity": qty2, "entry_price": entry_price2, "order_id": order2_id, "value_usd": val2_usd},
        }
        await save_open_pair_v10(signal_data, position_details)
        return True

    except ccxt.InsufficientFunds as e:
        logger.error(f"Insufficient funds for trade {pair_key}: {e}")
        await send_telegram_message(f"❌ Insufficient Funds: {pair_key} - {e}")
        # Consider partial fill or reducing size if strategy allows
        return False
    except ccxt.NetworkError as e:
        logger.error(f"Network error during trade execution for {pair_key}: {e}. Orders might be partially filled or not placed.")
        # This requires robust order status checking and reconciliation logic
        await send_telegram_message(f"⚠️ Network Error during trade: {pair_key} - {e}. CHECK POSITIONS MANUALLY.")
        return False
    except ccxt.ExchangeError as e:
        logger.error(f"Exchange error during trade execution for {pair_key}: {e}")
        await send_telegram_message(f"❌ Exchange Error during trade: {pair_key} - {e}. CHECK POSITIONS MANUALLY.")
        return False
    except Exception as e:
        logger.error(f"Unexpected error during trade execution for {pair_key}: {e}", exc_info=True)
        await send_telegram_message(f"❌ Unexpected Error during trade: {pair_key} - {e}. CHECK POSITIONS MANUALLY.")
        return False

async def check_open_positions_v10(exchange, price_data_df):
    """Checks status of open positions, updates PnL, and decides on closing. (Placeholder)"""
    open_pairs = get_open_pairs_v10()
    if not open_pairs:
        logger.info("No open positions to check.")
        return

    logger.info(f"Checking {len(open_pairs)} open position(s)...")
    for position in open_pairs:
        pair_key = position.get("pair_key")
        if not pair_key:
            logger.warning(f"Skipping open position with no pair_key: {position}")
            continue
        
        logger.info(f"Checking position: {pair_key}")
        # 1. Get current prices for symbols in the pair
        s1_base = position["symbol1_base"]
        s2_base = position["symbol2_base"]
        
        if s1_base not in price_data_df.columns or s2_base not in price_data_df.columns:
            logger.warning(f"Price data missing for {pair_key} in current price_data_df. Cannot update PnL or check closure.")
            continue
            
        s1_current_price = price_data_df[s1_base].iloc[-1]
        s2_current_price = price_data_df[s2_base].iloc[-1]

        # 2. Recalculate spread and Z-score with current prices
        # This requires the original hedge ratio used for entry
        hedge_ratio_entry = position.get("hedge_ratio")
        if hedge_ratio_entry is None:
            logger.warning(f"Hedge ratio at entry not found for {pair_key}. Cannot reliably check Z-score for closure.")
            continue

        current_spread_val = s1_current_price - hedge_ratio_entry * s2_current_price
        # To calculate current Z-score, we need the historical spread series used at entry, or re-fetch/recalc mean/std
        # For simplicity, let's assume the original z_score_series is stored or we re-evaluate based on a rolling window of the *current* spread series
        # This is a simplification. A robust system would store the entry spread characteristics or re-calculate carefully.
        # Let's use the latest spread series from the position data if available, append current, and recalc Z
        historical_spread_list = position.get("spread_series", [])
        if not historical_spread_list:
            logger.warning(f"Historical spread series not found for {pair_key}. Cannot reliably calculate current Z-score for closure.")
            continue
        
        # Create a series from historical, append current, calculate Z
        temp_spread_series = pd.Series(historical_spread_list + [current_spread_val])
        current_zscore_for_closure = calculate_zscore(temp_spread_series, window=CORRELATION_WINDOW).iloc[-1]

        logger.info(f"Position {pair_key}: Current Spread={current_spread_val:.4f}, Current Z-score (for closure)={current_zscore_for_closure:.4f}")

        # 3. PnL Calculation (Simplified - ignores fees, slippage for this stub)
        pos_details = position.get("position_details", {})
        leg1 = pos_details.get("leg1", {})
        leg2 = pos_details.get("leg2", {})

        pnl1 = (s1_current_price - leg1.get("entry_price", s1_current_price)) * leg1.get("quantity", 0) * (1 if leg1.get("side") == "LONG" else -1)
        pnl2 = (s2_current_price - leg2.get("entry_price", s2_current_price)) * leg2.get("quantity", 0) * (1 if leg2.get("side") == "LONG" else -1)
        total_pnl = pnl1 + pnl2
        position["current_pnl"] = total_pnl
        # Update max_drawdown / max_profit for this session
        # ... (implementation for drawdown/profit tracking) ...

        logger.info(f"Position {pair_key}: Est. PnL = {total_pnl:.2f} USDT (Leg1: {pnl1:.2f}, Leg2: {pnl2:.2f})")

        # 4. Closure Conditions
        close_reason = None
        # a. Z-score mean reversion (primary profit take)
        entry_z = position.get("current_zscore") # Z-score at time of entry
        if entry_z is not None:
            if entry_z < 0 and current_zscore_for_closure >= -ZSCORE_CLOSE_THRESHOLD: # Was short spread, now reverted up
                close_reason = f"Z-score reverted to {current_zscore_for_closure:.2f} (target >= {-ZSCORE_CLOSE_THRESHOLD:.2f})"
            elif entry_z > 0 and current_zscore_for_closure <= ZSCORE_CLOSE_THRESHOLD: # Was long spread, now reverted down
                close_reason = f"Z-score reverted to {current_zscore_for_closure:.2f} (target <= {ZSCORE_CLOSE_THRESHOLD:.2f})"
        
        # b. Stop Loss (e.g., if Z-score moves further against by X amount, or ATR based)
        # Example: if Z-score moved X points further away from mean than entry Z
        stop_loss_z_extension = 1.5 # Example: if Z-score moves 1.5 points further from mean
        if entry_z is not None and close_reason is None:
            if entry_z < -ZSCORE_THRESHOLD and current_zscore_for_closure < (entry_z - stop_loss_z_extension):
                close_reason = f"Stop Loss: Z-score {current_zscore_for_closure:.2f} moved further against entry {entry_z:.2f}"
            elif entry_z > ZSCORE_THRESHOLD and current_zscore_for_closure > (entry_z + stop_loss_z_extension):
                close_reason = f"Stop Loss: Z-score {current_zscore_for_closure:.2f} moved further against entry {entry_z:.2f}"

        # c. Time Limit
        open_time_str = position.get("open_timestamp")
        if open_time_str and close_reason is None:
            open_time = datetime.fromisoformat(open_time_str)
            if (datetime.now(timezone.utc) - open_time).total_seconds() / 3600 > get_config_value("POSITION_TIME_LIMIT_HOURS", 24):
                close_reason = f"Time limit ({get_config_value("POSITION_TIME_LIMIT_HOURS", 24)}h) exceeded."

        if close_reason:
            logger.info(f"Closing position {pair_key} due to: {close_reason}. PnL: {total_pnl:.2f} USDT")
            await send_telegram_message(f"🔴 Closing {pair_key}: {close_reason}. Est. PnL: {total_pnl:.2f} USDT")
            # --- STUBBED CLOSE --- 
            # actual_close_success = await close_actual_position_on_exchange(exchange, position)
            actual_close_success = True # Assume success for stub
            logger.warning(f"Using STUBBED position closure for {pair_key}.")
            # --- END STUB --- 
            if actual_close_success:
                remove_closed_pair_v10(pair_key)
                # Log trade to a trade history file
                # log_trade_history(position, close_reason, total_pnl)
            else:
                logger.error(f"Failed to close position {pair_key} on exchange. Requires manual intervention!")
                await send_telegram_message(f"CRITICAL ⚠️ Failed to close {pair_key} on exchange. MANUAL CHECK REQUIRED.")
        else:
            # Update the open_pairs.json with current PnL if not closing
            # This requires re-saving the entire file, which can be inefficient for many open pairs.
            # Consider a more robust state management if many pairs are open concurrently.
            pass # For now, don't re-save just for PnL update to avoid frequent writes.

    # Re-save the open_pairs file if any changes were made (e.g. PnL updates, though currently skipped)
    # save_all_open_pairs(open_pairs) # If PnL was updated in the list of dicts
    logger.info("Finished checking open positions.")

# --- Main Loop and Orchestration --- #
async def main_trading_loop(exchange, portfolio_balance_usd):
    """The main continuous loop for fetching data, analyzing, and trading."""
    logger.info("Entering main trading loop...")
    while True:
        try:
            logger.info("Starting new trading cycle...")
            await send_telegram_message("🔄 Starting new trading analysis cycle...")

            min_data_points_for_analysis = max(get_config_value("MIN_DATA_POINTS_GENERAL", 8), CORRELATION_WINDOW)
            
            tradable_symbols_data = await get_tradable_symbols(exchange)
            if not tradable_symbols_data or len(tradable_symbols_data) < 2:
                logger.error("Not enough tradable symbols found (<2). Waiting before retry.")
                await send_telegram_message("⚠️ Not enough tradable symbols (<2). Cycle paused.")
                await asyncio.sleep(3600) # Wait an hour before retrying symbol fetch
                continue

            price_data_df = await fetch_all_historical_data_improved(
                exchange, 
                tradable_symbols_data, 
                days=get_config_value("BACKTEST_DAYS", 100), 
                timeframe=get_config_value("TIMEFRAME", "1d"),
                min_data_points_pair_analysis=min_data_points_for_analysis
            )

            if price_data_df.empty or len(price_data_df.columns) < 2:
                logger.error("Failed to fetch/process historical price data for at least 2 symbols. Waiting before retry.")
                await send_telegram_message("⚠️ Failed to get sufficient price data. Cycle paused.")
                await asyncio.sleep(1800) # Wait 30 mins before retrying data fetch
                continue
            
            logger.info(f"Price data for {len(price_data_df.columns)} symbols ready. Shape: {price_data_df.shape}")

            available_symbols_for_pairing = [s_info for s_info in tradable_symbols_data if s_info["symbol"] in price_data_df.columns]
            if len(available_symbols_for_pairing) < 2:
                logger.error("Not enough symbols with data for pairing (<2). Waiting.")
                await asyncio.sleep(1800)
                continue

            logger.info(f"Generating pairs from {len(available_symbols_for_pairing)} symbols with data.")
            potential_pairs = list(combinations(available_symbols_for_pairing, 2))
            logger.info(f"Generated {len(potential_pairs)} potential pairs.")

            trading_signals = []
            for pair_symbols_data in tqdm(potential_pairs, desc="Analyzing Pairs"):
                s1_data, s2_data = pair_symbols_data
                try:
                    analysis_result = await analyze_pair_v10(
                        exchange,
                        price_data_df,
                        s1_data["symbol"],
                        s2_data["symbol"],
                        s1_data["market_symbol_ccxt"],
                        s2_data["market_symbol_ccxt"]
                    )
                    if analysis_result and analysis_result.get("action") != "NONE":
                        trading_signals.append(analysis_result)
                except Exception as e:
                    logger.error(f"Error analyzing pair {s1_data['symbol']}-{s2_data['symbol']}: {e}", exc_info=True)
                await asyncio.sleep(0.05) 

            if trading_signals:
                logger.info(f"Found {len(trading_signals)} trading signals:")
                for signal in trading_signals:
                    logger.info(f"  - {signal['pair_key']}: {signal['action']}, Z-Score: {signal['current_zscore']:.2f}")
                    # Attempt to execute trade for each signal
                    # Portfolio balance needs to be managed if multiple trades are opened
                    await execute_trade_v10(exchange, signal, portfolio_balance_usd) # Pass current balance
            else:
                logger.info("No new trading signals found in this analysis cycle.")
                await send_telegram_message("ℹ️ No new trading signals found in this analysis cycle.")

            # Check and manage open positions
            await check_open_positions_v10(exchange, price_data_df)
            
            logger.info("Trading cycle finished. Waiting for next cycle...")
            await send_telegram_message(" ciclo de análisis comercial completado. Esperando el próximo ciclo.") # Spanish for "trading analysis cycle completed. Waiting for next cycle."
            await asyncio.sleep(get_config_value("TRADING_CYCLE_INTERVAL_SECONDS", 3600)) # e.g., run every hour

        except tenacity.RetryError as e:
            logger.critical(f"A critical operation failed after multiple retries: {e}. Bot might need to pause or restart.")
            await send_telegram_message(f"CRITICAL ⚠️ A core operation failed after retries: {e}. Cycle paused.")
            await asyncio.sleep(3600) # Wait longer if a core part is failing retries
        except Exception as e:
            logger.critical(f"Unhandled exception in main trading loop: {e}", exc_info=True)
            await send_telegram_message(f"CRITICAL ❌ Unhandled exception in trading loop: {e}. Cycle paused.")
            await asyncio.sleep(1800) # Wait before restarting loop on generic critical error

async def main():
    logger.info("Starting V10 Improved Pairs Trading Bot")
    # Initial Telegram message should be sent after basic config is known to be okay
    # await send_telegram_message("🚀 V10 Pairs Trading Bot Initializing...") 
    
    try:
        api_key, api_secret = read_api_keys()
        # Now that keys are read (or attempted), send startup message
        await send_telegram_message(f"🚀 V10 Bot Started (Profile: {cfg.ACTIVE_PROFILE_NAME})")
    except Exception as e:
        logger.critical(f"Failed to initialize API keys: {e}. Bot cannot continue.")
        # Try to send message even if token might be an issue, it might be a chat_id issue etc.
        await send_telegram_message(f"CRITICAL: Bot failed to start. API key issue: {e}")
        return

    exchange = None
    try:
        exchange = await get_futures_exchange(api_key, api_secret)
        # Test connection / authentication by fetching balance (optional)
        # balance = await exchange.fetch_balance()
        # logger.info(f"Exchange connection successful. USDT Balance: {balance.get('USDT', {}).get('free', 'N/A')}")
    except tenacity.RetryError as e: # Catch if get_futures_exchange fails all retries
        logger.critical(f"Failed to initialize CCXT exchange after multiple retries: {e}. Bot cannot continue.")
        await send_telegram_message(f"CRITICAL: Bot failed to connect to exchange after retries: {e}. Startup aborted.")
        return
    except Exception as e:
        logger.critical(f"Failed to initialize CCXT exchange: {e}. Bot cannot continue.")
        await send_telegram_message(f"CRITICAL: Bot failed to start. Exchange connection issue: {e}. Startup aborted.")
        return

    # Placeholder for portfolio balance - in a real scenario, fetch this
    # This should be fetched from the exchange and updated periodically
    current_portfolio_balance_usd = 1000.0 # Example starting balance
    logger.info(f"Initial portfolio balance (example): {current_portfolio_balance_usd} USD")
    await send_telegram_message(f"💰 Initial Portfolio (Example): {current_portfolio_balance_usd} USD")

    # Start the main trading loop
    await main_trading_loop(exchange, current_portfolio_balance_usd)
    
    logger.info("V10 Improved Pairs Trading Bot has finished its main execution sequence (e.g. loop exited).")
    await send_telegram_message("🏁 V10 Pairs Trading Bot main sequence ended.")

# Add TRADING_CYCLE_INTERVAL_SECONDS to config_v10.py, e.g., 3600 for 1 hour

