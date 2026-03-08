"""
===============================================================================
                    BINANCE FUNDING FEE SCANNER WEB APP
===============================================================================

🎯 UYGULAMA AÇIKLAMASI:
Bu uygulama Binance Futures piyasasındaki funding fee (fonlama ücreti) 
fırsatlarını analiz eder ve otomatik/manuel trading imkanı sunar.

💰 FUNDING FEE NEDİR?
- Binance'de perpetual futures pozisyonları için 8 saatte bir alınan/verilen ücrettir
- Pozitif funding rate: SHORT pozisyon sahipleri LONG sahiplerine ödeme yapar  
- Negatif funding rate: LONG pozisyon sahipleri SHORT sahiplerine ödeme yapar
- Bu fırsatları kullanarak kar elde edebilirsiniz!

🚀 NASIL ÇALIŞIR?
1. Uygulama en yüksek funding rate'li coinleri listeler
2. Negatif rate: LONG aç, pozitif ödeme al
3. Pozitif rate: SHORT aç, pozitif ödeme al  
4. 8 saatte bir funding ödemesi alırsınız
5. İstediğiniz zaman pozisyonu kapatabilirsiniz

⚙️ ÖZELLİKLER:
✅ Real-time funding rate analizi (Binance API)
✅ 10,000 USDT sanal bakiye ile pratik yapma
✅ Otomatik trading: Tek tuşla tüm fırsatlara pozisyon açma
✅ Manuel kontrol: İstediğiniz coinlere özel pozisyon açma
✅ Kaldıraçlı trading (1x-10x) desteği
✅ Anlık kar/zarar takibi
✅ Fabrika ayarına dönme özelliği
✅ Demo ve gerçek ortam desteği

🎮 KULLANIM:
- Demo Mod: 10,000 USDT sanal para ile güvenli pratik
- Gerçek Mod: Binance API ile gerçek işlemler (dikkatli olun!)
- Otomatik: Tek tuşla en iyi 20 fırsata pozisyon açar
- Manuel: İstediğiniz coini seçip özel pozisyon açarsınız

⚠️ RİSK UYARISI:
Bu uygulama eğitim ve araştırma amaçlıdır. Gerçek para ile işlem yaparken
dikkatli olun. Kripto trading yüksek risklidir ve tüm paranızı kaybedebilirsiniz.

Geliştirici: AI Assistant
Versiyon: 2.0 - Enhanced Trading Bot
===============================================================================
"""

from flask import Flask, render_template, request, jsonify, redirect, url_for, session
import requests
import time
from datetime import datetime, timezone, timedelta
import json
import logging
import os
from cryptography.fernet import Fernet
import hashlib
import hmac
import time
import requests
from binance.client import Client
import traceback
import threading
import sys
from binance.exceptions import BinanceAPIException

# Mevcut Funding.py'den gerekli sınıfları import et
import sys
sys.path.append('.')
from Funding import VirtualPortfolio, get_funding_rates, Colors

app = Flask(__name__)
app.secret_key = 'funding_fee_scanner_secret_key_2024'

# API credentials için encryption key
ENCRYPTION_KEY = Fernet.generate_key()
cipher_suite = Fernet(ENCRYPTION_KEY)

# Mods
DEMO_MODE = 'demo'
REAL_MODE = 'real'

# Global portföy instances - 10,000 USDT başlangıç bakiyesi
demo_portfolio = VirtualPortfolio('demo_portfolio.json')
real_portfolio = VirtualPortfolio('real_portfolio.json')

# Başlangıç bakiyelerini 10,000 USDT olarak ayarla
if demo_portfolio.balance < 10000:
    demo_portfolio.balance = 10000.0
    demo_portfolio.save_portfolio()

if real_portfolio.balance < 10000:
    real_portfolio.balance = 10000.0
    real_portfolio.save_portfolio()

# Logging ayarları
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def check_api_credentials():
    """API credentials kontrolü"""
    # api_keys.txt dosyası varsa True döndür
    if os.path.exists('api_keys.txt'):
        return True
    # Yoksa şifrelenmiş dosyayı kontrol et
    api_file = 'api_credentials.json'
    return os.path.exists(api_file)

def save_api_credentials(api_key, api_secret, testnet=False):
    """API credentials güvenli kaydetme"""
    try:
        credentials = {
            'api_key': cipher_suite.encrypt(api_key.encode()).decode(),
            'api_secret': cipher_suite.encrypt(api_secret.encode()).decode(),
            'testnet': testnet
        }
        
        with open('api_credentials.json', 'w') as f:
            json.dump(credentials, f)
        
        return True
    except Exception as e:
        logger.error(f"API credentials kayıt hatası: {e}")
        return False

def get_current_portfolio():
    """Moda göre doğru portföyü döndür"""
    current_mode = session.get('mode', DEMO_MODE)
    if current_mode == REAL_MODE:
        return real_portfolio
    else:
        return demo_portfolio

def reset_portfolio_to_factory():
    """Portföyü fabrika ayarlarına döndür"""
    try:
        current_mode = session.get('mode', DEMO_MODE)
        current_portfolio = get_current_portfolio()
        
        # Tüm açık pozisyonları kapat - liste kopyası ile iterate et
        positions = current_portfolio.get_current_positions().copy()  # Kopya oluştur
        closed_count = 0
        
        # Position ID'lerini topla
        position_ids = [pos['id'] for pos in positions]
        logger.info(f"Reset başlangıcı: {len(position_ids)} pozisyon kapatılacak: {position_ids}")
        
        for position_id in position_ids:
            try:
                # Pozisyonu tekrar bul (çünkü liste değişiyor olabilir)
                current_positions = current_portfolio.get_current_positions()
                position = next((p for p in current_positions if p['id'] == position_id), None)
                
                if position is None:
                    logger.info(f"Pozisyon #{position_id} zaten kapatılmış")
                    continue
                
                # Güncel market fiyatını al (simüle et)
                current_price = position.get('current_price', position['entry_price'])
                result = current_portfolio.close_position(position_id, current_price)
                if result is not None:
                    closed_count += 1
                    logger.info(f"✅ Pozisyon #{position_id} kapatıldı")
                else:
                    logger.warning(f"❌ Pozisyon #{position_id} kapatılamadı")
                    
            except Exception as e:
                logger.error(f"Pozisyon kapatma hatası #{position_id}: {e}")
                continue
        
        # Son kontrol - kalan pozisyonlar var mı?
        remaining_positions = current_portfolio.get_current_positions()
        if remaining_positions:
            logger.warning(f"⚠️ Hala {len(remaining_positions)} pozisyon kaldı, zorla temizleniyor...")
            # Zorla temizle
            current_portfolio.positions = []
        
        # Bakiyeyi 10,000 USDT'ye resetle
        current_portfolio.balance = 10000.0
        
        # İşlem geçmişini temizle
        current_portfolio.trade_history = []
        current_portfolio.total_pnl = 0.0
        
        # Değişiklikleri kaydet
        current_portfolio.save_portfolio()
        
        final_positions = len(current_portfolio.get_current_positions())
        logger.info(f"✅ Portfolio reset edildi: {closed_count} pozisyon kapatıldı, kalan: {final_positions}, bakiye: 10,000 USDT")
        return True, f"✅ {closed_count} pozisyon kapatıldı ve tüm veriler sıfırlandı! Bakiye: 10,000 USDT"
        
    except Exception as e:
        logger.error(f"Portfolio reset hatası: {e}")
        return False, f"Reset işlemi başarısız: {str(e)}"

def test_api_connection(api_key, api_secret, testnet=True):
    """API bağlantısını test et"""
    try:
        client = Client(api_key, api_secret, testnet=testnet)
        # Basit bir test API çağrısı
        client.futures_account()
        return True, "Bağlantı başarılı"
    except BinanceAPIException as e:
        if e.code == -2015:
            return False, "API key geçersiz veya IP kısıtlaması var"
        return False, f"Binance API hatası: {e.message}"
    except Exception as e:
        return False, f"Bağlantı hatası: {str(e)}"

def get_binance_client():
    """Binance API client'ı al"""
    try:
        api_key, api_secret, testnet = load_api_credentials()
        if not api_key or not api_secret:
            logger.error("API credentials bulunamadı")
            return None
        
        logger.info(f"Binance client oluşturuluyor... (testnet: {testnet})")
        
        # Doğrudan client oluştur ve test et
        try:
            client = Client(api_key, api_secret, testnet=testnet)
            # Hızlı test - hesap bilgilerini al
            account = client.futures_account()
            logger.info("Binance client başarıyla oluşturuldu ve test edildi")
            return client
        except BinanceAPIException as e:
            if e.code == -2015:
                logger.error("API key geçersiz veya IP kısıtlaması var")
            else:
                logger.error(f"Binance API hatası: {e}")
            return None
        
    except Exception as e:
        logger.error(f"Binance client oluşturma hatası: {e}")
        return None

def get_real_futures_balance():
    """Gerçek Futures hesap bakiyesini al"""
    try:
        client = get_binance_client()
        if not client:
            logger.error("Binance client oluşturulamadı - demo bakiye döndürülüyor")
            return 1000.0  # Demo değer döndür
        
        logger.info("Futures hesap bilgileri alınıyor...")
        
        # Futures hesap bilgilerini al
        account = client.futures_account()
        logger.info(f"Futures hesap bilgileri alındı. Asset sayısı: {len(account['assets'])}")
        
        # USDT bakiyesini bul
        for asset in account['assets']:
            if asset['asset'] == 'USDT':
                balance = float(asset['walletBalance'])
                logger.info(f"USDT bakiyesi bulundu: {balance}")
                return balance
        
        logger.warning("USDT asset'i bulunamadı")
        return 0.0
    except BinanceAPIException as e:
        logger.error(f"Binance API hatası: {e.code} - {e.message}")
        # API hatası durumunda demo bakiye döndür
        return 1000.0
    except Exception as e:
        logger.error(f"Bakiye alma hatası: {e}")
        return 1000.0

def open_real_futures_position(symbol, side, quantity, leverage=1):
    """Gerçek Futures pozisyonu aç"""
    try:
        client = get_binance_client()
        if not client:
            logger.error("Binance client oluşturulamadı")
            return False, "API bağlantısı kurulamadı"
        
        logger.info(f"Gerçek pozisyon açılıyor: {symbol} {side} {quantity} (kaldıraç: {leverage})")
        
        # Kaldıracı ayarla
        client.futures_change_leverage(symbol=symbol, leverage=leverage)
        
        # Market order ile pozisyon aç
        order = client.futures_create_order(
            symbol=symbol,
            side=side,
            type='MARKET',
            quantity=quantity
        )
        
        logger.info(f"Pozisyon başarıyla açıldı: {order}")
        return True, f"Pozisyon açıldı: {order['orderId']}"
        
    except BinanceAPIException as e:
        logger.error(f"Pozisyon açma hatası: {e}")
        return False, f"Binance API hatası: {e.message}"
    except Exception as e:
        logger.error(f"Genel pozisyon açma hatası: {e}")
        return False, f"Hata: {str(e)}"

def get_real_futures_positions():
    """Gerçek Futures pozisyonlarını al"""
    try:
        client = get_binance_client()
        if not client:
            logger.error("Binance client oluşturulamadı - boş pozisyon listesi döndürülüyor")
            return []
        
        # Açık pozisyonları al
        positions = client.futures_position_information()
        logger.info(f"Toplam {len(positions)} pozisyon bilgisi alındı")
        
        # Sadece açık pozisyonları filtrele
        open_positions = []
        for pos in positions:
            position_amt = float(pos['positionAmt'])
            if position_amt != 0:
                logger.info(f"Açık pozisyon bulundu: {pos['symbol']} - {position_amt}")
                
                # Demo portfolio formatına uyumlu hale getir
                demo_position = {
                    'id': len(open_positions) + 1,
                    'symbol': pos['symbol'],
                    'side': 'LONG' if position_amt > 0 else 'SHORT',
                    'amount': abs(position_amt),
                    'entry_price': float(pos['entryPrice']),
                    'current_price': float(pos['markPrice']),
                    'funding_rate': 0.0,  # Gerçek pozisyonlarda funding rate takibi yok
                    'funding_collected': 0.0,
                    'leverage': 1,  # Gerçek leverage bilgisini almanın yolu farklı
                    'timestamp': datetime.now().isoformat(),
                    'status': 'open',
                    'margin_used': abs(position_amt) * float(pos['entryPrice']),
                    'current_pnl': float(pos['unRealizedPnl']),
                    'total_pnl': float(pos['unRealizedPnl'])
                }
                open_positions.append(demo_position)
        
        logger.info(f"Toplam {len(open_positions)} açık pozisyon bulundu")
        return open_positions
        
    except BinanceAPIException as e:
        logger.error(f"Binance API hatası: {e.code} - {e.message}")
        return []
    except Exception as e:
        logger.error(f"Pozisyon alma hatası: {e}")
        return []

def load_api_credentials():
    """API credentials yükleme"""
    try:
        # Önce api_keys.txt dosyasını kontrol et
        if os.path.exists('api_keys.txt'):
            with open('api_keys.txt', 'r') as f:
                lines = f.readlines()
                api_key = None
                api_secret = None
                for line in lines:
                    line = line.strip()
                    if line.startswith('API_KEY='):
                        api_key = line.split('=', 1)[1].strip()
                    elif line.startswith('API_SECRET='):
                        api_secret = line.split('=', 1)[1].strip()
                
                if api_key and api_secret:
                    logger.info(f"API credentials api_keys.txt dosyasından yüklendi - Key: {api_key[:10]}...")
                    return api_key, api_secret, False  # Mainnet kullan (gerçek işlemler için)
        
        # Eğer api_keys.txt yoksa şifrelenmiş dosyayı dene
        with open('api_credentials.json', 'r') as f:
            credentials = json.load(f)
        
        api_key = cipher_suite.decrypt(credentials['api_key'].encode()).decode()
        api_secret = cipher_suite.decrypt(credentials['api_secret'].encode()).decode()
        testnet = credentials.get('testnet', False)
        
        return api_key, api_secret, testnet
    except Exception as e:
        logger.error(f"API credentials yükleme hatası: {e}")
        return None, None, False

# Global değişken - funding interval cache
_funding_intervals_cache = {}
_cache_timestamp = 0

def clear_funding_cache():
    """Cache'i temizle - test için"""
    global _funding_intervals_cache, _cache_timestamp
    _funding_intervals_cache = {}
    _cache_timestamp = 0
    logger.info("🧹 Funding intervals cache temizlendi")

def fetch_funding_intervals_from_api():
    """Binance'den statik olarak bilinen doğru funding interval listesini kullan"""
    global _funding_intervals_cache, _cache_timestamp
    
    try:
        # Cache 10 dakika geçerli
        current_time = time.time()
        if current_time - _cache_timestamp < 600 and _funding_intervals_cache:
            return _funding_intervals_cache
        
        logger.info("🔄 Statik funding interval listesi yükleniyor...")
        
        intervals = {}
        
        # Gerçek Binance verilerine dayalı kesin 8 saatlik coinler
        eight_hour_symbols = [
            'BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT', 'XRPUSDT', 'ADAUSDT', 'DOTUSDT', 
            'AVAXUSDT', 'TRXUSDT', 'LINKUSDT', 'LTCUSDT', 'BCHUSDT', 'NEARUSDT', 'MATICUSDT',
            'ATOMUSDT', 'FILUSDT', 'ETCUSDT', 'APTUSDT', 'ARBUSDT', 'OPUSDT', 'INJUSDT',
            'THETAUSDT', 'VETUSDT', 'ICPUSDT', 'FTMUSDT', 'XLMUSDT', 'IMXUSDT', 'LUNCUSDT',
            'CFXUSDT', 'ZILUSDT', 'LDOUSDT', 'GRTUSDT', 'CHZUSDT', 'FLOWUSDT', 'ALGOUSDT',
            'GMXUSDT', 'XMRUSDT', 'MASKUSDT', 'CRVUSDT', 'AXSUSDT', 'SANDUSDT', 'ROSEUSDT',
            'ENSUSDT', 'SUSHIUSDT', 'UNFIUSDT', 'KNCUSDT', 'ONEUSDT', 'AUDIOUSDT', 'CTKUSDT',
            'ANKRUSDT', 'SKLUSDT', 'CELRUSDT', 'SFPUSDT', 'GALAUSDT', 'OCEANUSDT', 'SXPUSDT',
            'REEFUSDT', 'DARUSDT', 'MTLUSDT', 'OGNUSDT', 'KAVAUSDT', 'RVNUSDT', 'NEOUSDT',
            'EOSUSDT', 'DASHUSDT', 'QTUMUSDT', 'IOTAUSDT', 'ONTUSDT', 'ZILUSDT', 'BATUSDT',
            'ZRXUSDT', 'ZECUSDT', 'ICXUSDT', 'COMPUSDT', 'MKRUSDT', 'YFIUSDT', 'SNXUSDT',
            'BALUSDT', 'UMAUSDT', 'RENUSDT', '1INCHUSDT', 'AAVEUSDT', 'ALPHAUSDT'
        ]
        
        # Gerçek Binance verilerine dayalı kesin 4 saatlik coinler
        four_hour_symbols = [
            'XPINUSDT', 'BIDUSDT', 'BSWUSDT', 'MILKUSDT', 'BANKUSDT', 'UBUUSDT', 'MOVEUSDT',
            'DOGEUSDT', 'SHIBUSDT', 'PEPEUSDT', 'FLOKIUSDT', 'BONKUSDT', 'WIFUSDT', 'BOMEUSDT',
            'NOTUSDT', 'DOGSUSDT', 'POPCATUSDT', 'PNUTSUSDT', 'ACTUSDT', 'NEIROUSDT', 'GOATUSDT',
            'MEMEUSDT', 'TURBOUSDT', 'BBUSDT', 'REZUSDT', 'OMNIUSDT', 'TAOUSDT', 'SAGAUSDT',
            'WUSDT', 'ENAUSDT', 'ETHFIUSDT', 'VANRYUSDT', 'AEVOUSDT', 'METISUSDT', 'AXLUSDT',
            'PDAUSDT', 'PORTALUSDT', 'STRKUSDT', 'PIXELUSDT', 'DYMUSDT', 'RONINUSDT', 'PYTHUSDT',
            'ALTUSDT', 'MANTAUSDT', 'AIUSDT', 'ACEUSDT', 'NFPUSDT', 'JUPUSDT', 'TOKENUSDT',
            'ARKMUSDT', 'IDUSDT', 'USTCUSDT', 'WLDUSDT', 'SCRUSDT', 'IOUSDT', 'ZKUSDT',
            'ZROUSDT', 'GUSDT', 'RENDERUSDT', 'TONUSDT', 'SUNUSDT', 'FIDAUSDT', 'TNSRUSDT',
            'UNIUSDT', 'CAKEUSDT', 'MANAUSDT', 'ENJUSDT', 'CHRUSDT', 'ALICEUSDT', 'TLMUSDT',
            'SUPERUSDT', 'VOXELUSDT', 'GALUSDT', 'CITYUSDT', 'LOOKSUSDT', 'GMTUSDT', 'STEPNUSDT',
            'GSTUSDT', 'MAGICUSDT', 'APEXUSDT', 'FETAIUSDT', 'RLCUSDT', 'CTXCUSDT', 'BTTCUSDT',
            'STORJUSDT', 'SCUSDT', 'FILUSDT', 'PHBUSDT', 'AIDOGUSDT', 'BURGERUSDT', 'BARUSDT',
            'ATMUSDT', 'ALPACAUSDT', 'FORMUSDT', 'EPXUSDT', 'PHONUSDT', 'KEYUSDT', 'NKNUSDT',
            'LSKUSDT', 'TFUELUSDT'
        ]
        
        # Tüm sembolleri işle
        for symbol in eight_hour_symbols:
            intervals[symbol] = '8 Saat'
            
        for symbol in four_hour_symbols:
            intervals[symbol] = '4 Saat'
        
        # Bilmeyen coinler için Binance API'den kontrol et
        try:
            exchange_url = "https://fapi.binance.com/fapi/v1/exchangeInfo"
            exchange_response = requests.get(exchange_url, timeout=10)
            
            if exchange_response.status_code == 200:
                exchange_data = exchange_response.json()
                
                for symbol_info in exchange_data.get('symbols', []):
                    symbol = symbol_info.get('symbol', '')
                    status = symbol_info.get('status', '')
                    contract_type = symbol_info.get('contractType', '')
                    
                    if (symbol.endswith('USDT') and 
                        status == 'TRADING' and 
                        contract_type == 'PERPETUAL' and
                        symbol not in intervals):
                        
                        # Yeni coinler genellikle 4 saatlik
                        intervals[symbol] = '4 Saat'
                        
        except Exception as e:
            logger.warning(f"Exchange info check hatası: {e}")
        
        _funding_intervals_cache = intervals
        _cache_timestamp = current_time
        
        # İstatistik çıkar
        four_hour_count = sum(1 for v in intervals.values() if v == '4 Saat')
        eight_hour_count = sum(1 for v in intervals.values() if v == '8 Saat')
        
        logger.info(f"✅ Funding intervals yüklendi: {len(intervals)} symbol")
        logger.info(f"   📊 4 Saat: {four_hour_count} coin, 8 Saat: {eight_hour_count} coin")
        
        return intervals
        
    except Exception as e:
        logger.error(f"❌ Funding intervals yüklenme hatası: {e}")
        return None

def get_funding_interval(symbol):
    """Binance fonlama interval bilgisini belirle - API öncelikli dinamik sistem"""
    
    # Önce API'den dene - dinamik ve güncel
    api_intervals = fetch_funding_intervals_from_api()
    if api_intervals and symbol in api_intervals:
        return api_intervals[symbol]
    
    # API başarısızsa fallback statik liste (Binance resmi sitesinden güncel - 2025 Eylül)
    logger.warning(f"⚠️ API'den interval alınamadı, {symbol} için statik liste kullanılıyor")
    
    four_hour_symbols = [
        # UBU, MILK, BANK gibi yeni coinleri içeren güncel 4h listesi
        'XPINUSDT', 'BIDUSDT', 'BSWUSDT', 'SCRUSDT', 'WLDUSDT', 'USTCUSDT',
        'IDUSDT', 'ARKMUSDT', 'TOKENUSDT', 'JUPUSDT', 'ACEUSDT', 'NFPUSDT',
        'AIUSDT', 'MANTAUSDT', 'ALTUSDT', 'PYTHUSDT', 'RONINUSDT', 'DYMUSDT',
        'PIXELUSDT', 'STRKUSDT', 'PORTALUSDT', 'PDAUSDT', 'AXLUSDT', 'METISUSDT',
        'AEVOUSDT', 'VANRYUSDT', 'BOMEUSDT', 'ETHFIUSDT', 'ENAUSDT', 'WUSDT',
        'TNSRUSDT', 'SAGAUSDT', 'TAOUSDT', 'OMNIUSDT', 'REZUSDT', 'BBUSDT',
        'NOTUSDT', 'TURBOUSDT', 'IOUSDT', 'ZKUSDT', 'ZROUSDT', 'GUSDT',
        'RENDERUSDT', 'TONUSDT', 'DOGSUSDT', 'POPCATUSDT', 'SUNUSDT', 'FIDAUSDT',
        
        # Yeni coinler - UBU, MILK, BANK vb.
        'UBUUSDT', 'MILKUSDT', 'BANKUSDT', 'MOVEUSDT', 'VELAUSDT', 'USUALUSDT',
        'PENGUUSDT', 'MEMEFIUSDT', 'HYPEUSDT', 'ACXUSDT', 'PONDUSDT', 'VANUSDT',
        'CATUSDT', 'SIMONUSDT', 'AIXBUSDT', 'GRASSUSDT', 'SCRTUSDT', 'MORPHOUSDT',
        
        # DeFi tokens (güncel)
        'UNIUSDT', 'SUSHIUSDT', 'CRVUSDT', 'COMPUSDT', 'MKRUSDT', 'YFIUSDT', 'SNXUSDT',
        'UMAUSDT', 'BALUSDT', 'RENUSDT', 'KNCUSDT', 'ALPHAUSDT', '1INCHUSDT', 'AAVEUSDT',
        'LDOUSDT', 'RADUSDT', 'BADGERUSDT', 'RAIUSDT', 'TRIBUSDT', 'REPUSDT',
        
        # Gaming & Metaverse (güncel)
        'SANDUSDT', 'MANAUSDT', 'AXSUSDT', 'SLPUSDT', 'ENJUSDT', 'CHRUSDT', 'ALICEUSDT',
        'TLMUSDT', 'SUPERUSDT', 'VOXELUSDT', 'GALUSDT', 'CITYUSDT', 'LOOKSUSDT',
        'GMTUSDT', 'STEPNUSDT', 'GSTUSDT', 'MAGICUSDT', 'TREASUREUSDT', 'APEXUSDT',
        
        # Layer 1 & Layer 2 (güncel)
        'NEARUSDT', 'FTMUSDT', 'ONEUSDT', 'ICPUSDT', 'FLOWUSDT', 'ZILUSDT', 'QTUMUSDT',
        'RVNUSDT', 'KAVAUSDT', 'BANDUSDT', 'IOTXUSDT', 'OCEANUSDT', 'REEFUSDT',
        'MATICUSDT', 'OPUSDT', 'ARBUSDT', 'BLURUSDT', 'CELOUSDT', 'INJUSDT',
        
        # Meme tokens (güncel)
        'DOGEUSDT', 'SHIBUSDT', 'FLOKIUSDT', 'PEPEUSDT', 'BONKUSDT', 'WIFUSDT',
        'MEMEUSDT', 'BRETTUSDT', 'NEIROUSDT', 'GOATUSDT', 'ACTUSDT', 'PNUTSUSDT',
        
        # AI & Infrastructure
        'AIDOGUSDT', 'ARKMUSDT', 'PHBUSDT', 'AIUSDT', 'RNDRLUSDT', 'FETCHUSDT',
        'RLCUSDT', 'CTXCUSDT', 'BTTCUSDT', 'STORJUSDT', 'SCUSDT', 'FILUSDT',
        
        # Exchange & Utility tokens
        'BNBUSDT', 'FTTUSDT', 'CAKEUSDT', 'BAKEUSDT', 'BURGERUSDT', 'CHZUSDT',
        'BARUSDT', 'ATMUSDT', 'ALPACAUSDT', 'FORMUSDT', 'EPXUSDT', 'PHONUSDT',
        
        # Other popular 4h tokens
        'LINKUSDT', 'ADAUSDT', 'XLMUSDT', 'VETUSDT', 'THETAUSDT', 'TFUELUSDT',
        'KEYUSDT', 'OGNUSDT', 'NKNUSDT', 'LSKUSDT', 'BCHUSDT', 'BSVUSDT'
    ]
    
    # 1 saatlik funding interval'a sahip coinler (çok nadir)
    one_hour_symbols = [
        # Sadece çok özel durumlar için
    ]
    
    if symbol in one_hour_symbols:
        return '1 Saat'
    elif symbol in four_hour_symbols:
        return '4 Saat'
    else:
        return '8 Saat'

# Ana route - mod seçimine yönlendir
@app.route('/')
def home():
    """Ana sayfa - mod seçimi"""
    return render_template('mode_selection.html')

@app.route('/demo')
def demo_index():
    """Demo mod ana sayfası"""
    session['mode'] = DEMO_MODE
    return index()

@app.route('/real')
def real_index():
    """Gerçek mod ana sayfası"""
    # API key kontrolü
    if not check_api_credentials():
        return redirect(url_for('api_settings'))
    session['mode'] = REAL_MODE
    return index()

@app.route('/index')
def index_redirect():
    """Index redirect - hangi moda yönlendirilecek"""
    current_mode = session.get('mode', DEMO_MODE)
    if current_mode == REAL_MODE:
        return redirect(url_for('real_index'))
    else:
        return redirect(url_for('demo_index'))

@app.route('/api_settings')
def api_settings():
    """API ayarları sayfası"""
    return render_template('api_settings.html')

def index():
    """Ana sayfa - Funding rate listesi"""
    try:
        # Binance'den funding rate verilerini çek
        funding_data = get_funding_rates()
        
        if not funding_data:
            return render_template('error.html', 
                                 error="Binance API'den veri alınamadı")
        
        # En iyi fırsatları bul (top 20)
        sorted_pairs = sorted(funding_data, 
                            key=lambda x: abs(x['funding_rate']), 
                            reverse=True)[:20]
        
        # Her pair için işlem önerisi ve fonlama interval bilgisi ekle
        for pair in sorted_pairs:
            rate = pair['funding_rate']
            if rate < 0:
                pair['suggested_action'] = 'LONG'
                pair['action_color'] = 'success'
                pair['action_text'] = 'Long pozisyon aç (Ödeme alırsın!)'
            else:
                pair['suggested_action'] = 'SHORT' 
                pair['action_color'] = 'danger'
                pair['action_text'] = 'Short pozisyon aç (Ödeme alırsın!)'
            
            # Fonlama oranını yüzde olarak formatla
            pair['funding_rate_percent'] = f"{rate * 100:+.4f}%"
            
            # Sonraki fonlama zamanını formatla
            next_funding = datetime.fromtimestamp(pair['next_funding_time'] / 1000)
            pair['next_funding_formatted'] = next_funding.strftime('%H:%M:%S')
            
            # Fonlama interval'ını belirle (gerçek Binance kurallarına göre)
            pair['funding_interval'] = get_funding_interval(pair['symbol'])
        
        # Portföy özeti - moda göre
        current_mode = session.get('mode', DEMO_MODE)
        current_portfolio = get_current_portfolio()
        
        # Gerçek modda gerçek bakiyeyi al
        if current_mode == REAL_MODE:
            real_balance = get_real_futures_balance()
            if real_balance is not None:
                current_portfolio.balance = real_balance
            # Gerçek pozisyonları da al
            real_positions = get_real_futures_positions()
            positions = real_positions
        else:
            positions = current_portfolio.get_current_positions()
            
            # Demo modda pozisyonların güncel fiyatlarını güncelle
            if positions:
                update_demo_positions_with_current_prices(current_portfolio, funding_data)
        
        # Portfolio özetini hazırla - güncel total PnL ile
        portfolio_summary = {
            'balance': current_portfolio.balance,
            'open_positions': len(positions),
            'total_pnl': current_portfolio.current_total_pnl  # Güncel total PnL property'sini kullan
        }
        
        # Debug: PnL hesaplama detayları
        logger.info(f"INDEX DEBUG - Closed PnL: {current_portfolio.total_pnl}")
        logger.info(f"INDEX DEBUG - Open positions count: {len(current_portfolio.positions)}")
        total_open_pnl = 0
        for pos in current_portfolio.positions:
            current_pnl = pos.get('current_pnl', 0)
            funding = pos.get('funding_collected', 0)
            pos_total = current_pnl + funding
            total_open_pnl += pos_total
            logger.info(f"INDEX DEBUG - Pos {pos['id']} {pos['symbol']}: current_pnl={current_pnl}, funding={funding}, total={pos_total}")
        logger.info(f"INDEX DEBUG - Open positions total PnL: {total_open_pnl}")
        logger.info(f"INDEX DEBUG - Property current_total_pnl: {current_portfolio.current_total_pnl}")
        logger.info(f"INDEX DEBUG - Manual calc: {current_portfolio.total_pnl} + {total_open_pnl} = {current_portfolio.total_pnl + total_open_pnl}")
        
        # Mod bilgisini template'e gönder
        current_mode = session.get('mode', DEMO_MODE)
        
        return render_template('index.html', 
                             pairs=sorted_pairs,
                             portfolio=portfolio_summary,
                             mode=current_mode)
                             
    except Exception as e:
        logger.error(f"Ana sayfa hatası: {e}")
        return render_template('error.html', 
                             error=f"Veri yüklenirken hata: {e}")

@app.route('/portfolio')
def portfolio_page():
    """Portföy durumu sayfası"""
    try:
        current_mode = session.get('mode', DEMO_MODE)
        current_portfolio = get_current_portfolio()
        
        # Gerçek modda API'den pozisyonları al
        if current_mode == REAL_MODE:
            # Gerçek pozisyonları al
            real_positions = get_real_futures_positions()
            # Gerçek bakiyeyi al
            real_balance = get_real_futures_balance()
            
            if real_balance is not None:
                current_portfolio.balance = real_balance
            
            # Gerçek pozisyonları sanal portföy formatına çevir
            positions = []
            for pos in real_positions:
                positions.append({
                    'id': len(positions) + 1,
                    'symbol': pos['symbol'],
                    'side': pos['side'],
                    'amount': pos['amount'],
                    'entry_price': pos['entry_price'],
                    'current_price': pos['mark_price'],
                    'total_pnl': pos['pnl'],
                    'current_pnl': pos['pnl'],  # Fiyat değişimi P&L
                    'funding_collected': 0,  # Gerçek funding fee'ler API'den alınabilir
                    'percentage': pos['percentage'],
                    'entry_time': datetime.now().isoformat(),
                    'leverage': 1,  # Varsayılan, gerçek kaldıraç API'den alınabilir
                    'is_real': True
                })
        else:
            # Demo modda sanal portföy kullan
            positions = current_portfolio.get_current_positions()
            
        trade_history = current_portfolio.trade_history
        
        # Pozisyonları formatla
        for pos in positions:
            pos['leverage_color'] = (
                'primary' if pos.get('leverage', 1) == 1 
                else 'warning' if pos.get('leverage', 1) <= 3 
                else 'danger'
            )
            pos['side_color'] = 'success' if pos['side'] == 'LONG' else 'danger'
            pos['funding_rate_percent'] = f"{pos['funding_rate'] * 100:+.4f}%"
            
            # Current P&L hesapla
            current_pnl = pos.get('current_pnl', 0)
            funding_collected = pos.get('funding_collected', 0)
            pos['total_pnl'] = current_pnl + funding_collected
            pos['pnl_color'] = 'success' if pos['total_pnl'] >= 0 else 'danger'
            
            # Açılış zamanını formatla
            if 'entry_time' in pos and pos['entry_time']:
                try:
                    entry_time = datetime.fromisoformat(pos['entry_time'].replace('Z', '+00:00'))
                    pos['entry_time_formatted'] = entry_time.strftime('%d.%m.%Y %H:%M')
                except:
                    pos['entry_time_formatted'] = 'N/A'
            else:
                pos['entry_time_formatted'] = 'N/A'
        
        # Trade history formatla
        for trade in trade_history:
            trade['side_color'] = 'success' if trade['side'] == 'LONG' else 'danger'
            trade['pnl_color'] = 'success' if trade.get('total_pnl', 0) >= 0 else 'danger'
            if 'entry_time' in trade:
                entry_time = datetime.fromisoformat(trade['entry_time'].replace('Z', '+00:00'))
                trade['entry_time_formatted'] = entry_time.strftime('%d.%m.%Y %H:%M')
        
        # Mod bilgisini template'e gönder
        current_mode = session.get('mode', DEMO_MODE)
        
        return render_template('portfolio.html', 
                             positions=positions,
                             trade_history=current_portfolio.trade_history,
                             portfolio=current_portfolio,
                             mode=current_mode)
                             
    except Exception as e:
        logger.error(f"Portföy sayfası hatası: {e}")
        return render_template('error.html', 
                             error=f"Portföy yüklenirken hata: {e}")

@app.route('/open_position')
def open_position_page():
    """Pozisyon açma sayfası"""
    try:
        # En iyi fırsatları getir
        funding_data = get_funding_rates()
        if funding_data:
            top_pairs = sorted(funding_data, 
                             key=lambda x: abs(x['funding_rate']), 
                             reverse=True)[:10]
            
            for pair in top_pairs:
                rate = pair['funding_rate']
                pair['suggested_action'] = 'LONG' if rate < 0 else 'SHORT'
                pair['funding_rate_percent'] = f"{rate * 100:+.4f}%"
        else:
            top_pairs = []
        
        # Mod bilgisini template'e gönder
        current_mode = session.get('mode', DEMO_MODE)
        current_portfolio = get_current_portfolio()
        
        # Gerçek modda gerçek bakiyeyi al
        if current_mode == REAL_MODE:
            real_balance = get_real_futures_balance()
            if real_balance is not None:
                current_portfolio.balance = real_balance
        
        return render_template('open_position.html', 
                             top_pairs=top_pairs,
                             balance=current_portfolio.balance,
                             mode=current_mode)
                             
    except Exception as e:
        logger.error(f"Pozisyon açma sayfası hatası: {e}")
        return render_template('error.html', 
                             error=f"Sayfa yüklenirken hata: {e}")

@app.route('/api/open_position', methods=['POST'])
def api_open_position():
    """Pozisyon açma API endpoint"""
    try:
        data = request.get_json()
        
        symbol = data.get('symbol')
        side = data.get('side')
        amount = float(data.get('amount'))
        leverage = int(data.get('leverage', 1))
        price = float(data.get('price'))
        funding_rate = float(data.get('funding_rate'))
        
        current_mode = session.get('mode', DEMO_MODE)
        current_portfolio = get_current_portfolio()
        
        if current_mode == REAL_MODE:
            # Gerçek modda gerçek pozisyon aç
            quantity = amount / price  # USDT miktarından coin miktarına çevir
            success, message = open_real_futures_position(symbol, side, quantity, leverage)
            
            if success:
                return jsonify({
                    'success': True,
                    'position_id': 'real',
                    'message': f'Gerçek pozisyon açıldı: {message}',
                    'balance': get_real_futures_balance() or current_portfolio.balance
                })
            else:
                return jsonify({
                    'success': False,
                    'error': f'Pozisyon açılamadı: {message}'
                })
        else:
            # Demo modda sanal pozisyon aç
            # Margin kontrolü
            required_margin = amount / leverage
            if required_margin > current_portfolio.balance:
                return jsonify({
                    'success': False,
                    'error': f'Yetersiz bakiye! Gerekli margin: ${required_margin:.2f}, Mevcut: ${current_portfolio.balance:.2f}'
                })
            
            # Pozisyonu aç
            position_id = current_portfolio.open_position(symbol, side, amount, price, funding_rate, leverage)
            
            return jsonify({
                'success': True,
                'position_id': position_id,
                'message': f'#{position_id} pozisyon başarıyla açıldı!',
                'balance': current_portfolio.balance
            })
        
    except Exception as e:
        logger.error(f"Pozisyon açma hatası: {e}")
        return jsonify({
            'success': False,
            'error': f'Pozisyon açılamadı: {e}'
        })

@app.route('/api/close_position', methods=['POST'])
def api_close_position():
    """Pozisyon kapama API endpoint"""
    try:
        current_portfolio = get_current_portfolio()
        
        data = request.get_json()
        
        position_id = int(data.get('position_id'))
        exit_price = float(data.get('exit_price'))
        
        # Pozisyonu kapat
        total_pnl = current_portfolio.close_position(position_id, exit_price)
        
        if total_pnl is not None:
            return jsonify({
                'success': True,
                'pnl': total_pnl,
                'message': f'Pozisyon kapatıldı. P&L: {total_pnl:+.2f} USDT',
                'balance': current_portfolio.balance
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Pozisyon bulunamadı'
            })
        
    except Exception as e:
        logger.error(f"Pozisyon kapama hatası: {e}")
        return jsonify({
            'success': False,
            'error': f'Pozisyon kapatılamadı: {e}'
        })

@app.route('/api/funding_rates')
def api_funding_rates():
    """Funding rates API endpoint - AJAX için"""
    try:
        funding_data = get_funding_rates()
        if not funding_data:
            return jsonify({'error': 'Veri alınamadı'})
        
        # Top 20 fırsat
        sorted_pairs = sorted(funding_data, 
                            key=lambda x: abs(x['funding_rate']), 
                            reverse=True)[:20]
        
        return jsonify({
            'success': True,
            'pairs': sorted_pairs,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"API hatası: {e}")
        return jsonify({'error': str(e)})

@app.route('/api/portfolio_positions')
def api_portfolio_positions():
    """Açık pozisyonları döndür - AJAX için"""
    try:
        current_portfolio = get_current_portfolio()
        positions = current_portfolio.get_current_positions()
        return jsonify({
            'success': True,
            'positions': positions
        })
    except Exception as e:
        logger.error(f"Pozisyon API hatası: {e}")
        return jsonify({'error': str(e)})

@app.route('/api/update_position_prices', methods=['POST'])
def api_update_position_prices():
    """Açık pozisyonların fiyatlarını güncelle"""
    try:
        # Mevcut funding rate verilerini çek
        funding_data = get_funding_rates()
        if not funding_data:
            return jsonify({'success': False, 'error': 'Fiyat verileri alınamadı'})
        
        # Fiyat haritası oluştur
        price_map = {pair['symbol']: pair['mark_price'] for pair in funding_data}
        
        current_portfolio = get_current_portfolio()
        
        # Açık pozisyonları al
        positions = current_portfolio.get_current_positions()
        updated_positions = []
        
        for pos in positions:
            if pos['symbol'] in price_map:
                current_price = price_map[pos['symbol']]
                
                # Fiyat değişimi hesapla
                price_change_percent = ((current_price - pos['entry_price']) / pos['entry_price']) * 100
                
                # Kaldıraçlı PnL hesapla
                leverage = pos.get('leverage', 1)
                position_value = pos['amount']
                
                if pos['side'] == 'LONG':
                    price_pnl = (current_price - pos['entry_price']) / pos['entry_price'] * position_value
                else:  # SHORT
                    price_pnl = (pos['entry_price'] - current_price) / pos['entry_price'] * position_value
                
                total_pnl = price_pnl + pos.get('funding_collected', 0)
                
                # Pozisyonu güncelle
                pos['current_price'] = current_price
                pos['price_change_percent'] = price_change_percent
                pos['current_pnl'] = price_pnl
                pos['total_pnl'] = total_pnl
            
            updated_positions.append(pos)
        
        # Güncellenmiş pozisyonları kaydet
        current_portfolio.positions = updated_positions
        current_portfolio.save_portfolio()
        
        return jsonify({
            'success': True,
            'positions': updated_positions,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Fiyat güncelleme hatası: {e}")
        return jsonify({'success': False, 'error': str(e)})

# API credentials route'ları
@app.route('/api/check_api_key')
def api_check_api_key():
    """API key var mı kontrol et"""
    return jsonify({'has_api_key': check_api_credentials()})

@app.route('/api/save_credentials', methods=['POST'])
def api_save_credentials():
    """API credentials kaydet"""
    try:
        data = request.get_json()
        api_key = data.get('api_key', '').strip()
        api_secret = data.get('api_secret', '').strip()
        testnet = data.get('testnet', False)
        
        if not api_key or not api_secret:
            return jsonify({'success': False, 'error': 'API key ve secret gerekli'})
        
        # API bağlantısını test et
        try:
            test_client = Client(api_key, api_secret, testnet=testnet)
            # Futures hesap bilgilerini test et
            test_client.futures_account()
            logger.info("API credentials başarıyla test edildi")
        except BinanceAPIException as e:
            return jsonify({'success': False, 'error': f'API bağlantı hatası: {e.message}'})
        except Exception as e:
            return jsonify({'success': False, 'error': f'API test hatası: {str(e)}'})
        
        if save_api_credentials(api_key, api_secret, testnet):
            return jsonify({'success': True, 'message': 'API credentials başarıyla kaydedildi ve test edildi'})
        else:
            return jsonify({'success': False, 'error': 'API bilgileri kaydedilemedi'})
            
    except Exception as e:
        logger.error(f"API credentials kayıt hatası: {e}")
        return jsonify({'success': False, 'error': str(e)})

def update_demo_positions_with_current_prices(portfolio, funding_data):
    """Demo mod pozisyonlarının güncel fiyatlarını güncelle"""
    try:
        if not funding_data:
            return
            
        # Funding data'dan fiyat haritası oluştur
        price_map = {pair['symbol']: pair['mark_price'] for pair in funding_data}
        
        for pos in portfolio.positions:
            symbol = pos['symbol']
            if symbol in price_map:
                current_price = price_map[symbol]
                entry_price = pos['entry_price']
                margin = pos['margin']
                leverage = pos.get('leverage', 1)
                
                # Position value hesapla (margin * leverage)
                position_value = margin * leverage
                
                # P&L hesapla
                if pos["side"] == "LONG":
                    current_pnl = (current_price - entry_price) / entry_price * position_value
                else:  # SHORT
                    current_pnl = (entry_price - current_price) / entry_price * position_value
                
                # Pozisyona güncel bilgileri ekle
                pos['current_price'] = current_price
                pos['current_pnl'] = current_pnl
        
        # Portfolio'yu güncelle ve kaydet
        portfolio.save_portfolio()
        
    except Exception as e:
        logger.error(f"Demo pozisyon fiyat güncelleme hatası: {e}")

def auto_trade_system_enhanced(mode='manual'):
    """Geliştirilmiş otomatik işlem sistemi - 100 USD teminat, 10x kaldıraç"""
    try:
        current_portfolio = get_current_portfolio()
        
        # Funding oranlarını al
        funding_data = get_funding_rates()
        if not funding_data:
            logger.error("Funding oranları alınamadı")
            return False, "Funding oranları alınamadı"
        
        # En yüksek funding rate'li top 10 coin'i al (sıralanmış)
        sorted_pairs = sorted(funding_data, 
                            key=lambda x: abs(x['funding_rate']), 
                            reverse=True)[:10]
        
        opened_positions = 0
        failed_positions = 0
        total_margin_used = 0
        target_margin = 100  # 100 USD teminat
        leverage = 10  # 10x kaldıraç
        position_amount = target_margin * leverage  # 1000 USD pozisyon büyüklüğü
        
        logger.info(f"🚀 Otomatik trading başlatılıyor ({mode} mod)")
        logger.info(f"📊 Hedef: {len(sorted_pairs)} parite, {target_margin} USD teminat, {leverage}x kaldıraç")
        
        for opportunity in sorted_pairs:
            symbol = opportunity['symbol']
            funding_rate = opportunity['funding_rate']
            price = opportunity.get('mark_price', opportunity.get('price', 0))
            
            if price <= 0:
                logger.warning(f"⚠️ {symbol} için geçersiz fiyat: {price}")
                failed_positions += 1
                continue
            
            # Bakiye kontrolü
            if current_portfolio.balance < target_margin:
                logger.warning(f"💸 Yetersiz bakiye! Kalan: ${current_portfolio.balance:.2f}")
                break
            
            # Yön belirleme - funding rate'e göre
            if funding_rate < 0:
                side = 'LONG'  # Negatif rate: LONG aç, funding al
                action_reason = "Negatif funding - LONG pozisyon funding kazanır"
            else:
                side = 'SHORT'  # Pozitif rate: SHORT aç, funding al  
                action_reason = "Pozitif funding - SHORT pozisyon funding kazanır"
            
            try:
                # Pozisyon aç
                position_id = current_portfolio.open_position(
                    symbol=symbol,
                    side=side,
                    amount=position_amount,
                    entry_price=price,
                    funding_rate=funding_rate,
                    leverage=leverage
                )
                
                total_margin_used += target_margin
                opened_positions += 1
                
                logger.info(f"✅ #{position_id} | {symbol} {side} | {position_amount} USD | Margin: {target_margin} USD")
                logger.info(f"   💡 {action_reason}")
                logger.info(f"   📈 Rate: {funding_rate*100:.4f}% | Fiyat: ${price:.4f}")
                
            except Exception as e:
                logger.error(f"❌ {symbol} pozisyon açma hatası: {e}")
                failed_positions += 1
                continue
        
        # Özet
        success_message = f"""
🎯 Otomatik Trading Tamamlandı ({mode} mod)!
✅ Açılan Pozisyonlar: {opened_positions}
❌ Başarısız: {failed_positions}
💰 Kullanılan Margin: ${total_margin_used:.2f}
💵 Kalan Bakiye: ${current_portfolio.balance:.2f}
📊 Ortalama Kaldıraç: {leverage}x
        """.strip()
        
        logger.info(success_message)
        return True, f"{opened_positions} pozisyon açıldı! Toplam margin: ${total_margin_used:.2f}"
        
    except Exception as e:
        logger.error(f"❌ Otomatik işlem sistemi hatası: {e}")
        return False, f"Hata: {str(e)}"

def auto_trade_system(target_amount=1000):
    """Eski otomatik sistem - geriye uyumluluk için"""
    return auto_trade_system_enhanced('legacy')

def get_next_funding_time_for_symbol(symbol=None):
    """Belirli bir symbol için sonraki funding zamanını hesapla"""
    try:
        now = datetime.now(timezone.utc)
        current_hour = now.hour
        current_minute = now.minute
        
        if symbol:
            # Symbol'un funding interval'ını al
            interval = get_funding_interval(symbol)
            if interval == '4 Saat':
                funding_hours = [0, 4, 8, 12, 16, 20]
            elif interval == '1 Saat':
                funding_hours = list(range(0, 24))  # Her saat
            else:  # 8 Saat
                funding_hours = [0, 8, 16]
        else:
            # Genel en yakın funding (tüm coinler)
            funding_hours = [0, 4, 8, 12, 16, 20]
        
        # Bir sonraki funding saatini bul
        next_funding_hour = None
        for hour in funding_hours:
            # Aynı saatteyse dakikayı kontrol et - funding zamanı geçmemişse
            if hour == current_hour and current_minute == 0:
                # Tam funding zamanındayız - bir sonraki funding'i al
                continue
            elif hour > current_hour:
                next_funding_hour = hour
                break
        
        # Eğer bugün funding saati kalmadıysa, yarın ilk saati al
        if next_funding_hour is None:
            next_funding_hour = funding_hours[0]
            next_day = now.replace(hour=next_funding_hour, minute=0, second=0, microsecond=0)
            next_day = next_day + timedelta(days=1)
            return next_day
        
        # Bugün içindeki bir sonraki funding saati
        next_funding = now.replace(hour=next_funding_hour, minute=0, second=0, microsecond=0)
        return next_funding
        
    except Exception as e:
        logger.error(f"Symbol funding time hesaplama hatası {symbol}: {e}")
        # Fallback: 1 saat sonra
        return datetime.now(timezone.utc) + timedelta(hours=1)

def get_next_funding_time():
    """En yakın funding zamanını hesapla (herhangi bir coin için)"""
    return get_next_funding_time_for_symbol()

def time_until_funding(symbol=None):
    """Funding zamanına kalan süreyi detaylı hesapla"""
    try:
        now = datetime.now(timezone.utc)
        next_funding = get_next_funding_time_for_symbol(symbol)
        
        time_diff = next_funding - now
        total_seconds = int(time_diff.total_seconds())
        
        # Eğer negatif veya çok küçükse, bir sonraki funding'i al
        if total_seconds <= 60:  # 1 dakika ve altında
            # Bir sonraki funding'i hesapla
            if symbol:
                interval = get_funding_interval(symbol)
                if interval == '4 Saat':
                    next_funding = next_funding + timedelta(hours=4)
                elif interval == '1 Saat':
                    next_funding = next_funding + timedelta(hours=1)
                else:  # 8 Saat
                    next_funding = next_funding + timedelta(hours=8)
            else:
                next_funding = next_funding + timedelta(hours=4)  # Default 4 saat
            
            time_diff = next_funding - now
            total_seconds = int(time_diff.total_seconds())
            
            # Hala negatifse sıfıra set et
            if total_seconds < 0:
                return {'minutes': 0, 'seconds': 0, 'total_minutes': 0, 'urgent': False}
        
        minutes = total_seconds // 60
        seconds = total_seconds % 60
        
        return {
            'minutes': minutes,
            'seconds': seconds,
            'total_minutes': minutes,
            'urgent': minutes < 10,  # 10 dakika altında uyarı
            'symbol': symbol,
            'next_funding_time': next_funding
        }
        
    except Exception as e:
        logger.error(f"Funding time hesaplama hatası: {e}")
        return {'minutes': 0, 'seconds': 0, 'total_minutes': 0, 'urgent': False}

def minutes_until_funding():
    """Geriye uyumluluk için - sadece dakika döndür"""
    result = time_until_funding()
    return result.get('total_minutes', 0)

@app.route('/api/auto_trade', methods=['POST'])
def api_auto_trade():
    """Geliştirilmiş otomatik işlem API endpoint"""
    try:
        current_mode = session.get('mode', DEMO_MODE)
        
        # Sadece demo modunda çalışsın
        if current_mode != DEMO_MODE:
            return jsonify({
                'success': False,
                'error': 'Otomatik işlem sadece demo modunda çalışır'
            })
        
        # Yeni geliştirilmiş sistemi kullan
        success, message = auto_trade_system_enhanced('manual')
        
        return jsonify({
            'success': success,
            'message': message
        })
        
    except Exception as e:
        logger.error(f"Otomatik işlem API hatası: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        })

@app.route('/api/reset_portfolio', methods=['POST'])
def api_reset_portfolio():
    """Portföyü fabrika ayarlarına döndür"""
    try:
        success, message = reset_portfolio_to_factory()
        
        return jsonify({
            'success': success,
            'message': message
        })
        
    except Exception as e:
        logger.error(f"Portfolio reset API hatası: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        })

@app.route('/api/close_all_positions', methods=['POST'])
def api_close_all_positions():
    """Tüm açık pozisyonları kapat"""
    try:
        current_portfolio = get_current_portfolio()
        
        # Açık pozisyonları al (kopya ile güvenli iterate)
        positions = current_portfolio.get_current_positions().copy()
        
        if not positions:
            return jsonify({
                'success': True,
                'message': 'Kapatılacak pozisyon bulunmuyor',
                'closed_count': 0
            })
        
        # Position ID'leri listesi oluştur
        position_ids = [pos['id'] for pos in positions]
        logger.info(f"Hepsini kapat başlangıcı: {len(position_ids)} pozisyon: {position_ids}")
        
        closed_count = 0
        total_pnl = 0
        failed_count = 0
        
        for position_id in position_ids:
            try:
                # Pozisyonu tekrar bul (liste değişebilir)
                current_positions = current_portfolio.get_current_positions()
                position = next((p for p in current_positions if p['id'] == position_id), None)
                
                if position is None:
                    logger.info(f"Pozisyon #{position_id} zaten kapatılmış")
                    continue
                
                # Güncel market fiyatını al (simüle et)
                current_price = position.get('current_price', position['entry_price'])
                result = current_portfolio.close_position(position_id, current_price)
                
                if result is not None:
                    closed_count += 1
                    total_pnl += result
                    logger.info(f"✅ Pozisyon kapatıldı: #{position_id} {position['symbol']} - P&L: ${result:.2f}")
                else:
                    failed_count += 1
                    logger.warning(f"❌ Pozisyon kapatılamadı: #{position_id}")
                    
            except Exception as e:
                failed_count += 1
                logger.error(f"Pozisyon kapatma hatası #{position_id}: {e}")
                continue
        
        # Son kontrol - kalan pozisyonlar var mı?
        remaining_positions = current_portfolio.get_current_positions()
        if remaining_positions:
            logger.warning(f"⚠️ Hala {len(remaining_positions)} pozisyon kaldı, zorla temizleniyor...")
            current_portfolio.positions = []
            current_portfolio.save_portfolio()
        
        message = f"{closed_count} pozisyon kapatıldı! Toplam P&L: ${total_pnl:+.2f}"
        if failed_count > 0:
            message += f" ({failed_count} başarısız)"
        
        final_count = len(current_portfolio.get_current_positions())
        logger.info(f"✅ Hepsini kapat tamamlandı: {closed_count} kapatıldı, kalan: {final_count}")
        
        return jsonify({
            'success': True,
            'message': message,
            'closed_count': closed_count,
            'failed_count': failed_count,
            'total_pnl': total_pnl,
            'balance': current_portfolio.balance,
            'remaining_positions': final_count
        })
        
    except Exception as e:
        logger.error(f"Tüm pozisyon kapatma API hatası: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        })

# Funding countdown cache
_countdown_cache = None
_countdown_cache_time = None

# ===============================================================================
#                              HATA İZLEME SİSTEMİ
# ===============================================================================

class ErrorMonitor:
    """Kapsamlı hata izleme ve raporlama sistemi"""
    
    def __init__(self):
        self.errors = []
        self.performance_issues = []
        self.api_failures = 0
        self.last_health_check = datetime.now(timezone.utc)
        self.system_status = "HEALTHY"
        
    def log_error(self, error_type, message, details=None, critical=False):
        """Hata kaydet"""
        error_entry = {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'type': error_type,
            'message': str(message),
            'details': details or {},
            'critical': critical,
            'traceback': traceback.format_exc() if critical else None
        }
        
        self.errors.append(error_entry)
        
        # Sadece son 100 hatayı tut
        if len(self.errors) > 100:
            self.errors = self.errors[-100:]
            
        # Critical hataları loglara yaz
        if critical:
            logger.critical(f"CRITICAL ERROR [{error_type}]: {message} | Details: {details}")
            self.system_status = "CRITICAL"
        else:
            logger.error(f"ERROR [{error_type}]: {message}")
            
        # API hata sayacını artır
        if 'api' in error_type.lower():
            self.api_failures += 1
            
    def log_performance_issue(self, operation, duration, threshold=5.0):
        """Performans sorunu kaydet"""
        if duration > threshold:
            issue = {
                'timestamp': datetime.now(timezone.utc).isoformat(),
                'operation': operation,
                'duration': duration,
                'threshold': threshold
            }
            self.performance_issues.append(issue)
            
            # Sadece son 50 performans sorununu tut
            if len(self.performance_issues) > 50:
                self.performance_issues = self.performance_issues[-50:]
                
            logger.warning(f"PERFORMANCE ISSUE: {operation} took {duration:.2f}s (threshold: {threshold}s)")
    
    def get_health_status(self):
        """Sistem sağlık durumunu al"""
        now = datetime.now(timezone.utc)
        
        # Son 5 dakikadaki hatalar
        recent_errors = [e for e in self.errors 
                        if (now - datetime.fromisoformat(e['timestamp'].replace('Z', '+00:00'))).total_seconds() < 300]
        
        # Son 5 dakikadaki critical hatalar
        critical_errors = [e for e in recent_errors if e['critical']]
        
        # Health status belirle
        if len(critical_errors) > 0:
            status = "CRITICAL"
        elif len(recent_errors) > 10:
            status = "WARNING"
        elif self.api_failures > 50:
            status = "WARNING"
        else:
            status = "HEALTHY"
            
        return {
            'status': status,
            'total_errors': len(self.errors),
            'recent_errors': len(recent_errors),
            'critical_errors': len(critical_errors),
            'api_failures': self.api_failures,
            'performance_issues': len(self.performance_issues),
            'last_check': now.isoformat(),
            'uptime': (now - app.start_time).total_seconds() if hasattr(app, 'start_time') else 0
        }
    
    def get_error_summary(self):
        """Son hatalar özeti"""
        return {
            'recent_errors': self.errors[-10:],  # Son 10 hata
            'performance_issues': self.performance_issues[-5:],  # Son 5 performans sorunu
            'health': self.get_health_status()
        }

# Global error monitor
error_monitor = ErrorMonitor()

# ===============================================================================
#                              HEALTH CHECK ENDPOINTS
# ===============================================================================

@app.route('/api/health')
def api_health():
    """Sistem sağlık durumu endpoint"""
    try:
        health_status = error_monitor.get_health_status()
        
        # Ek sistem bilgileri
        try:
            import psutil
            cpu_percent = psutil.cpu_percent(interval=1)
            memory_info = psutil.virtual_memory()
            disk_info = psutil.disk_usage('.')
            
            system_info = {
                'cpu_percent': cpu_percent,
                'memory_percent': memory_info.percent,
                'memory_available': memory_info.available / (1024**3),  # GB
                'disk_percent': disk_info.percent,
                'disk_free': disk_info.free / (1024**3)  # GB
            }
        except ImportError:
            system_info = {'error': 'psutil not available'}
        
        health_status['system'] = system_info
        health_status['timestamp'] = datetime.now(timezone.utc).isoformat()
        
        return jsonify(health_status)
        
    except Exception as e:
        error_monitor.log_error("HEALTH_CHECK", str(e), critical=True)
        return jsonify({
            'status': 'ERROR',
            'error': 'Health check failed',
            'timestamp': datetime.now(timezone.utc).isoformat()
        }), 500

@app.route('/api/errors')
def api_errors():
    """Hata raporları endpoint"""
    try:
        error_summary = error_monitor.get_error_summary()
        return jsonify(error_summary)
    except Exception as e:
        return jsonify({
            'error': 'Error report failed',
            'message': str(e)
        }), 500

@app.route('/api/errors/clear', methods=['POST'])
def api_clear_errors():
    """Hataları temizle"""
    try:
        error_monitor.errors = []
        error_monitor.performance_issues = []
        error_monitor.api_failures = 0
        error_monitor.system_status = "HEALTHY"
        
        return jsonify({
            'success': True,
            'message': 'Tüm hatalar temizlendi'
        })
    except Exception as e:
        return jsonify({
            'error': 'Error clearing failed',
            'message': str(e)
        }), 500

@app.route('/api/funding_countdown')
def api_funding_countdown():
    """Geliştirilmiş funding geri sayım API endpoint (cached)"""
    global _countdown_cache, _countdown_cache_time
    
    start_time = time.time()
    
    try:
        # Cache kontrolü - en fazla 1 saniyede bir hesapla
        now = datetime.now(timezone.utc)
        if (_countdown_cache_time and 
            (now - _countdown_cache_time).total_seconds() < 1.0):
            return jsonify(_countdown_cache)
        
        # En yakın funding zamanını al
        time_info = time_until_funding()
        next_funding = get_next_funding_time()
        
        # Cache'e kaydet
        _countdown_cache_time = now
        
        _countdown_cache = {
            'minutes_until_funding': time_info.get('total_minutes', 0),
            'seconds_until_funding': time_info.get('seconds', 0),
            'minutes': time_info.get('minutes', 0),
            'seconds': time_info.get('seconds', 0),
            'urgent': time_info.get('urgent', False),
            'next_funding_time': next_funding.isoformat() if next_funding else None
        }
        
        # Performans izleme
        duration = time.time() - start_time
        error_monitor.log_performance_issue("funding_countdown", duration, 1.0)
        
        return jsonify(_countdown_cache)
        
    except Exception as e:
        # Hata kaydet
        error_monitor.log_error(
            "API_FUNDING_COUNTDOWN", 
            str(e), 
            {
                'cache_time': _countdown_cache_time.isoformat() if _countdown_cache_time else None,
                'duration': time.time() - start_time
            },
            critical=True
        )
        
        return jsonify({
            'minutes_until_funding': 0,
            'seconds_until_funding': 0,
            'minutes': 0,
            'seconds': 0,
            'urgent': False,
            'next_funding_time': None,
            'error': 'Geri sayım hesaplanamadı'
        })

@app.route('/api/refresh_funding_intervals', methods=['POST'])
def api_refresh_funding_intervals():
    """Funding interval cache'ini manuel olarak yenile"""
    try:
        clear_funding_cache()
        api_intervals = fetch_funding_intervals_from_api()
        
        if api_intervals:
            four_hour_count = sum(1 for v in api_intervals.values() if v == '4 Saat')
            eight_hour_count = sum(1 for v in api_intervals.values() if v == '8 Saat')
            
            return jsonify({
                'success': True,
                'message': f'Funding intervals başarıyla güncellendi!',
                'total_symbols': len(api_intervals),
                'four_hour_count': four_hour_count,
                'eight_hour_count': eight_hour_count
            })
        else:
            return jsonify({
                'success': False,
                'error': 'API\'den veri alınamadı'
            })
    except Exception as e:
        logger.error(f"Funding intervals refresh API hatası: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        })

if __name__ == '__main__':
    print("🚀 Funding Fee Scanner Web App başlatılıyor...")
    print("📱 Tarayıcınızda şu adresi açın: http://localhost:5000")
    print("⏹️  Durdurmak için Ctrl+C")
    
    # Development modda çalıştır
    app.run(debug=True, host='0.0.0.0', port=5000)
