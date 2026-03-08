import configparser
import logging
import asyncio
import telegram
import aiohttp
import hmac
import hashlib
import time

# Logging yapılandırması
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def read_config():
    """config.ini dosyasını okur ve ayarları döndürür."""
    config = configparser.ConfigParser()
    config.read('config.ini')
    return config

def read_api_keys():
    """api_keys.txt dosyasından API anahtarlarını okur."""
    try:
        with open('api_keys.txt', 'r') as f:
            lines = f.readlines()
            api_key = None
            api_secret = None
            for line in lines:
                line = line.strip()
                if line.startswith('API_KEY='):
                    api_key = line.split('=', 1)[1]
                elif line.startswith('API_SECRET='):
                    api_secret = line.split('=', 1)[1]
            
            if api_key and api_secret:
                logging.info("API anahtarları başarıyla okundu.")
                return api_key, api_secret
            else:
                logging.error("API anahtarları bulunamadı.")
                return None, None
    except FileNotFoundError:
        logging.error("api_keys.txt dosyası bulunamadı.")
        return None, None
    except Exception as e:
        logging.error(f"API anahtarları okunurken hata: {e}")
        return None, None

async def get_margin_interest_rate(api_key, api_secret, asset):
    """Binance API'sinden belirtilen varlık için en güncel marjin faiz oranını çeker."""
    try:
        # Binance authenticated API endpoint'i
        # Kullanılan endpoint: interestRateHistory (en son tarihsel kayıt - anlık orana çok yakın)
        url = "https://api.binance.com/sapi/v1/margin/interestRateHistory"
        
        # Timestamp ve parametreler
        timestamp = int(time.time() * 1000)
        params = {
            'asset': asset,
            'size': 1,  # Sadece en son kaydı al
            'timestamp': timestamp
        }
        
        # HMAC imzası oluştur
        query_string = '&'.join([f"{key}={value}" for key, value in params.items()])
        signature = hmac.new(
            api_secret.encode('utf-8'),
            query_string.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        
        params['signature'] = signature
        
        # Header'lar
        headers = {
            'X-MBX-APIKEY': api_key
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params, headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    # Debug: API'den gelen tüm veriyi logla
                    logging.debug(f"{asset} API yanıtı: {data}")
                    
                    # interestRate endpoint'i liste döndürür
                    if data and isinstance(data, list) and len(data) > 0:
                        latest_rate_info = data[0]
                    elif data and isinstance(data, dict):
                        # Tek obje dönerse
                        latest_rate_info = data
                    else:
                        logging.warning(f"{asset} için faiz oranı bilgisi bulunamadı.")
                        return None
                    
                    # Yıllık faiz oranını kullan (günlük yerine)
                    # dailyInterestRate'i yıllık orana çevir: günlük * 365
                    daily_rate = float(latest_rate_info['dailyInterestRate'])
                    annual_interest_rate = daily_rate * 365 * 100  # Yıllık yüzde oranı
                    
                    logging.info(f"{asset} için güncel yıllık faiz oranı: {annual_interest_rate:.2f}%")
                    return annual_interest_rate
                else:
                    error_text = await response.text()
                    logging.error(f"Binance API hatası (Status {response.status}): {error_text}")
                    return None
    except Exception as e:
        logging.error(f"Binance'ten faiz oranı alınırken bir hata oluştu: {e}")
        return None

async def send_telegram_message(bot_token, chat_id, message):
    """Telegram'a bildirim gönderir."""
    try:
        bot = telegram.Bot(token=bot_token)
        await bot.send_message(
            chat_id=chat_id,
            text=message,
            parse_mode=telegram.constants.ParseMode.MARKDOWN
        )
        logging.info("Telegram bildirimi başarıyla gönderildi.")
    except telegram.error.TelegramError as e:
        logging.error(f"Telegram API hatası: {e} - Bildirim gönderilemedi.")
    except Exception as e:
        logging.error(f"Telegram bildirimi gönderilirken bir hata oluştu: {e}")

async def main():
    """Ana döngüyü çalıştırır."""
    # Telegram bilgileri
    bot_token = "7714520726:AAGGGyZmHQw1rEyss5Lw2hfzD7ILga1Sza0"
    chat_id = "1647470077"
    
    # API anahtarlarını oku
    api_key, api_secret = read_api_keys()
    if not api_key or not api_secret:
        logging.error("API anahtarları yüklenemedi. Program sonlandırılıyor.")
        return
    
    # Takip edilecek varlıklar
    assets = ['USDC', 'USDT', 'USDE', 'BTC', 'PAXG']
    
    # Ayarlar (config.ini'den okumayı dene, yoksa varsayılanları kullan)
    try:
        config = read_config()
        check_interval_hours = config.getint('settings', 'check_interval_hours', fallback=1)
    except:
        check_interval_hours = 1
        logging.info("config.ini dosyası bulunamadı, varsayılan ayarlar kullanılıyor.")

    logging.info(f"Bot başlatıldı. Takip edilen varlıklar: {', '.join(assets)}")
    logging.info(f"Kontrol aralığı: {check_interval_hours} saat.")

    while True:
        # Her varlık için faiz oranlarını topla
        rate_list = []
        
        for asset in assets:
            rate = await get_margin_interest_rate(api_key, api_secret, asset)
            
            if rate is not None:
                rate_list.append(f"• **{asset}**: `{rate:.4f}%`")
                logging.info(f"{asset} faiz oranı: {rate:.4f}%")
            else:
                rate_list.append(f"• **{asset}**: Veri alınamadı ❌")
                logging.warning(f"{asset} için veri alınamadı")
        
        # Tüm faiz oranlarını Telegram'a gönder
        if rate_list:
            message = (
                f"📊 *Binance Marjin Faiz Oranları* 📊\n\n"
                + "\n".join(rate_list) +
                f"\n\n📅 {time.strftime('%Y-%m-%d %H:%M:%S')}"
            )
            await send_telegram_message(bot_token, chat_id, message)
        
        sleep_duration = check_interval_hours * 60 * 60
        logging.info(f"{check_interval_hours} saat bekleniyor...")
        await asyncio.sleep(sleep_duration)

if __name__ == "__main__":
    asyncio.run(main())
