"""""
Binance Portföy Analiz ve Transfer Takip Aracı
============================================

Bu program Binance hesabınızdaki tüm varlıkları ve işlem geçmişini detaylı bir şekilde analiz eder.

TEMEL ÖZELLİKLER:
----------------
1. Portföy Analizi:
   - Spot ve margin hesaplarındaki tüm coinleri listeler
   - Her coinin miktarını ve USDT/TRY karşılığını gösterir
   - Portföydeki dağılımı yüzdesel olarak hesaplar
   - Toplam portföy değerini USDT ve TRY cinsinden gösterir

2. Kar/Zarar Analizi:
   - Her coin için ortalama alış maliyetini hesaplar
   - Toplam alınan miktarı gösterir
   - Anlık kar/zarar durumunu USDT cinsinden listeler
   - Mevcut spot bakiyeleri gösterir

3. Transfer Geçmişi (Opsiyonel):
   - Son 5 yıllık yatırma/çekme işlemlerini listeler
   - İşlemleri yıllara göre gruplar
   - Her işlemin USDT karşılığını hesaplar
   - En büyük 10 işlemi ayrıca gösterir
   - Yıllık ve genel toplam transfer miktarlarını hesaplar

4. Görselleştirme:
   - Portföy dağılımını pasta grafik olarak gösterir
   - Önemli coinler için özel renkler kullanır (USDT: Yeşil, BTC: Turuncu, PAXG: Altın)

TEKNİK DETAYLAR:
---------------
- Binance API kullanarak gerçek zamanlı veri çeker
- 90 günlük periyotlar halinde transfer geçmişini alır
- Hata yönetimi ile API limitlerini aşmadan çalışır
- Renkli konsol çıktısı ile okunabilirliği artırır
- Pandas ve Matplotlib ile veri analizi ve görselleştirme yapar

KULLANIM:
--------
1. Program çalıştırıldığında:
   - Portföy dağılımını gösterir
   - Genel özeti sunar
   - Kar/zarar durumunu listeler

2. Transfer geçmişi için:
   - "Transfer geçmişini görmek istiyor musunuz? (E/H):" sorusunu sorar
   - E/evet yanıtı ile transfer geçmişini gösterir
   - Diğer yanıtlar ile transfer geçmişini atlar

3. Son olarak:
   - Portföy dağılım grafiğini gösterir
   - Programı sonlandırır

GEREKSİNİMLER:
-------------
- Binance API anahtarları (api_keys.txt dosyasında)
- Python 3.x
- Gerekli kütüphaneler:
  * python-binance
  * pandas
  * matplotlib
  * colorama

NOT: API anahtarlarınızın "Enable Reading" iznine sahip olması gerekir.
"""

import os
from binance.client import Client
import pandas as pd
import matplotlib.pyplot as plt
from colorama import init, Fore, Style
from datetime import datetime, timedelta

# Colorama'yı başlat
init()

def get_api_keys():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    file_path = os.path.join(script_dir, 'api_keys.txt')
    keys = {}
    with open(file_path, 'r') as f:
        for line in f:
            if line.strip() == '':
                continue
            key, value = line.strip().split('=')
            keys[key.strip()] = value.strip()
    return keys['API_KEY'], keys['API_SECRET']

api_key, api_secret = get_api_keys()
client = Client(api_key, api_secret)

# Tüm bakiyeleri çek (spot+margin)
def get_all_balances(client):
    spot = {b['asset']: float(b['free']) + float(b['locked']) for b in client.get_account()['balances']}
    try:
        margin = {b['asset']: float(b['free']) + float(b['locked']) for b in client.get_margin_account()['userAssets']}
    except Exception:
        margin = {}
    all_coins = set(spot.keys()).union(set(margin.keys()))
    rows = []
    for coin in all_coins:
        spot_bal = spot.get(coin, 0)
        margin_bal = margin.get(coin, 0)
        toplam = spot_bal + margin_bal
        rows.append({
            'Coin': coin,
            'Spot': spot_bal,
            'Margin': margin_bal,
            'Toplam': toplam,
        })
    return pd.DataFrame(rows)

df = get_all_balances(client)

# Fiyatlar
tickers = client.get_all_tickers()
prices = {t['symbol']: float(t['price']) for t in tickers}

# TRY kuru (USDTTRY)
usdt_try = prices.get('USDTTRY', None)
def get_coin_usdt_price(coin):
    if coin == 'USDT':
        return 1.0
    elif coin+'USDT' in prices:
        return prices[coin+'USDT']
    elif 'TRY' in coin: # TRY token ise
        return 1.0/usdt_try if usdt_try else 0
    else:
        return 0

df['USDT_Karsiligi'] = df.apply(lambda r: r['Toplam'] * get_coin_usdt_price(r['Coin']), axis=1)
df['TRY_Karsiligi'] = df['USDT_Karsiligi'] * (usdt_try if usdt_try else 0)
df = df[df['Toplam'] > 0]
df = df.sort_values('USDT_Karsiligi', ascending=False).reset_index(drop=True)
total_usdt = df['USDT_Karsiligi'].sum()
df['Portfoy_Yuzdesi'] = (df['USDT_Karsiligi'] / total_usdt * 100).round(2)
df['USDT_Karsiligi'] = df['USDT_Karsiligi'].round(2)
df['TRY_Karsiligi'] = df['TRY_Karsiligi'].round(2)

print("\n=== PORTFÖY DAĞILIMI ===\n")
# Başlıkları yazdır
print(f"{'COIN':6} {'SPOT':>12} {'MARGIN':>12} {'TOPLAM':>12} {'USDT':>12} {'TRY':>12} {'%':>6}")
print("-" * 80)  # Ayırıcı çizgi

for _, row in df.iterrows():
    coin = row['Coin']
    if coin == 'USDT':
        print(f"{Fore.GREEN}{coin:6} {row['Spot']:12.8f} {row['Margin']:12.8f} {row['Toplam']:12.8f} {row['USDT_Karsiligi']:12.2f} {row['TRY_Karsiligi']:12.2f} {row['Portfoy_Yuzdesi']:6.2f}%{Style.RESET_ALL}")
    elif coin == 'BTC':
        print(f"{Fore.CYAN}{coin:6} {row['Spot']:12.8f} {row['Margin']:12.8f} {row['Toplam']:12.8f} {row['USDT_Karsiligi']:12.2f} {row['TRY_Karsiligi']:12.2f} {row['Portfoy_Yuzdesi']:6.2f}%{Style.RESET_ALL}")
    elif coin == 'PAXG':
        print(f"{Fore.LIGHTYELLOW_EX}{coin:6} {row['Spot']:12.8f} {row['Margin']:12.8f} {row['Toplam']:12.8f} {row['USDT_Karsiligi']:12.2f} {row['TRY_Karsiligi']:12.2f} {row['Portfoy_Yuzdesi']:6.2f}%{Style.RESET_ALL}")
    else:
        print(f"{coin:6} {row['Spot']:12.8f} {row['Margin']:12.8f} {row['Toplam']:12.8f} {row['USDT_Karsiligi']:12.2f} {row['TRY_Karsiligi']:12.2f} {row['Portfoy_Yuzdesi']:6.2f}%")

print("-" * 80)  # Alt çizgi

print("\n=== PORTFÖY GENEL ÖZETİ ===\n")
print(f"Toplam USDT Değeri: {total_usdt:,.2f} USDT")
if usdt_try:
    print(f"Toplam TRY Değeri: {total_usdt*usdt_try:,.2f} TRY (1 USDT = {usdt_try:.2f} TRY)")

# Detaylı işlem analizi fonksiyonu
def analyze_coin_trades(client, coin):
    """Bir coin için detaylı işlem analizi yapar"""
    symbol = f"{coin}USDT"
    all_trades = []
    all_orders = []
    
    try:
        # Tüm trade işlemlerini al (sayfalama ile)
        from_id = 0
        while True:
            trades = client.get_my_trades(symbol=symbol, limit=1000, fromId=from_id)
            if not trades:
                break
            all_trades.extend(trades)
            if len(trades) < 1000:
                break
            from_id = trades[-1]['id'] + 1
    except Exception as e:
        pass  # Trade geçmişi sessizce atla
    
    try:
        # Spot order geçmişini de al (son 30 gün, 7 günlük parçalar halinde)
        end_time = int(datetime.now().timestamp() * 1000)
        total_days = 30  # 90 yerine 30 gün
        
        # 7 günlük parçalar halinde al (daha hızlı)
        for day_offset in range(0, total_days, 7):
            current_end = end_time - (day_offset * 24 * 60 * 60 * 1000)
            current_start = current_end - (7 * 24 * 60 * 60 * 1000)  # 7 gün öncesi
            
            try:
                orders = client.get_all_orders(symbol=symbol, startTime=current_start, endTime=current_end, limit=500)
                # Sadece executed olan order'ları al
                executed_orders = [order for order in orders if order['status'] == 'FILLED']
                all_orders.extend(executed_orders)
                
                # Progress göstergesi (sessiz)
                if len(executed_orders) > 0:
                    pass  # Sessiz çalış
                    
            except Exception as daily_e:
                # Bu hafta için hata, devam et
                continue
                
    except Exception as e:
        pass  # Sessizce devam et
    
    # Eğer hiç işlem yoksa
    if not all_trades and not all_orders:
        return None, None, None, None, []
    
    # Tüm işlemleri birleştir ve tarihe göre sırala
    combined_transactions = []
    
    # Trade'leri ekle
    for trade in all_trades:
        combined_transactions.append({
            'time': int(trade['time']),
            'qty': float(trade['qty']),
            'price': float(trade['price']),
            'isBuyer': trade['isBuyer'],
            'type': 'TRADE'
        })
    
    # Order'ları ekle (eğer trade'de yoksa)
    trade_times = {int(trade['time']) for trade in all_trades}
    for order in all_orders:
        order_time = int(order['time'])
        if order_time not in trade_times:  # Duplicate kontrolü
            combined_transactions.append({
                'time': order_time,
                'qty': float(order['executedQty']),
                'price': float(order['cummulativeQuoteQty']) / float(order['executedQty']) if float(order['executedQty']) > 0 else 0,
                'isBuyer': order['side'] == 'BUY',
                'type': 'ORDER'
            })
    
    # Tarihe göre sırala
    combined_transactions.sort(key=lambda x: x['time'])
    
    # FIFO mantığıyla hesaplama
    inventory = []  # (miktar, fiyat, tarih) tuples
    total_buy_cost = 0
    total_buy_qty = 0
    total_sell_revenue = 0
    total_sell_qty = 0
    realized_pnl = 0
    
    buy_history = []
    sell_history = []
    
    for transaction in combined_transactions:
        qty = transaction['qty']
        price = transaction['price']
        time_ms = transaction['time']
        tarih = datetime.fromtimestamp(time_ms / 1000)
        trans_type = transaction['type']
        
        if transaction['isBuyer']:  # Alış
            inventory.append((qty, price, tarih))
            total_buy_cost += qty * price
            total_buy_qty += qty
            buy_history.append({
                'tarih': tarih,
                'miktar': qty,
                'fiyat': price,
                'toplam': qty * price,
                'tip': trans_type
            })
        else:  # Satış
            total_sell_revenue += qty * price
            total_sell_qty += qty
            
            # FIFO ile maliyet hesapla
            remaining_to_sell = qty
            trade_pnl = 0
            
            while remaining_to_sell > 0 and inventory:
                inv_qty, inv_price, inv_date = inventory[0]
                
                if inv_qty <= remaining_to_sell:
                    # Tüm pozisyonu sat
                    trade_pnl += inv_qty * (price - inv_price)
                    remaining_to_sell -= inv_qty
                    inventory.pop(0)
                else:
                    # Kısmi satış
                    trade_pnl += remaining_to_sell * (price - inv_price)
                    inventory[0] = (inv_qty - remaining_to_sell, inv_price, inv_date)
                    remaining_to_sell = 0
            
            realized_pnl += trade_pnl
            sell_history.append({
                'tarih': tarih,
                'miktar': qty,
                'fiyat': price,
                'toplam': qty * price,
                'kar_zarar': trade_pnl,
                'tip': trans_type
            })
    
    # Kalan pozisyon için ortalama maliyet
    if inventory:
        weighted_avg_cost = sum(qty * price for qty, price, _ in inventory) / sum(qty for qty, _, _ in inventory)
        remaining_qty = sum(qty for qty, _, _ in inventory)
    else:
        weighted_avg_cost = 0
        remaining_qty = 0
    
    return (weighted_avg_cost, remaining_qty, realized_pnl, 
            total_buy_qty - total_sell_qty, 
            {'buys': buy_history, 'sells': sell_history})

# Cüzdan arası transfer analizi fonksiyonu
def get_internal_transfers(client, coin='PAXG'):
    """Cüzdan arası transferleri analiz eder"""
    transfers = []
    
    try:
        # Spot-Margin transfer geçmişini al (son 60 gün)
        end_time = int(datetime.now().timestamp() * 1000)
        start_time = end_time - (60 * 24 * 60 * 60 * 1000)  # 60 gün önce (180 yerine)
        
        # Cross margin transfer geçmişi
        try:
            margin_transfers = client.get_margin_transfer_history(
                asset=coin,
                startTime=start_time,
                endTime=end_time,
                size=50  # Limit ekle
            )
            
            if margin_transfers and margin_transfers.get('rows'):
                for transfer in margin_transfers['rows'][:20]:  # Sadece son 20 transfer
                    transfers.append({
                        'timestamp': transfer['timestamp'],
                        'asset': transfer['asset'],
                        'amount': float(transfer['amount']),
                        'type': f"SPOT_MARGIN_{transfer['type']}",  # 1=spot->margin, 2=margin->spot
                        'status': transfer['status']
                    })
        except Exception:
            pass
        
        # Universal Transfer'ları atla (çok yavaş)
        # Bu bölümü kaldırıyoruz
            
    except Exception:
        pass  # Sessizce devam et
    
    return transfers

# Spot trade geçmişinden detaylı analiz
print("\n=== DETAYLI TRADE ANALİZİ ===")

# Detaylı analiz için coin seçimi sor
detail_choice = input("\nDetaylı işlem geçmişini görmek istediğiniz coin varsa yazın (Enter ile atla): ").strip().upper()

print(f"\n{'COIN':6} {'ORT.MALİYET':>12} {'KALAN POZ.':>12} {'GERÇEKLEŞENs':>12} {'PAPER P&L':>12} {'SPOT BAK.':>12}")
print("-" * 80)

for idx, row in df.iterrows():
    coin = row['Coin']
    if coin == "USDT":
        continue
    
    # Analiz yap
    avg_cost, remaining_calc, realized_pnl, net_position, trade_history = analyze_coin_trades(client, coin)
    
    if avg_cost is None:
        continue
    
    spot_balance = row['Spot']
    current_price = get_coin_usdt_price(coin)
    
    # Paper P&L (henüz gerçekleşmemiş kar/zarar)
    if spot_balance > 0 and current_price > 0:
        paper_pnl = spot_balance * (current_price - avg_cost)
    else:
        paper_pnl = 0
    
    # Coin rengi
    if coin == 'BTC':
        coin_color = Fore.CYAN
    elif coin == 'PAXG':
        coin_color = Fore.LIGHTYELLOW_EX
    elif coin == 'ETH':
        coin_color = Fore.LIGHTBLUE_EX
    else:
        coin_color = Fore.WHITE
    
    # Gerçekleşen kar/zarar rengi
    if realized_pnl > 0:
        realized_color = Fore.LIGHTGREEN_EX
    elif realized_pnl < 0:
        realized_color = Fore.LIGHTRED_EX
    else:
        realized_color = Fore.WHITE
        
    # Paper kar/zarar rengi
    if paper_pnl > 0:
        paper_color = Fore.GREEN
    elif paper_pnl < 0:
        paper_color = Fore.RED
    else:
        paper_color = Fore.WHITE
    
    print(f"{coin_color}{coin:6}{Style.RESET_ALL} "
          f"{avg_cost:12.2f} {remaining_calc:12.8f} "
          f"{realized_color}{realized_pnl:12.2f}{Style.RESET_ALL} "
          f"{paper_color}{paper_pnl:12.2f}{Style.RESET_ALL} "
          f"{spot_balance:12.8f}")
    
    # Detaylı işlem geçmişi göster (seçili coin için)
    if coin == detail_choice and trade_history:
        print(f"\n{Fore.YELLOW}=== {coin} DETAYLI İŞLEM GEÇMİŞİ ==={Style.RESET_ALL}")
        
        # Alış işlemleri
        if trade_history['buys']:
            print(f"\n{Fore.GREEN}ALIŞ İŞLEMLERİ:{Style.RESET_ALL}")
            print(f"{'TARİH':20} {'MİKTAR':>12} {'FİYAT':>12} {'TOPLAM USDT':>15} {'TİP':>8}")
            print("-" * 75)
            for buy in trade_history['buys']:
                tip_color = Fore.CYAN if buy.get('tip') == 'ORDER' else Fore.WHITE
                print(f"{buy['tarih'].strftime('%Y-%m-%d %H:%M:%S'):20} "
                      f"{buy['miktar']:12.8f} {buy['fiyat']:12.2f} {buy['toplam']:15.2f} "
                      f"{tip_color}{buy.get('tip', 'TRADE'):>8}{Style.RESET_ALL}")
        
        # Satış işlemleri
        if trade_history['sells']:
            print(f"\n{Fore.RED}SATIŞ İŞLEMLERİ:{Style.RESET_ALL}")
            print(f"{'TARİH':20} {'MİKTAR':>12} {'FİYAT':>12} {'TOPLAM USDT':>15} {'KAR/ZARAR':>12} {'TİP':>8}")
            print("-" * 90)
            for sell in trade_history['sells']:
                kz_color = Fore.GREEN if sell['kar_zarar'] > 0 else Fore.RED
                tip_color = Fore.CYAN if sell.get('tip') == 'ORDER' else Fore.WHITE
                print(f"{sell['tarih'].strftime('%Y-%m-%d %H:%M:%S'):20} "
                      f"{sell['miktar']:12.8f} {sell['fiyat']:12.2f} "
                      f"{sell['toplam']:15.2f} {kz_color}{sell['kar_zarar']:12.2f}{Style.RESET_ALL} "
                      f"{tip_color}{sell.get('tip', 'TRADE'):>8}{Style.RESET_ALL}")
        
        # PAXG için özel analiz - cüzdan arası transferler
        if coin == 'PAXG':
            print(f"\n{Fore.MAGENTA}=== PAXG CÜZDAN ARASI TRANSFERLERİ ==={Style.RESET_ALL}")
            transfers = get_internal_transfers(client, 'PAXG')
            
            if transfers:
                print(f"{'TARİH':20} {'MİKTAR':>12} {'TRANSFER TİPİ':>25} {'DURUM':>10}")
                print("-" * 75)
                
                total_to_margin = 0
                total_from_margin = 0
                
                for transfer in sorted(transfers, key=lambda x: x['timestamp'], reverse=True):
                    tarih = datetime.fromtimestamp(transfer['timestamp'] / 1000)
                    transfer_type = transfer['type']
                    amount = transfer['amount']
                    status = transfer['status']
                    
                    # Transfer yönünü belirle ve topla
                    if 'MAIN_' in transfer_type:  # Spot'tan çıkış
                        if 'MARGIN' in transfer_type:
                            total_to_margin += amount
                            direction_color = Fore.YELLOW
                    elif '_MAIN' in transfer_type:  # Spot'a giriş
                        if 'MARGIN' in transfer_type:
                            total_from_margin += amount
                            direction_color = Fore.CYAN
                    else:
                        direction_color = Fore.WHITE
                    
                    print(f"{tarih.strftime('%Y-%m-%d %H:%M:%S'):20} "
                          f"{direction_color}{amount:12.8f}{Style.RESET_ALL} "
                          f"{transfer_type:>25} {status:>10}")
                
                print(f"\n{Fore.CYAN}TRANSFER ÖZETİ:{Style.RESET_ALL}")
                print(f"Spot → Margin: {total_to_margin:.8f} PAXG")
                print(f"Margin → Spot: {total_from_margin:.8f} PAXG")
                print(f"Net Margin'de: {total_to_margin - total_from_margin:.8f} PAXG")
            else:
                print("Son 1 yıl içinde cüzdan arası transfer bulunamadı.")
                print("Not: Bu durum şu sebeplerden olabilir:")
                print("1. Transferler 1 yıldan eski")
                print("2. API izinleri yetersiz") 
                print("3. Farklı transfer tiplerinin kullanılmış olması")
        
        # Özet
        total_buys = len(trade_history['buys'])
        total_sells = len(trade_history['sells'])
        total_buy_amount = sum(buy['toplam'] for buy in trade_history['buys'])
        total_sell_amount = sum(sell['toplam'] for sell in trade_history['sells'])
        
        print(f"\n{Fore.CYAN}TRADİNG ÖZETİ:{Style.RESET_ALL}")
        print(f"Toplam alış işlemi: {total_buys}")
        print(f"Toplam satış işlemi: {total_sells}")
        print(f"Toplam alış tutarı: {total_buy_amount:.2f} USDT")
        print(f"Toplam satış tutarı: {total_sell_amount:.2f} USDT")
        print(f"Gerçekleşen kar/zarar: {realized_pnl:.2f} USDT")
        print(f"Kağıt üzerinde kar/zarar: {paper_pnl:.2f} USDT")
        print(f"Güncel spot bakiye: {spot_balance:.8f} {coin}")
        print(f"Ortalama maliyet: {avg_cost:.2f} USDT")
        print(f"Güncel fiyat: {current_price:.2f} USDT")
        
        # DCA analizi (PAXG için)
        if coin == 'PAXG' and trade_history['buys']:
            print(f"\n{Fore.LIGHTYELLOW_EX}=== DCA ANALİZİ ==={Style.RESET_ALL}")
            buys = trade_history['buys']
            
            if len(buys) > 1:
                # Haftalık DCA patern analizi
                weekly_buys = {}
                for buy in buys:
                    week = buy['tarih'].strftime('%Y-W%U')  # Yıl-Hafta formatı
                    if week not in weekly_buys:
                        weekly_buys[week] = []
                    weekly_buys[week].append(buy)
                
                print(f"Toplam alış haftası: {len(weekly_buys)}")
                print(f"Haftalık ortalama alış: {len(buys) / len(weekly_buys):.1f} işlem")
                
                # En yakın fiyat aralığı
                prices = [buy['fiyat'] for buy in buys]
                min_price = min(prices)
                max_price = max(prices)
                avg_price = sum(prices) / len(prices)
                
                print(f"En düşük alış: {min_price:.2f} USDT")
                print(f"En yüksek alış: {max_price:.2f} USDT")
                print(f"Ortalama alış: {avg_price:.2f} USDT")
                print(f"Fiyat aralığı: %{((max_price - min_price) / min_price * 100):.1f}")
                
                # Son 10 alış
                print(f"\nSON 10 ALIŞ:")
                for buy in buys[-10:]:
                    print(f"  {buy['tarih'].strftime('%Y-%m-%d')}: {buy['miktar']:.8f} PAXG @ {buy['fiyat']:.2f} USDT")
            else:
                print("DCA analizi için yeterli veri yok (min 2 alış gerekli)")

print("-" * 80)

# Genel özet
print(f"\n{Fore.CYAN}=== GENEL TRADE ÖZETİ ==={Style.RESET_ALL}")
total_realized = 0
total_paper = 0

for idx, row in df.iterrows():
    coin = row['Coin']
    if coin == "USDT":
        continue
    
    avg_cost, remaining_calc, realized_pnl, net_position, _ = analyze_coin_trades(client, coin)
    if avg_cost is None:
        continue
    
    spot_balance = row['Spot']
    current_price = get_coin_usdt_price(coin)
    
    if spot_balance > 0 and current_price > 0:
        paper_pnl = spot_balance * (current_price - avg_cost)
    else:
        paper_pnl = 0
    
    total_realized += realized_pnl if realized_pnl else 0
    total_paper += paper_pnl

print(f"Toplam gerçekleşen kar/zarar: {total_realized:.2f} USDT")
print(f"Toplam kağıt üzerinde kar/zarar: {total_paper:.2f} USDT")
print(f"Genel kar/zarar: {total_realized + total_paper:.2f} USDT")

if usdt_try:
    print(f"Genel kar/zarar (TRY): {(total_realized + total_paper) * usdt_try:.2f} TRY")

# Transfer geçmişini gösterip göstermemeyi sor
transfer_goster = input("\nTransfer geçmişini görmek istiyor musunuz? (E/H): ").strip().lower()
if transfer_goster in ['e', 'evet']:
    # Para transferleri (deposit/withdraw)
    print("\n--- PARA TRANSFERLERİ (Son 5 yıl) ---")

    try:
        # Tüm transferleri saklamak için liste
        all_transfers = []
        
        # 90 günlük periyotlar halinde işlemleri al
        end_time = int(datetime.now().timestamp() * 1000)
        start_time = int((datetime.now() - timedelta(days=365*5)).timestamp() * 1000)
        
        current_end = end_time
        while current_end > start_time:
            current_start = current_end - (90 * 24 * 60 * 60 * 1000)  # 90 gün öncesi
            if current_start < start_time:
                current_start = start_time
                
            print(f"İşlemler alınıyor: {datetime.fromtimestamp(current_start/1000).strftime('%Y-%m-%d')} - {datetime.fromtimestamp(current_end/1000).strftime('%Y-%m-%d')}")
            
            # Deposit işlemleri
            try:
                deposits = client.get_deposit_history(
                    startTime=current_start,
                    endTime=current_end,
                    limit=1000
                )
                for dep in deposits:
                    try:
                        if isinstance(dep['insertTime'], str):
                            tarih = datetime.strptime(dep['insertTime'], '%Y-%m-%d %H:%M:%S')
                        else:
                            tarih = datetime.fromtimestamp(dep['insertTime']/1000)
                        
                        # Durum kodunu anlaşılır hale getir
                        durum = {
                            0: 'Beklemede',
                            1: 'Tamamlandı',
                            6: 'Tamamlandı',
                            7: 'İptal Edildi'
                        }.get(dep['status'], f'Bilinmeyen ({dep["status"]})')
                        
                        all_transfers.append({
                            'tarih': tarih,
                            'islem': 'YATIRMA',
                            'miktar': float(dep['amount']),
                            'coin': dep['coin'],
                            'durum': durum
                        })
                    except Exception as e:
                        continue
            except Exception as e:
                print(f"Deposit işlemleri alınamadı: {e}")

            # Withdraw işlemleri
            try:
                withdraws = client.get_withdraw_history(
                    startTime=current_start,
                    endTime=current_end,
                    limit=1000
                )
                for wd in withdraws:
                    try:
                        if isinstance(wd['applyTime'], str):
                            tarih = datetime.strptime(wd['applyTime'], '%Y-%m-%d %H:%M:%S')
                        else:
                            tarih = datetime.fromtimestamp(wd['applyTime']/1000)
                        
                        # Durum kodunu anlaşılır hale getir
                        durum = {
                            0: 'Beklemede',
                            1: 'Tamamlandı',
                            6: 'Tamamlandı',
                            7: 'İptal Edildi'
                        }.get(wd['status'], f'Bilinmeyen ({wd["status"]})')
                        
                        all_transfers.append({
                            'tarih': tarih,
                            'islem': 'ÇEKME',
                            'miktar': float(wd['amount']),
                            'coin': wd['coin'],
                            'durum': durum
                        })
                    except Exception as e:
                        continue
            except Exception as e:
                print(f"Withdraw işlemleri alınamadı: {e}")

            current_end = current_start - 1  # Bir milisaniye öncesi

        # Tarihe göre sırala (en yeniden en eskiye)
        all_transfers.sort(key=lambda x: x['tarih'], reverse=True)
        
        # Toplam yatırma ve çekme miktarlarını hesapla
        toplam_yatirma = {}
        toplam_cekme = {}
        yillik_yatirma = {}
        yillik_cekme = {}
        
        for transfer in all_transfers:
            coin = transfer['coin']
            miktar = transfer['miktar']
            yil = transfer['tarih'].year
            
            # Yıllık toplamları hesapla
            if yil not in yillik_yatirma:
                yillik_yatirma[yil] = {}
                yillik_cekme[yil] = {}
                
            if transfer['islem'] == 'YATIRMA':
                toplam_yatirma[coin] = toplam_yatirma.get(coin, 0) + miktar
                yillik_yatirma[yil][coin] = yillik_yatirma[yil].get(coin, 0) + miktar
            else:
                toplam_cekme[coin] = toplam_cekme.get(coin, 0) + miktar
                yillik_cekme[yil][coin] = yillik_cekme[yil].get(coin, 0) + miktar
        
        # USDT karşılıklarını hesapla
        def usdt_karsiligi(coin, miktar):
            if coin == 'USDT':
                return miktar
            elif coin == 'USDC':
                return miktar
            elif coin == 'ETH':
                return miktar * prices.get('ETHUSDT', 0)
            elif coin == 'BTC':
                return miktar * prices.get('BTCUSDT', 0)
            elif coin == 'BNB':
                return miktar * prices.get('BNBUSDT', 0)
            elif coin == 'PAXG':
                return miktar * prices.get('PAXGUSDT', 0)
            elif coin == 'RVN':
                return miktar * prices.get('RVNUSDT', 0)
            elif coin == 'LTC':
                return miktar * prices.get('LTCUSDT', 0)
            elif coin == 'DASH':
                return miktar * prices.get('DASHUSDT', 0)
            elif coin == 'BTTC':
                return 0  # BTTC için fiyat bilgisi yok
            return 0
        
        # Özet bilgileri yazdır
        print("\n=== TRANSFER ÖZETİ ===")
        
        # Yıllık özet
        print("\nYILLIK TRANSFER ÖZETİ:")
        for yil in sorted(yillik_yatirma.keys(), reverse=True):
            print(f"\n{yil} YILI:")
            
            # Yatırma özeti
            yatirma_toplam_usdt = 0
            print("  Yatırma:")
            for coin, miktar in sorted(yillik_yatirma[yil].items(), key=lambda x: x[1], reverse=True):
                usdt_deger = usdt_karsiligi(coin, miktar)
                yatirma_toplam_usdt += usdt_deger
                if usdt_deger > 0:
                    print(f"    {coin:8} {miktar:12.8f} (≈ {usdt_deger:10.2f} USDT)")
                else:
                    print(f"    {coin:8} {miktar:12.8f}")
            
            # Çekme özeti
            cekme_toplam_usdt = 0
            print("  Çekme:")
            for coin, miktar in sorted(yillik_cekme[yil].items(), key=lambda x: x[1], reverse=True):
                usdt_deger = usdt_karsiligi(coin, miktar)
                cekme_toplam_usdt += usdt_deger
                if usdt_deger > 0:
                    print(f"    {coin:8} {miktar:12.8f} (≈ {usdt_deger:10.2f} USDT)")
                else:
                    print(f"    {coin:8} {miktar:12.8f}")
            
            net_transfer = yatirma_toplam_usdt - cekme_toplam_usdt
            print(f"  {yil} Yılı Net: {net_transfer:10.2f} USDT")
            if net_transfer > 0:
                print(f"  {yil} Yılı Net (TRY): {net_transfer * usdt_try:10.2f} TRY")
        
        # Genel toplam
        print("\nGENEL TOPLAM:")
        toplam_yatirma_usdt = sum(usdt_karsiligi(coin, miktar) for coin, miktar in toplam_yatirma.items())
        toplam_cekme_usdt = sum(usdt_karsiligi(coin, miktar) for coin, miktar in toplam_cekme.items())
        net_transfer = toplam_yatirma_usdt - toplam_cekme_usdt
        
        print(f"Toplam Yatırma: {toplam_yatirma_usdt:10.2f} USDT")
        print(f"Toplam Çekme:   {toplam_cekme_usdt:10.2f} USDT")
        print(f"Net Transfer:   {net_transfer:10.2f} USDT")
        print(f"Net Transfer:   {net_transfer * usdt_try:10.2f} TRY")
        
        # En büyük işlemler
        print("\nEN BÜYÜK İŞLEMLER:")
        buyuk_islemler = []
        for transfer in all_transfers:
            usdt_deger = usdt_karsiligi(transfer['coin'], transfer['miktar'])
            if usdt_deger > 0:  # Sadece USDT değeri olan işlemleri göster
                buyuk_islemler.append((transfer, usdt_deger))
        
        buyuk_islemler.sort(key=lambda x: x[1], reverse=True)
        for transfer, usdt_deger in buyuk_islemler[:10]:  # En büyük 10 işlem
            print(f"{transfer['tarih'].strftime('%Y-%m-%d %H:%M:%S')} {transfer['islem']:10} {transfer['miktar']:12.8f} {transfer['coin']:8} (≈ {usdt_deger:10.2f} USDT)")
        
        # Detaylı işlem listesi
        print("\n=== DETAYLI İŞLEM LİSTESİ ===")
        print(f"{'TARİH':20} {'İŞLEM':10} {'MİKTAR':>12} {'COIN':8} {'DURUM':15}")
        print("-" * 70)
        
        for transfer in all_transfers:
            print(f"{transfer['tarih'].strftime('%Y-%m-%d %H:%M:%S'):20} {transfer['islem']:10} {transfer['miktar']:12.8f} {transfer['coin']:8} {transfer['durum']:15}")

    except Exception as e:
        print(f"Transfer bilgileri alınamadı: {e}")

    print("-" * 70)

# Grafik
plt.figure(figsize=(10,6))

# Özel renkler için liste oluştur
colors = []
for coin in df['Coin']:
    if coin == 'USDT':
        colors.append('#00ff00')  # Yeşil
    elif coin == 'BTC':
        colors.append('#ffa500')  # Turuncu
    elif coin == 'PAXG':
        colors.append('#ffd700')  # Altın sarısı
    else:
        colors.append('#1f77b4')  # Varsayılan mavi

plt.bar(df['Coin'], df['Portfoy_Yuzdesi'], color=colors)
plt.ylabel('% Portföy Ağırlığı')
plt.title('Portföy Dağılımı (%)')
plt.xticks(rotation=45)
plt.tight_layout()
plt.show()
