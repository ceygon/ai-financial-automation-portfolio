"""
===============================================================================
                    BINANCE FUNDING FEE SCANNER v2.0
===============================================================================

🚀 PROGRAM AÇIKLAMASI:
Bu program Binance Futures borsasındaki tüm USDT paritelerinin fonlama oranlarını
gerçek zamanlı olarak analiz eder ve en karlı arbitraj fırsatlarını bulur.

📊 NE YAPAR?
1. Binance'in public API'sinden gerçek fonlama oranlarını çeker
2. 500+ USDT paritesini tarar ve analiz eder
3. En yüksek fonlama oranlarını (hem pozitif hem negatif) bulur
4. Sıfır noktasından uzaklığa göre TOP 10 fırsatı listeler
5. Geri sayım ile fonlama saatlerini gösterir
6. Detaylı kar simülasyonu yapar
7. İlk 3 fırsat için adım adım işlem rehberi sunar

💰 FONLAMA ORANI STRATEJİSİ:
- NEGATIF ORAN (-0.5%): LONG pozisyon aç → Sen ödeme alırsın!
- POZİTİF ORAN (+0.3%): SHORT pozisyon aç → Sen ödeme alırsın!

⏰ ZAMANLAMA:
- Fonlama saatinden 2 dakika önce pozisyon aç
- Fonlama ödemesi alındıktan 1 dakika sonra pozisyonu kapat
- Böylece minimum risk ile fonlama karı elde et

🎯 ÖZELLİKLER:
✅ API anahtarı gerektirmez (Public API kullanır)
✅ Gerçek zamanlı Binance verileri
✅ Renkli ve görsel arayüz
✅ Geri sayım sistemi
✅ Hem pozitif hem negatif oranları gösterir
✅ Profesyonel tablo tasarımı
✅ Detaylı kar hesaplaması
✅ Risk yönetimi tavsiyeleri

🔧 KURULUM:
1. pip install requests
2. python Funding.py

📈 ÖRNEK KULLANIM:
Program çalıştığında en yüksek fonlama oranlarını gösterir:
- 1. MYXUSDT: -0.653% → LONG aç (Sen ödeme alırsın!)
- 2. GALAUSDT: +0.375% → SHORT aç (Sen ödeme alırsın!)

⚠️ UYARI: Bu sadece analiz aracıdır. Gerçek işlem yapmaz.
Kendi araştırmanızı yapın ve risk yönetimini ihmal etmeyin.

Geliştirici: AI Assistant
Versiyon: 2.0
Tarih: 2025-09-12
===============================================================================
"""

# Gerekli kütüphaneleri içe aktar
import requests
import time
import logging
from datetime import datetime, timedelta
import json
import os

# Windows için renk kodları
class Colors:
    RED = '\033[91m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    CYAN = '\033[96m'
    WHITE = '\033[97m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'
    END = '\033[0m'
    
    @staticmethod
    def init_windows():
        """Windows konsolunda ANSI renk kodlarını etkinleştir"""
        os.system('color')

# Windows renk desteğini etkinleştir
Colors.init_windows()

# === SANAL PORTFÖY SİSTEMİ ===
class VirtualPortfolio:
    def __init__(self, portfolio_file="virtual_portfolio.json", initial_balance=1000):
        self.initial_balance = initial_balance
        self.balance = initial_balance
        self.positions = []  # Açık pozisyonlar
        self.trade_history = []  # Tamamlanan işlemler
        self.total_pnl = 0
        self.data_file = portfolio_file
        self.load_portfolio()
    
    def save_portfolio(self):
        """Portföy verilerini dosyaya kaydet"""
        data = {
            "initial_balance": self.initial_balance,
            "balance": self.balance,
            "positions": self.positions,
            "trade_history": self.trade_history,
            "total_pnl": self.total_pnl
        }
        try:
            with open(self.data_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Portföy kaydedilemedi: {e}")
    
    def load_portfolio(self):
        """Portföy verilerini dosyadan yükle"""
        try:
            with open(self.data_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                self.initial_balance = data.get("initial_balance", 1000)
                self.balance = data.get("balance", self.initial_balance)
                self.positions = data.get("positions", [])
                self.trade_history = data.get("trade_history", [])
                self.total_pnl = data.get("total_pnl", 0)
        except FileNotFoundError:
            # İlk çalıştırmada dosya yoksa varsayılan değerler
            pass
        except Exception as e:
            logger.error(f"Portföy yüklenemedi: {e}")
    
    def open_position(self, symbol, side, amount, entry_price, funding_rate, leverage=1):
        """Yeni pozisyon aç"""
        position_id = len(self.positions) + len(self.trade_history) + 1
        
        # Kaldıraçlı hesaplama
        margin_required = amount / leverage  # Gerçek margin ihtiyacı
        position_size = amount  # Pozisyon büyüklüğü (kaldıraçlı)
        
        position = {
            "id": position_id,
            "symbol": symbol,
            "side": side,  # "LONG" veya "SHORT"
            "amount": amount,
            "position_size": position_size,
            "margin_used": margin_required,
            "leverage": leverage,
            "entry_price": entry_price,
            "entry_time": datetime.now().isoformat(),
            "funding_rate": funding_rate,
            "status": "OPEN",
            "funding_collected": 0,
            "pnl": 0
        }
        self.positions.append(position)
        self.balance -= margin_required  # Sadece margin'i bakiyeden düş
        self.save_portfolio()
        return position_id
    
    def close_position(self, position_id, exit_price):
        """Pozisyonu kapat"""
        for i, pos in enumerate(self.positions):
            if pos["id"] == position_id:
                # Kaldıraçlı PnL hesapla
                leverage = pos.get("leverage", 1)
                position_value = pos["amount"]  # Kaldıraçlı pozisyon değeri
                margin_used = pos.get("margin_used", pos["amount"])  # Kullanılan margin
                
                if pos["side"] == "LONG":
                    price_pnl = (exit_price - pos["entry_price"]) / pos["entry_price"] * position_value
                else:  # SHORT
                    price_pnl = (pos["entry_price"] - exit_price) / pos["entry_price"] * position_value
                
                total_pnl = price_pnl + pos["funding_collected"]
                
                # Pozisyonu kapat
                pos["exit_price"] = exit_price
                pos["exit_time"] = datetime.now().isoformat()
                pos["price_pnl"] = price_pnl
                pos["total_pnl"] = total_pnl
                pos["status"] = "CLOSED"
                
                # Balance'ı güncelle - margin'i geri ver + PnL
                self.balance += margin_used + total_pnl
                self.total_pnl += total_pnl
                
                # Trade history'e ekle
                self.trade_history.append(pos)
                
                # Açık pozisyonlardan çıkar
                self.positions.pop(i)
                
                self.save_portfolio()
                return total_pnl
        return None
    
    def collect_funding(self, position_id, funding_amount):
        """Fonlama ödemesi topla"""
        for pos in self.positions:
            if pos["id"] == position_id:
                pos["funding_collected"] += funding_amount
                self.balance += funding_amount
                self.save_portfolio()
                return True
        return False
    
    def get_current_positions(self):
        """Açık pozisyonları getir"""
        return self.positions
    
    @property
    def current_total_pnl(self):
        """Açık pozisyonların güncel toplam PnL'i + kapatılan işlemlerden kazanç"""
        # Kapatılan işlemlerden gelen toplam kar
        closed_pnl = self.total_pnl
        
        # Açık pozisyonlardan güncel kar/zarar
        open_pnl = 0
        for pos in self.positions:
            current_pnl = pos.get('current_pnl', 0)
            funding_collected = pos.get('funding_collected', 0)
            open_pnl += current_pnl + funding_collected
        
        return closed_pnl + open_pnl
    
    def get_portfolio_summary(self):
        """Portföy özeti"""
        return {
            "initial_balance": self.initial_balance,
            "current_balance": self.balance,
            "total_pnl": self.total_pnl,
            "open_positions": len(self.positions),
            "total_trades": len(self.trade_history),
            "win_rate": self.calculate_win_rate()
        }
    
    def calculate_win_rate(self):
        """Kazanma oranını hesapla"""
        if not self.trade_history:
            return 0
        wins = sum(1 for trade in self.trade_history if trade["total_pnl"] > 0)
        return (wins / len(self.trade_history)) * 100

# Global portföy instance
portfolio = VirtualPortfolio()

# --- LOGLAma AYARLARI ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('funding_scanner.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# --- BINANCE PUBLIC API AYARLARI ---
# Public endpoint'ler için API anahtarı gerekmez
BINANCE_BASE_URL = "https://fapi.binance.com"

# --- TEMEL AYARLAR ---
# Sadece bu eşikten daha yüksek mutlak fonlama oranına sahip olanları dikkate al
FUNDING_RATE_THRESHOLD = 0.0001 # %0.01'e denk gelir (daha düşük eşik - hem pozitif hem negatif görmek için)

# --- YARDIMCI FONKSİYONLAR ---
def make_binance_request(endpoint):
    """Binance public API'ye güvenli istek gönderir"""
    url = f"{BINANCE_BASE_URL}{endpoint}"
    
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        logger.error(f"API isteği başarısız: {e}")
        return None
    except json.JSONDecodeError as e:
        logger.error(f"JSON çözümleme hatası: {e}")
        return None

def test_connection():
    """Binance API bağlantısını test eder"""
    try:
        data = make_binance_request("/fapi/v1/time")
        if data and 'serverTime' in data:
            logger.info("Binance Futures Public API'ye başarıyla bağlanıldı.")
            return True
        else:
            logger.error("API bağlantı testi başarısız.")
            return False
    except Exception as e:
        logger.error(f"Bağlantı testi hatası: {e}")
        return False

def calculate_countdown(next_funding_time):
    """Fonlama saatine geri sayım hesaplar"""
    try:
        current_time = datetime.now()
        funding_time = datetime.fromtimestamp(next_funding_time / 1000)
        
        if funding_time <= current_time:
            return "Fonlama zamanı geçti", "PASSED"
        
        time_diff = funding_time - current_time
        
        hours = time_diff.seconds // 3600
        minutes = (time_diff.seconds % 3600) // 60
        seconds = time_diff.seconds % 60
        
        countdown_str = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        
        # Renk belirleme (son dakikalar kırmızı)
        if time_diff.total_seconds() <= 300:  # Son 5 dakika
            color = Colors.RED
        elif time_diff.total_seconds() <= 900:  # Son 15 dakika
            color = Colors.YELLOW
        else:
            color = Colors.GREEN
            
        return countdown_str, color
        
    except Exception as e:
        return "Hesaplama hatası", Colors.RED

def format_funding_rate(rate):
    """Fonlama oranını renkli formatlayarak döndürür"""
    rate_percent = rate * 100
    
    if rate > 0:
        # Pozitif oran - SHORT fırsatı (Kırmızı)
        return f"{Colors.RED}{rate_percent:+.4f}%{Colors.END}"
    else:
        # Negatif oran - LONG fırsatı (Yeşil)
        return f"{Colors.GREEN}{rate_percent:+.4f}%{Colors.END}"

def get_strategy_color(rate):
    """Strateji rengini döndürür"""
    if rate > 0:
        return Colors.RED + "SHORT (SATIŞ)" + Colors.END
    else:
        return Colors.GREEN + "LONG (ALIŞ)" + Colors.END

def get_funding_rates():
    """Tüm vadeli işlem paritelerinin fonlama oranlarını getirir"""
    logger.info("Binance Futures gerçek verilerinden fonlama oranları çekiliyor...")
    
    # API rate limiting için kısa bekleme
    time.sleep(0.1)
    
    # Premium index endpoint'i - gerçek fonlama oranları
    data = make_binance_request("/fapi/v1/premiumIndex")
    
    if not data:
        logger.error("Fonlama oranları alınamadı.")
        return None
    
    # Sadece USDT çiftlerini filtrele ve organize et
    usdt_pairs = []
    for item in data:
        if item['symbol'].endswith('USDT'):
            try:
                funding_rate = float(item['lastFundingRate'])
                mark_price = float(item['markPrice'])
                usdt_pairs.append({
                    'symbol': item['symbol'],
                    'funding_rate': funding_rate,
                    'mark_price': mark_price,
                    'next_funding_time': int(item['nextFundingTime'])
                })
            except (ValueError, KeyError) as e:
                logger.warning(f"Veri işleme hatası {item.get('symbol', 'Unknown')}: {e}")
                continue
    
    logger.info(f"Toplam {len(usdt_pairs)} USDT çifti bulundu.")
    return usdt_pairs

def find_best_funding_rate_opportunity():
    """
    En iyi fonlama oranı fırsatlarını bulur ve görsel tablo halinde listeler.
    """
    pairs = get_funding_rates()
    
    if not pairs:
        return None
    
    # Sıfır noktasından uzaklığa göre sırala (mutlak değer - karışık pozitif/negatif)
    sorted_pairs = sorted(pairs, key=lambda x: abs(x['funding_rate']), reverse=True)
    
    # İlk 10 fırsatı al - hem pozitif hem negatif olması için kontrol
    top_pairs = []
    positive_count = 0
    negative_count = 0
    
    for pair in sorted_pairs:
        if len(top_pairs) >= 10:
            break
        
        # Karışık sıralama için hem pozitif hem negatif oranları dahil et
        if pair['funding_rate'] > 0:
            positive_count += 1
        else:
            negative_count += 1
            
        top_pairs.append(pair)
    
    # Eğer sadece bir tip varsa (sadece negatif), daha fazla çeşitlilik için ek pariteler ekle
    if positive_count == 0 or negative_count == 0:
        top_pairs = sorted_pairs[:10]  # En yüksek mutlak değerleri al
    
    # Açık pozisyonları al
    open_positions = portfolio.get_current_positions()
    position_symbols = {pos['symbol']: pos for pos in open_positions}
    
    # Başlık
    print(f"\n{Colors.BOLD}{Colors.CYAN}{'╔' + '═'*110 + '╗'}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}║{' '*35}🏆 TOP 10 FUNDING RATE OPPORTUNITIES 🏆{' '*36}║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}║{' '*40}(Sıfır Noktasından Uzaklığa Göre){' '*37}║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}{'╠' + '═'*110 + '╣'}{Colors.END}")
    
    # Tablo başlığı
    print(f"{Colors.BOLD}{Colors.WHITE}║ Sıra │ Parite      │ Oran      │ Strateji   │ Fiyat    │ Geri Sayım │ Durum     │ $100 Kar ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}{'╠' + '═'*110 + '╣'}{Colors.END}")
    
    for i, pair in enumerate(top_pairs, 1):
        rate = pair['funding_rate']
        rate_percent = rate * 100
        symbol = pair['symbol']
        
        # Oran renklendirme
        if rate > 0:
            rate_str = f"{Colors.RED}{Colors.BOLD}+{rate_percent:.3f}%{Colors.END}"
            strategy = f"{Colors.RED}📉 SHORT{Colors.END}"
        else:
            rate_str = f"{Colors.GREEN}{Colors.BOLD}{rate_percent:.3f}%{Colors.END}"
            strategy = f"{Colors.GREEN}📈 LONG {Colors.END}"
        
        # Geri sayım hesapla
        countdown, countdown_color = calculate_countdown(pair['next_funding_time'])
        countdown_str = f"{countdown_color}{countdown}{Colors.END}"
        
        # Sıra renklendirme (en yüksekler altın rengi)
        if i <= 3:
            rank_color = f"{Colors.YELLOW}{Colors.BOLD}"
        else:
            rank_color = f"{Colors.WHITE}{Colors.BOLD}"
        
        # Parite ismi kısaltma
        symbol_short = symbol[:10] + '..' if len(symbol) > 10 else symbol
        
        # Pozisyon durumu kontrol et
        if symbol in position_symbols:
            pos = position_symbols[symbol]
            current_pnl = pos.get('current_pnl', 0)
            funding_collected = pos.get('funding_collected', 0)
            total_pnl = current_pnl + funding_collected
            pnl_color = Colors.GREEN if total_pnl >= 0 else Colors.RED
            status = f"{Colors.MAGENTA}#{pos['id']} AÇIK{Colors.END}"
            kar_durum = f"{pnl_color}{total_pnl:+.2f}{Colors.END}"
        else:
            status = f"{Colors.WHITE}     -{Colors.END}"
            kar_durum = f"{Colors.WHITE}    -{Colors.END}"
        
        # $100 yatırımda muhtemel kar
        potential_profit = 100 * abs(rate)
        profit_color = Colors.GREEN if rate != 0 else Colors.WHITE
        
        print(f"{Colors.BOLD}{Colors.WHITE}║ {rank_color}{i:2d}   {Colors.END}{Colors.BOLD}{Colors.WHITE}│ "
              f"{Colors.CYAN}{symbol_short:<11}{Colors.END}{Colors.BOLD}{Colors.WHITE} │ "
              f"{rate_str:<15} │ "
              f"{strategy:<16} │ "
              f"{Colors.CYAN}${pair['mark_price']:>6.2f}{Colors.END}{Colors.BOLD}{Colors.WHITE}  │ "
              f"{countdown_str:<17} │ "
              f"{status:<15} │ "
              f"{profit_color}${potential_profit:>6.3f}{Colors.END}{Colors.BOLD}{Colors.WHITE} ║{Colors.END}")
    
    print(f"{Colors.BOLD}{Colors.CYAN}{'╚' + '═'*110 + '╝'}{Colors.END}")
    
    # Özel bilgi kutusu
    print(f"\n{Colors.YELLOW}{Colors.BOLD}┌{'─'*60}┐{Colors.END}")
    print(f"{Colors.YELLOW}{Colors.BOLD}│{' '*18}💡 HIZLI STRATEJİ REHBERİ{' '*19}│{Colors.END}")
    print(f"{Colors.YELLOW}{Colors.BOLD}├{'─'*60}┤{Colors.END}")
    print(f"{Colors.YELLOW}│ {Colors.GREEN}📈 LONG{Colors.YELLOW}  : Negatif oran → Sen ödeme alırsın!{' '*14}│{Colors.END}")
    print(f"{Colors.YELLOW}│ {Colors.RED}📉 SHORT{Colors.YELLOW} : Pozitif oran → Sen ödeme alırsın!{' '*14}│{Colors.END}")
    print(f"{Colors.YELLOW}│ {Colors.CYAN}⏰ Timing{Colors.YELLOW}: 2 dk önce gir, 1 dk sonra çık{' '*18}│{Colors.END}")
    print(f"{Colors.YELLOW}{Colors.BOLD}└{'─'*60}┘{Colors.END}")
    
    # En iyi fırsatı döndür
    best_opportunity = {
        "symbol": top_pairs[0]['symbol'],
        "funding_rate": top_pairs[0]['funding_rate'],
        "mark_price": top_pairs[0]['mark_price'],
        "next_funding_time": top_pairs[0]['next_funding_time'],
        "top_pairs": top_pairs  # Top pairs'i de gönder
    }

    return best_opportunity

def simulate_trade(opportunity, top_pairs=None):
    """
    En iyi fırsatı detaylı görsel analiz ile sunar.
    """
    if not opportunity or not opportunity["symbol"]:
        print(f"{Colors.RED}İşlem yapılacak uygun bir fırsat bulunamadı.{Colors.END}")
        return

    symbol = opportunity["symbol"]
    rate = opportunity["funding_rate"]
    price = opportunity["mark_price"]
    next_funding = datetime.fromtimestamp(opportunity["next_funding_time"] / 1000)
    
    # Geri sayım hesapla
    countdown, countdown_color = calculate_countdown(opportunity["next_funding_time"])
    
    # Ana analiz başlığı
    print(f"\n{Colors.BOLD}{Colors.MAGENTA}{'┌' + '─'*78 + '┐'}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}│{' '*25}🎯 EN İYİ FIRSAT ANALİZİ 🎯{' '*26}│{Colors.END}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}{'└' + '─'*78 + '┘'}{Colors.END}")
    
    # Bilgi tablosu
    print(f"\n{Colors.BOLD}{Colors.CYAN}{'╔' + '═'*60 + '╗'}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}║{' '*22}📊 FIRSAT BİLGİLERİ{' '*21}║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}{'╠' + '═'*60 + '╣'}{Colors.END}")
    
    # Oran renklendirme
    if rate > 0:
        rate_display = f"{Colors.RED}{Colors.BOLD}+{rate*100:.4f}%{Colors.END}"
        strategy_display = f"{Colors.RED}{Colors.BOLD}📉 SHORT (SATIŞ){Colors.END}"
        strategy_color = Colors.RED
    else:
        rate_display = f"{Colors.GREEN}{Colors.BOLD}{rate*100:.4f}%{Colors.END}"
        strategy_display = f"{Colors.GREEN}{Colors.BOLD}📈 LONG (ALIŞ){Colors.END}"
        strategy_color = Colors.GREEN
    
    print(f"{Colors.BOLD}{Colors.WHITE}║ Parite        : {Colors.CYAN}{symbol:<30}{Colors.WHITE} ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.WHITE}║ Güncel Fiyat  : {Colors.CYAN}${price:>29,.2f}{Colors.WHITE} ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.WHITE}║ Fonlama Oranı : {rate_display:<38} ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.WHITE}║ Strateji      : {strategy_display:<38} ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.WHITE}║ Fonlama Saati : {Colors.BLUE}{next_funding.strftime('%Y-%m-%d %H:%M:%S'):<30}{Colors.WHITE} ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.WHITE}║ Geri Sayım    : {countdown_color}{countdown:<30}{Colors.WHITE} ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}{'╚' + '═'*60 + '╝'}{Colors.END}")
    
    # Kar hesaplaması
    investment = 1000  # 1000 USDT örnek yatırım
    funding_profit = investment * abs(rate)
    
    # Kar Simülasyonu Tablosu
    print(f"\n{Colors.BOLD}{Colors.GREEN}{'╔' + '═'*65 + '╗'}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.GREEN}║{' '*25}💰 KAR SİMÜLASYONU 💰{' '*24}║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.GREEN}{'╠' + '═'*65 + '╣'}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.WHITE}║ Yatırım Miktarı     : {Colors.YELLOW}${investment:,} USDT{' '*25}{Colors.WHITE} ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.WHITE}║ Fonlama Karı        : {Colors.GREEN}${funding_profit:.4f} USDT{' '*24}{Colors.WHITE} ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.WHITE}║ Kar Oranı          : {Colors.CYAN}{abs(rate)*100:.4f}% (8 saatte bir){' '*18}{Colors.WHITE} ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.WHITE}║ Günlük Potansiyel   : {Colors.GREEN}${funding_profit*3:.4f} USDT (3 fonlama){' '*14}{Colors.WHITE} ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.WHITE}║ Aylık Potansiyel    : {Colors.GREEN}${funding_profit*90:.2f} USDT (30 gün){' '*16}{Colors.WHITE} ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.GREEN}{'╚' + '═'*65 + '╝'}{Colors.END}")

    # İşlem Adımları - İlk 3 örnek için detaylı
    profit_side = "LONG" if rate < 0 else "SHORT"
    
    # Top 3 pariteden örnekler al
    if top_pairs and len(top_pairs) >= 3:
        top_3 = top_pairs[:3]
    else:
        # Hata durumunda sadece mevcut fırsatı göster
        top_3 = [{
            'symbol': symbol,
            'funding_rate': rate,
            'next_funding_time': opportunity["next_funding_time"]
        }]
    
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'╔' + '═'*85 + '╗'}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}║{' '*30}📋 İŞLEM ADIMLARI 📋{' '*32}║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}║{' '*25}(İlk 3 Fırsat İçin Örnekler){' '*27}║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'╠' + '═'*85 + '╣'}{Colors.END}")
    
    for i, pair in enumerate(top_3, 1):
        p_rate = pair['funding_rate']
        p_symbol = pair['symbol']
        p_side = "LONG" if p_rate < 0 else "SHORT"
        p_action = "ALIŞ" if p_rate < 0 else "SATIŞ"
        p_color = Colors.GREEN if p_rate < 0 else Colors.RED
        p_emoji = "📈" if p_rate < 0 else "📉"
        
        # Fonlama saati hesapla
        funding_time = datetime.fromtimestamp(pair['next_funding_time'] / 1000)
        entry_time = funding_time - timedelta(minutes=2)
        exit_time = funding_time + timedelta(minutes=1)
        
        print(f"{Colors.BOLD}{Colors.WHITE}║ {Colors.YELLOW}{i}. ÖRNEK{Colors.WHITE} - {p_color}{p_symbol}{Colors.WHITE} ({p_color}{p_rate*100:+.3f}%{Colors.WHITE}){' '*(40-len(p_symbol))}║{Colors.END}")
        print(f"{Colors.BOLD}{Colors.WHITE}║   {p_color}{p_emoji} {p_side} ({p_action}){Colors.WHITE} stratejisi{' '*50}║{Colors.END}")
        print(f"{Colors.BOLD}{Colors.WHITE}║   • {Colors.CYAN}{entry_time.strftime('%H:%M:%S')}{Colors.WHITE}'de pozisyon aç{' '*46}║{Colors.END}")
        print(f"{Colors.BOLD}{Colors.WHITE}║   • {Colors.BLUE}{funding_time.strftime('%H:%M:%S')}{Colors.WHITE}'de fonlama ödemesi al{' '*40}║{Colors.END}")
        print(f"{Colors.BOLD}{Colors.WHITE}║   • {Colors.MAGENTA}{exit_time.strftime('%H:%M:%S')}{Colors.WHITE}'de pozisyonu kapat{' '*46}║{Colors.END}")
        if i < 3:
            print(f"{Colors.BOLD}{Colors.BLUE}║{Colors.CYAN}{'-'*83}{Colors.BLUE}║{Colors.END}")
    
    print(f"{Colors.BOLD}{Colors.BLUE}{'╚' + '═'*85 + '╝'}{Colors.END}")
    
    # Genel strateji özeti
    print(f"\n{Colors.BOLD}{Colors.MAGENTA}💡 ÖZET: Fonlama saatinden 2 dk önce gir, 1 dk sonra çık!{Colors.END}")
    print(f"{Colors.BOLD}{Colors.MAGENTA}🎯 SİMÜLASYON TAMAMLANDI! Başarılar dileriz! 🎯{Colors.END}\n")

# === SANAL TİCARET FONKSİYONLARI ===
def show_portfolio_status():
    """Sadece açık pozisyonları göster - Basit format"""
    positions = portfolio.get_current_positions()
    
    if not positions:
        print(f"\n{Colors.BOLD}{Colors.YELLOW}📭 Açık pozisyon bulunmuyor{Colors.END}")
        return
    
    print(f"\n{Colors.BOLD}{Colors.RED}{'╔' + '═'*92 + '╗'}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.RED}║{' '*36}🚨 AÇIK POZİSYONLAR 🚨{' '*35}║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.RED}{'╠' + '═'*92 + '╣'}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.WHITE}║ ID │ YÖN   │ PAR.TE      │ KALD. │ GİRİŞ    │ ŞUAN     │ P&L      ║{Colors.END}")
    print(f"{Colors.BOLD}{Colors.RED}{'╠' + '═'*92 + '╣'}{Colors.END}")
    
    for pos in positions:
        side_color = Colors.GREEN if pos["side"] == "LONG" else Colors.RED
        
        # Güncel P&L hesaplama
        current_pnl = pos.get('current_pnl', 0)
        funding_collected = pos.get('funding_collected', 0)
        total_pnl = current_pnl + funding_collected
        pnl_color = Colors.GREEN if total_pnl >= 0 else Colors.RED
        
        # Güncel fiyat
        current_price = pos.get('current_price', pos['entry_price'])
        
        # Parite adını kısalt
        symbol_short = pos['symbol'][:10] + '..' if len(pos['symbol']) > 10 else pos['symbol']
        
        # Kaldıraç bilgisi
        leverage = pos.get('leverage', 1)
        leverage_color = Colors.CYAN if leverage == 1 else Colors.YELLOW if leverage <= 3 else Colors.RED
        
        print(f"{Colors.BOLD}{Colors.RED}║ {pos['id']:2d} │ {side_color}{pos['side']:<5}{Colors.RED} │ "
              f"{Colors.CYAN}{symbol_short:<11}{Colors.RED} │ "
              f"{leverage_color}{leverage:>4d}x{Colors.RED} │ "
              f"{Colors.WHITE}${pos['entry_price']:>7.4f}{Colors.RED} │ "
              f"{Colors.WHITE}${current_price:>7.4f}{Colors.RED} │ "
              f"{pnl_color}{total_pnl:>+7.2f}{Colors.RED} ║{Colors.END}")
    
    print(f"{Colors.BOLD}{Colors.RED}{'╚' + '═'*92 + '╝'}{Colors.END}")

def virtual_trade_menu(top_pairs):
    """Sanal ticaret menüsü"""
    while True:
        print(f"\n{Colors.BOLD}{Colors.BLUE}{'╔' + '═'*60 + '╗'}{Colors.END}")
        print(f"{Colors.BOLD}{Colors.BLUE}║{' '*20}🎮 SANAL TİCARET MENÜSÜ{' '*19}║{Colors.END}")
        print(f"{Colors.BOLD}{Colors.BLUE}{'╠' + '═'*60 + '╣'}{Colors.END}")
        print(f"{Colors.BOLD}{Colors.WHITE}║ 1. 💰 Portföy Durumu                               ║{Colors.END}")
        print(f"{Colors.BOLD}{Colors.WHITE}║ 2. 📈 Pozisyon Aç                                 ║{Colors.END}")
        print(f"{Colors.BOLD}{Colors.WHITE}║ 3. 📉 Pozisyon Kapat                              ║{Colors.END}")
        print(f"{Colors.BOLD}{Colors.WHITE}║ 4. 💸 Fonlama Ödemesi Topla                       ║{Colors.END}")
        print(f"{Colors.BOLD}{Colors.WHITE}║ 5. 📊 İşlem Geçmişi                               ║{Colors.END}")
        print(f"{Colors.BOLD}{Colors.WHITE}║ 6. 🔄 Ana Menüye Dön                              ║{Colors.END}")
        print(f"{Colors.BOLD}{Colors.WHITE}║ 0. 🚪 Çıkış                                       ║{Colors.END}")
        print(f"{Colors.BOLD}{Colors.BLUE}{'╚' + '═'*60 + '╝'}{Colors.END}")
        
        try:
            choice = input(f"\n{Colors.BOLD}{Colors.YELLOW}Seçiminizi yapın (0-6): {Colors.END}").strip()
            
            if choice == "1":
                show_portfolio_status()
            elif choice == "2":
                open_virtual_position(top_pairs)
            elif choice == "3":
                close_virtual_position()
            elif choice == "4":
                collect_funding_payment()
            elif choice == "5":
                show_trade_history()
            elif choice == "6":
                return False  # Ana menüye dön
            elif choice == "0":
                return True  # Programdan çık
            else:
                print(f"{Colors.RED}❌ Geçersiz seçim! Lütfen 0-6 arasında bir sayı girin.{Colors.END}")
                
        except KeyboardInterrupt:
            print(f"\n{Colors.BLUE}👋 Ana menüye dönülüyor...{Colors.END}")
            return False

def open_virtual_position(top_pairs):
    """Sanal pozisyon aç"""
    print(f"\n{Colors.BOLD}{Colors.GREEN}📈 YENİ POZİSYON AÇ{Colors.END}")
    
    # Mevcut fırsatları göster
    print(f"\n{Colors.BOLD}{Colors.CYAN}En İyi Fırsatlar:{Colors.END}")
    for i, pair in enumerate(top_pairs[:5], 1):
        rate = pair['funding_rate']
        side = "LONG" if rate < 0 else "SHORT"
        side_color = Colors.GREEN if rate < 0 else Colors.RED
        print(f"{i}. {Colors.CYAN}{pair['symbol']}{Colors.END} - "
              f"{rate*100:+.3f}% - {side_color}{side} ÖNERİLİR{Colors.END} - "
              f"${pair['mark_price']:.4f}")
    
    try:
        # Parite seç
        choice = input(f"\n{Colors.YELLOW}Hangi pariteyi seçmek istiyorsunız? (1-5 veya manuel): {Colors.END}").strip()
        
        if choice.isdigit() and 1 <= int(choice) <= 5:
            selected_pair = top_pairs[int(choice)-1]
            symbol = selected_pair['symbol']
            price = selected_pair['mark_price']
            funding_rate = selected_pair['funding_rate']
            side = "LONG" if funding_rate < 0 else "SHORT"  # Otomatik önerilen yön
        else:
            # Manuel giriş
            symbol = input(f"{Colors.YELLOW}Parite sembolü (örn: BTCUSDT): {Colors.END}").strip().upper()
            price = float(input(f"{Colors.YELLOW}Güncel fiyat: ${Colors.END}"))
            funding_rate = float(input(f"{Colors.YELLOW}Fonlama oranı (% olarak, örn: -0.5): {Colors.END}")) / 100
            side = "LONG" if funding_rate < 0 else "SHORT"  # Otomatik önerilen yön
        
        # Otomatik yön seçimi bildirimi
        side_color = Colors.GREEN if side == "LONG" else Colors.RED
        print(f"\n{Colors.BOLD}🎯 Otomatik seçilen yön: {side_color}{side}{Colors.END} (Fonlama oranına göre)")
        
        # Kaldıraç seçimi
        print(f"\n{Colors.BOLD}{Colors.MAGENTA}⚖️ KALDIRAÇ SEÇİMİ{Colors.END}")
        print(f"{Colors.CYAN}1x = Kaldıraçsız (Güvenli){Colors.END}")
        print(f"{Colors.YELLOW}2x = 2x Kaldıraç (Orta risk){Colors.END}")
        print(f"{Colors.YELLOW}3x = 3x Kaldıraç (Orta risk){Colors.END}")
        print(f"{Colors.RED}5x = 5x Kaldıraç (Yüksek risk){Colors.END}")
        print(f"{Colors.RED}10x = 10x Kaldıraç (Çok yüksek risk){Colors.END}")
        
        leverage_input = input(f"{Colors.YELLOW}Kaldıraç seçin (1-10x, default: 1x): {Colors.END}").strip()
        
        if leverage_input == "":
            leverage = 1  # Default 1x
        else:
            leverage = int(leverage_input)
            leverage = max(1, min(leverage, 10))  # 1-10 arasında sınırla
        
        leverage_color = Colors.CYAN if leverage == 1 else Colors.YELLOW if leverage <= 3 else Colors.RED
        print(f"{Colors.BOLD}⚖️ Seçilen kaldıraç: {leverage_color}{leverage}x{Colors.END}")
        
        # Yatırım miktarı - Kaldıraçlı pozisyon değeri
        max_position = portfolio.balance * leverage * 0.8  # Kaldıraçla hesaplanan max pozisyon
        amount_input = input(f"{Colors.YELLOW}Pozisyon büyüklüğü (default: $100, maks: ${max_position:.2f}): ${Colors.END}").strip()
        
        if amount_input == "":
            amount = 100.0  # Default 100 USDT pozisyon
        else:
            amount = float(amount_input)
        
        # Margin kontrolü
        required_margin = amount / leverage
        if required_margin > portfolio.balance:
            print(f"{Colors.RED}❌ Yetersiz bakiye!{Colors.END}")
            print(f"{Colors.YELLOW}Gerekli margin: ${required_margin:.2f} USDT{Colors.END}")
            print(f"{Colors.YELLOW}Mevcut bakiye: ${portfolio.balance:.2f} USDT{Colors.END}")
            return
        
        # Pozisyonu aç
        position_id = portfolio.open_position(symbol, side, amount, price, funding_rate, leverage)
        
        print(f"\n{Colors.GREEN}✅ Pozisyon başarıyla açıldı!{Colors.END}")
        print(f"{Colors.BOLD}Pozisyon ID: #{position_id}{Colors.END}")
        print(f"{Colors.BOLD}Parite: {Colors.CYAN}{symbol}{Colors.END}")
        print(f"{Colors.BOLD}Yön: {side_color}{side}{Colors.END}")
        print(f"{Colors.BOLD}Pozisyon Büyüklüğü: {Colors.YELLOW}${amount:.2f}{Colors.END}")
        print(f"{Colors.BOLD}Kaldıraç: {leverage_color}{leverage}x{Colors.END}")
        print(f"{Colors.BOLD}Kullanılan Margin: {Colors.YELLOW}${required_margin:.2f}{Colors.END}")
        print(f"{Colors.BOLD}Giriş Fiyatı: {Colors.CYAN}${price:.4f}{Colors.END}")
        print(f"{Colors.BOLD}Fonlama Oranı: {Colors.GREEN if funding_rate < 0 else Colors.RED}{funding_rate*100:+.4f}%{Colors.END}")
        print(f"{Colors.BOLD}Kalan Bakiye: {Colors.GREEN}${portfolio.balance:.2f}{Colors.END}")
        
    except ValueError:
        print(f"{Colors.RED}❌ Geçersiz veri girişi!{Colors.END}")
    except Exception as e:
        print(f"{Colors.RED}❌ Hata: {e}{Colors.END}")

def close_virtual_position():
    """Sanal pozisyon kapat - Otomatik çıkış fiyatı"""
    positions = portfolio.get_current_positions()
    
    if not positions:
        print(f"{Colors.YELLOW}📭 Açık pozisyon bulunmuyor.{Colors.END}")
        return
    
    print(f"\n{Colors.BOLD}{Colors.RED}📉 POZİSYON KAPAT{Colors.END}")
    
    # Açık pozisyonları güncel P&L ile listele
    for pos in positions:
        side_color = Colors.GREEN if pos["side"] == "LONG" else Colors.RED
        current_price = pos.get('current_price', pos['entry_price'])
        current_pnl = pos.get('current_pnl', 0)
        total_pnl = current_pnl + pos.get('funding_collected', 0)
        pnl_color = Colors.GREEN if total_pnl >= 0 else Colors.RED
        
        print(f"{Colors.BOLD}#{pos['id']}: {side_color}{pos['side']}{Colors.END} "
              f"{Colors.CYAN}{pos['symbol']}{Colors.END} - "
              f"${pos['amount']:.2f} - "
              f"Entry: ${pos['entry_price']:.4f} → Current: ${current_price:.4f} - "
              f"P&L: {pnl_color}{total_pnl:+.2f}{Colors.END}")
    
    try:
        position_id = int(input(f"\n{Colors.YELLOW}Kapatmak istediğiniz pozisyon ID: {Colors.END}"))
        
        # Seçilen pozisyonu bul ve güncel fiyatını kullan
        selected_pos = None
        for pos in positions:
            if pos['id'] == position_id:
                selected_pos = pos
                break
        
        if not selected_pos:
            print(f"{Colors.RED}❌ Pozisyon bulunamadı!{Colors.END}")
            return
        
        # Güncel fiyatı otomatik çıkış fiyatı olarak kullan
        exit_price = selected_pos.get('current_price', selected_pos['entry_price'])
        
        print(f"\n{Colors.CYAN}🎯 Otomatik çıkış fiyatı: ${exit_price:.4f}{Colors.END}")
        
        pnl = portfolio.close_position(position_id, exit_price)
        
        if pnl is not None:
            pnl_color = Colors.GREEN if pnl >= 0 else Colors.RED
            print(f"\n{Colors.GREEN}✅ Pozisyon başarıyla kapatıldı!{Colors.END}")
            print(f"{Colors.BOLD}Pozisyon ID: #{position_id}{Colors.END}")
            print(f"{Colors.BOLD}Parite: {Colors.CYAN}{selected_pos['symbol']}{Colors.END}")
            print(f"{Colors.BOLD}Giriş Fiyatı: {Colors.CYAN}${selected_pos['entry_price']:.4f}{Colors.END}")
            print(f"{Colors.BOLD}Çıkış Fiyatı: {Colors.CYAN}${exit_price:.4f}{Colors.END}")
            print(f"{Colors.BOLD}Toplam P&L: {pnl_color}{pnl:+.2f} USDT{Colors.END}")
        else:
            print(f"{Colors.RED}❌ Pozisyon bulunamadı!{Colors.END}")
            
    except ValueError:
        print(f"{Colors.RED}❌ Geçersiz veri girişi!{Colors.END}")
    except Exception as e:
        print(f"{Colors.RED}❌ Hata: {e}{Colors.END}")

def collect_funding_payment():
    """Fonlama ödemesi topla - Basitleştirilmiş"""
    positions = portfolio.get_current_positions()
    
    if not positions:
        print(f"{Colors.YELLOW}📭 Açık pozisyon bulunmuyor.{Colors.END}")
        return
    
    print(f"\n{Colors.BOLD}{Colors.GREEN}💸 FONLAMA ÖDEMESİ TOPLA{Colors.END}")
    print(f"{Colors.CYAN}💡 Bu fonksiyonla her 8 saatte bir pozisyonlarınız için fonlama ödemesi toplayabilirsiniz.{Colors.END}")
    print(f"{Colors.CYAN}💡 Pozisyon yönü ile fonlama oranı uyumluysa ödeme alırsınız!{Colors.END}")
    
    for pos in positions:
        side_color = Colors.GREEN if pos["side"] == "LONG" else Colors.RED
        funding_rate = pos['funding_rate']
        
        # Ödeme alacak mı kontrol et
        will_receive = (pos["side"] == "LONG" and funding_rate < 0) or (pos["side"] == "SHORT" and funding_rate > 0)
        payment_status = f"{Colors.GREEN}✅ ÖDEME ALIR" if will_receive else f"{Colors.RED}❌ ÖDEME VERIR"
        
        # Tahmini ödeme miktarı
        estimated_payment = abs(funding_rate * pos['amount']) if will_receive else 0
        
        print(f"{Colors.BOLD}#{pos['id']}: {side_color}{pos['side']}{Colors.END} "
              f"{Colors.CYAN}{pos['symbol']}{Colors.END} - "
              f"Rate: {funding_rate*100:+.4f}% - {payment_status}")
        if will_receive:
            print(f"     Tahmini ödeme: {Colors.GREEN}${estimated_payment:.4f} USDT{Colors.END}")
    
    try:
        position_id = int(input(f"\n{Colors.YELLOW}Hangi pozisyon için fonlama toplamak istiyorsuniz? ID: {Colors.END}"))
        
        # Seçilen pozisyonu bul
        selected_pos = None
        for pos in positions:
            if pos['id'] == position_id:
                selected_pos = pos
                break
        
        if not selected_pos:
            print(f"{Colors.RED}❌ Pozisyon bulunamadı!{Colors.END}")
            return
        
        # Otomatik ödeme hesaplama
        auto_payment = abs(selected_pos['funding_rate'] * selected_pos['amount'])
        funding_input = input(f"{Colors.YELLOW}Fonlama miktarı (default: ${auto_payment:.4f}): ${Colors.END}").strip()
        
        if funding_input == "":
            funding_amount = auto_payment
        else:
            funding_amount = float(funding_input)
        
        if portfolio.collect_funding(position_id, funding_amount):
            print(f"\n{Colors.GREEN}✅ Fonlama ödemesi başarıyla toplandı!{Colors.END}")
            print(f"{Colors.BOLD}Miktar: ${funding_amount:.4f} USDT{Colors.END}")
            print(f"{Colors.BOLD}Toplam fonlama: ${selected_pos.get('funding_collected', 0) + funding_amount:.4f} USDT{Colors.END}")
        else:
            print(f"{Colors.RED}❌ Pozisyon bulunamadı!{Colors.END}")
            
    except ValueError:
        print(f"{Colors.RED}❌ Geçersiz veri girişi!{Colors.END}")
    except Exception as e:
        print(f"{Colors.RED}❌ Hata: {e}{Colors.END}")

def show_trade_history():
    """İşlem geçmişini göster"""
    print(f"\n{Colors.BOLD}{Colors.MAGENTA}📊 İŞLEM GEÇMİŞİ KONTROLÜ{Colors.END}")
    
    # Portföy verilerini yeniden yükle
    portfolio.load_portfolio()
    history = portfolio.trade_history
    
    print(f"{Colors.CYAN}Portföy dosyasından {len(history)} işlem yüklendi{Colors.END}")
    
    if not history:
        print(f"{Colors.YELLOW}📭 Henüz tamamlanmış işlem bulunmuyor.{Colors.END}")
        print(f"{Colors.CYAN}💡 Pozisyon açıp kapattıktan sonra işlemler burada görünecek.{Colors.END}")
        return
    
    print(f"\n{Colors.BOLD}{Colors.MAGENTA}📊 İŞLEM GEÇMİŞİ{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}{'='*80}{Colors.END}")
    
    for trade in history[-10:]:  # Son 10 işlemi göster
        pnl_color = Colors.GREEN if trade["total_pnl"] >= 0 else Colors.RED
        side_color = Colors.GREEN if trade["side"] == "LONG" else Colors.RED
        
        entry_time = datetime.fromisoformat(trade["entry_time"]).strftime("%m/%d %H:%M")
        exit_time = datetime.fromisoformat(trade["exit_time"]).strftime("%m/%d %H:%M")
        
        print(f"{Colors.BOLD}#{trade['id']} {side_color}{trade['side']:<5}{Colors.END} "
              f"{Colors.CYAN}{trade['symbol']:<12}{Colors.END} "
              f"${trade['amount']:>8.2f} "
              f"${trade['entry_price']:>8.4f}→${trade['exit_price']:>8.4f} "
              f"{pnl_color}{trade['total_pnl']:>+8.2f}{Colors.END} "
              f"{entry_time}→{exit_time}")
    
    # Özet istatistikler
    total_pnl = sum(trade["total_pnl"] for trade in history)
    wins = sum(1 for trade in history if trade["total_pnl"] > 0)
    win_rate = (wins / len(history)) * 100 if history else 0
    
    print(f"{Colors.BOLD}{Colors.CYAN}{'='*80}{Colors.END}")
    print(f"{Colors.BOLD}Toplam P&L: {Colors.GREEN if total_pnl >= 0 else Colors.RED}{total_pnl:+.2f} USDT{Colors.END}")
    print(f"{Colors.BOLD}Kazanma Oranı: {Colors.GREEN}{win_rate:.1f}%{Colors.END} ({wins}/{len(history)})")

def update_positions_with_current_prices(top_pairs):
    """Açık pozisyonları güncel fiyatlarla güncelle ve P&L hesapla"""
    positions = portfolio.get_current_positions()
    
    if not positions:
        return
    
    print(f"\n{Colors.BOLD}{Colors.CYAN}🔄 Pozisyonlar güncel fiyatlarla güncelleniyor...{Colors.END}")
    
    # Fiyat haritası oluştur
    price_map = {pair['symbol']: pair['mark_price'] for pair in top_pairs}
    
    updated_positions = []
    for pos in positions:
        if pos['symbol'] in price_map:
            current_price = price_map[pos['symbol']]
            
            # Kaldıraçlı güncel PnL hesapla
            leverage = pos.get("leverage", 1)
            position_value = pos["amount"]  # Kaldıraçlı pozisyon değeri
            
            if pos["side"] == "LONG":
                current_pnl = (current_price - pos["entry_price"]) / pos["entry_price"] * position_value
            else:  # SHORT
                current_pnl = (pos["entry_price"] - current_price) / pos["entry_price"] * position_value
            
            # Pozisyona güncel bilgileri ekle
            pos['current_price'] = current_price
            pos['current_pnl'] = current_pnl
            total_pnl = current_pnl + pos.get("funding_collected", 0)
            
            pnl_color = Colors.GREEN if total_pnl >= 0 else Colors.RED
            side_color = Colors.GREEN if pos["side"] == "LONG" else Colors.RED
            leverage_color = Colors.CYAN if leverage == 1 else Colors.YELLOW if leverage <= 3 else Colors.RED
            
            print(f"{Colors.BOLD}#{pos['id']} {side_color}{pos['side']}{Colors.END} "
                  f"{Colors.CYAN}{pos['symbol']}{Colors.END} "
                  f"{leverage_color}{leverage}x{Colors.END} "
                  f"${pos['entry_price']:.4f}→${current_price:.4f} "
                  f"P&L: {pnl_color}{total_pnl:+.2f}{Colors.END} USDT")
        else:
            # Fiyat bulunamadıysa eski bilgiyi koru
            pos['current_pnl'] = pos.get('current_pnl', 0)
        
        updated_positions.append(pos)
    
    # Güncellenmiş pozisyonları portföye kaydet
    portfolio.positions = updated_positions
    portfolio.save_portfolio()


if __name__ == "__main__":
    # Renkli başlangıç
    print(f"\n{Colors.BOLD}{Colors.CYAN}{'='*80}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}           🚀 BINANCE FUNDING FEE SCANNER v2.0 🚀{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}                  Gerçek Veri Modu - Renkli Sürüm{Colors.END}")
    print(f"{Colors.BOLD}{Colors.CYAN}{'='*80}{Colors.END}")
    
    logger.info("*** Binance Funding Fee Scanner - Gerçek Veri Modu Başlatılıyor...")
    
    # API bağlantısını test et
    if not test_connection():
        print(f"{Colors.RED}{Colors.BOLD}❌ HATA: Binance API'ye bağlanılamadı!{Colors.END}")
        logger.error("HATA: Program sonlandırılıyor - Binance API'ye bağlanılamadı.")
        exit(1)
    
    try:
        print(f"{Colors.GREEN}{Colors.BOLD}✅ BAŞARILI: API bağlantısı kuruldu!{Colors.END}")
        logger.info("BAŞARILI: API bağlantısı kuruldu! Gerçek Binance verilerini kullanıyor.")
        
        while True:
            # Ana fonksiyonu çalıştır
            best_opp = find_best_funding_rate_opportunity()
            
            # Açık pozisyonları güncel fiyatlarla güncelle
            if best_opp:
                update_positions_with_current_prices(best_opp.get('top_pairs', []))
            
            # Eğer belirtilen eşikten daha iyi bir fırsat varsa detaylı simülasyonu çalıştır
            if best_opp and abs(best_opp['funding_rate']) > FUNDING_RATE_THRESHOLD:
                simulate_trade(best_opp, best_opp.get('top_pairs'))
            else:
                if best_opp:
                    print(f"{Colors.YELLOW}ℹ️  En iyi fırsat {best_opp['funding_rate']*100:.4f}% - "
                          f"belirlenen eşikten ({FUNDING_RATE_THRESHOLD*100:.4f}%) düşük.{Colors.END}")
                    print(f"{Colors.CYAN}💡 İPUCU: Eşiği düşürmek için FUNDING_RATE_THRESHOLD değerini değiştirin.{Colors.END}")
                else:
                    print(f"{Colors.RED}⚠️  UYARI: Hiçbir fırsat bulunamadı.{Colors.END}")
            
            # Ana menü
            print(f"\n{Colors.BOLD}{Colors.MAGENTA}{'╔' + '═'*60 + '╗'}{Colors.END}")
            print(f"{Colors.BOLD}{Colors.MAGENTA}║{' '*22}🎮 ANA MENÜ 🎮{' '*23}║{Colors.END}")
            print(f"{Colors.BOLD}{Colors.MAGENTA}{'╠' + '═'*60 + '╣'}{Colors.END}")
            print(f"{Colors.BOLD}{Colors.WHITE}║ 1. 🔄 Verileri Yenile ve Fırsatları Göster        ║{Colors.END}")
            print(f"{Colors.BOLD}{Colors.WHITE}║ 2. 🎮 Sanal Ticaret Menüsü                        ║{Colors.END}")
            print(f"{Colors.BOLD}{Colors.WHITE}║ 3. 💼 Portföy Durumunu Göster                     ║{Colors.END}")
            print(f"{Colors.BOLD}{Colors.WHITE}║ 0. 🚪 Çıkış                                       ║{Colors.END}")
            print(f"{Colors.BOLD}{Colors.MAGENTA}{'╚' + '═'*60 + '╝'}{Colors.END}")
            
            try:
                choice = input(f"\n{Colors.BOLD}{Colors.YELLOW}Seçiminizi yapın (0-3): {Colors.END}").strip()
                
                if choice == "1":
                    print(f"{Colors.CYAN}🔄 Veriler yenileniyor...{Colors.END}")
                    continue  # Döngüyü tekrar başlat
                elif choice == "2":
                    # Sanal ticaret menüsüne geç
                    if best_opp:
                        should_exit = virtual_trade_menu(best_opp.get('top_pairs', []))
                        if should_exit:
                            break
                    else:
                        print(f"{Colors.RED}❌ Önce veri analizi tamamlanmalı!{Colors.END}")
                elif choice == "3":
                    # Sadece portföy durumunu göster
                    show_portfolio_status()
                elif choice == "0":
                    break
                else:
                    print(f"{Colors.RED}❌ Geçersiz seçim! Lütfen 0-3 arasında bir sayı girin.{Colors.END}")
                    
            except KeyboardInterrupt:
                print(f"\n{Colors.BLUE}👋 Çıkış yapılıyor...{Colors.END}")
                break
                
    except KeyboardInterrupt:
        print(f"\n{Colors.BLUE}👋 BİTİRİLDİ: Program kullanıcı tarafından durduruldu.{Colors.END}")
        logger.info("\nBİTİRİLDİ: Program kullanıcı tarafından durduruldu.")
    except Exception as e:
        print(f"{Colors.RED}💥 HATA: Program çalışırken beklenmedik hata: {e}{Colors.END}")
        logger.error(f"HATA: Program çalışırken beklenmedik hata: {e}")
    finally:
        print(f"{Colors.MAGENTA}🔚 SONLANDIRILDI: Program tamamlandı.{Colors.END}")
        logger.info("SONLANDIRILDI: Program tamamlandı.")