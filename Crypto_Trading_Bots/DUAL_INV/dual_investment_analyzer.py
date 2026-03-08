#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Binance Dual Investment - En Yüksek APR Bulucu
API anahtarı gerektirmez
"""

import requests
import pandas as pd
import sys
import json
import re
import time
from typing import Dict, List, Any, Optional
from colorama import Fore, Style, init

init(autoreset=True)

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'en-US,en;q=0.9',
    'Referer': 'https://www.binance.com/',
    'Origin': 'https://www.binance.com'
}

def try_selenium():
    """Selenium ile JavaScript yüklenen sayfayı çeker"""
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        
        print(Fore.YELLOW + "🌐 Selenium ile sayfa yükleniyor (bu biraz sürebilir)...")
        
        options = Options()
        options.add_argument('--headless')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-gpu')
        options.add_argument(f'user-agent={HEADERS["User-Agent"]}')
        
        driver = webdriver.Chrome(options=options)
        driver.get('https://www.binance.com/en/dual-investment')
        
        # Sayfanın yüklenmesini bekle
        time.sleep(5)
        
        # Sayfa kaynağını al
        html = driver.page_source
        driver.quit()
        
        # JSON ara
        products = extract_json_from_html(html)
        if products:
            print(Fore.GREEN + f"✅ Selenium ile {len(products)} ürün bulundu")
            return products
        
    except ImportError:
        print(Fore.YELLOW + "⚠️  Selenium yüklü değil. 'pip install selenium' ile yükleyin.")
    except Exception as e:
        print(Fore.YELLOW + f"⚠️  Selenium hatası: {str(e)[:100]}")
    
    return None

def extract_json_from_html(html):
    """HTML'den JSON verilerini çıkarır"""
    products = []
    
    # JSON pattern'leri
    patterns = [
        r'window\.__APP_STATE__\s*=\s*({.+?});',
        r'window\.__INITIAL_STATE__\s*=\s*({.+?});',
        r'"products":\s*(\[.+?\])',
        r'productList.*?(\[.+?\])',
        r'dualInvestment.*?(\[.+?\])',
        r'"data":\s*(\[.+?\])',
    ]
    
    for pattern in patterns:
        matches = re.findall(pattern, html, re.DOTALL | re.IGNORECASE)
        for match in matches:
            try:
                data = json.loads(match)
                if isinstance(data, list):
                    products.extend(data)
                elif isinstance(data, dict):
                    for key in ['products', 'list', 'data', 'items', 'rows']:
                        if key in data and isinstance(data[key], list):
                            products.extend(data[key])
            except:
                continue
    
    return products if products else None

def get_products_simple():
    """Basit HTTP isteği ile dener"""
    try:
        print(Fore.YELLOW + "🌐 Web sayfası çekiliyor...")
        url = 'https://www.binance.com/en/dual-investment'
        r = requests.get(url, headers=HEADERS, timeout=15)
        
        if r.status_code == 200:
            products = extract_json_from_html(r.text)
            if products:
                print(Fore.GREEN + f"✅ {len(products)} ürün bulundu")
                return products
        
        # BeautifulSoup ile dene
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(r.text, 'html.parser')
            
            for script in soup.find_all('script'):
                if script.string:
                    products = extract_json_from_html(script.string)
                    if products:
                        print(Fore.GREEN + f"✅ BeautifulSoup ile {len(products)} ürün bulundu")
                        return products
        except ImportError:
            pass
        
    except Exception as e:
        print(Fore.YELLOW + f"⚠️  HTTP hatası: {str(e)[:100]}")
    
    return None

def normalize_apr(val):
    try:
        f = float(val)
        return f * 100 if 0 < f <= 1 else f
    except:
        return None

def parse_products(raw):
    parsed = []
    for p in raw:
        try:
            # Asset belirleme
            asset = (p.get('asset') or p.get('investCoin') or p.get('underlying') or 
                    p.get('baseAsset') or '').upper()
            
            if not asset or ('BTC' not in asset and 'ETH' not in asset):
                pair = (p.get('pair') or p.get('symbol') or '').upper()
                if 'BTC' in pair:
                    asset = 'BTC'
                elif 'ETH' in pair:
                    asset = 'ETH'
                else:
                    continue
            else:
                asset = 'BTC' if 'BTC' in asset else ('ETH' if 'ETH' in asset else None)
                if not asset:
                    continue
            
            # APR
            apr = normalize_apr(p.get('apr') or p.get('annualPercentageRate') or 
                               p.get('apy') or p.get('interestRate') or 0)
            if not apr or apr <= 0:
                continue
            
            # Yön
            option_type = (p.get('optionType') or p.get('type') or '').upper()
            if option_type in ['CALL', 'SELL', 'HIGH', 'SELL_HIGH']:
                yon = 'Yüksekten Sat (Sell High)'
                yatirilan = asset
            else:
                yon = 'Düşükten Al (Buy Low)'
                yatirilan = 'USDT'
            
            # Strike
            strike = float(p.get('strikePrice') or p.get('strike') or 
                          p.get('targetPrice') or 0)
            
            # Vade
            delivery = p.get('deliveryDate') or p.get('expiryDate') or p.get('endDate')
            if delivery:
                try:
                    if isinstance(delivery, (int, float)):
                        vade = pd.to_datetime(delivery, unit='ms').strftime('%Y-%m-%d %H:%M')
                    else:
                        vade = str(delivery)
                except:
                    vade = 'N/A'
            else:
                vade = 'N/A'
            
            parsed.append({
                'Parite': f"{asset}USDT",
                'Yön': yon,
                'Yatırılan': yatirilan,
                'APR (%)': apr,
                'Strike': strike,
                'Vade': vade
            })
        except Exception as e:
            continue
    
    return parsed

def main():
    print(Fore.CYAN + "=" * 70)
    print(Fore.CYAN + Style.BRIGHT + "🚀 BINANCE DUAL INVESTMENT - EN YÜKSEK APR BULUCU")
    print(Fore.CYAN + "=" * 70 + "\n")
    
    # Önce basit HTTP ile dene
    products = get_products_simple()
    
    # Çalışmazsa Selenium ile dene
    if not products:
        products = try_selenium()
    
    if not products:
        print(Fore.RED + "\n❌ Veri bulunamadı.")
        print(Fore.YELLOW + "💡 Binance web sitesi JavaScript ile yükleniyor olabilir.")
        print(Fore.YELLOW + "   Selenium yüklü değilse: pip install selenium")
        print(Fore.YELLOW + "   ChromeDriver'ı da yüklemeniz gerekebilir.")
        return
    
    parsed = parse_products(products)
    if not parsed:
        print(Fore.RED + "\n❌ Parse edilebilir ürün bulunamadı.")
        print(Fore.YELLOW + "💡 Veri formatı beklenenden farklı olabilir.")
        return
    
    df = pd.DataFrame(parsed)
    print(Fore.GREEN + f"\n✅ {len(df)} ürün analiz edildi\n")
    
    # BTC
    btc = df[df['Parite'] == 'BTCUSDT']
    if not btc.empty:
        max_btc = btc.loc[btc['APR (%)'].idxmax()]
        print(Fore.GREEN + Style.BRIGHT + "🥇 BTC-USDT - EN YÜKSEK APR")
        print(Fore.CYAN + "-" * 60)
        print(f"   APR: {Fore.GREEN + Style.BRIGHT}{max_btc['APR (%)']:.2f}%")
        print(f"   Yön: {Fore.YELLOW}{max_btc['Yön']}")
        print(f"   Strike: {Fore.CYAN}{max_btc['Strike']:,.2f}")
        print(f"   Vade: {Fore.CYAN}{max_btc['Vade']}")
        print(Fore.CYAN + "-" * 60 + "\n")
    
    # ETH
    eth = df[df['Parite'] == 'ETHUSDT']
    if not eth.empty:
        max_eth = eth.loc[eth['APR (%)'].idxmax()]
        print(Fore.GREEN + Style.BRIGHT + "🥇 ETH-USDT - EN YÜKSEK APR")
        print(Fore.CYAN + "-" * 60)
        print(f"   APR: {Fore.GREEN + Style.BRIGHT}{max_eth['APR (%)']:.2f}%")
        print(f"   Yön: {Fore.YELLOW}{max_eth['Yön']}")
        print(f"   Strike: {Fore.CYAN}{max_eth['Strike']:,.2f}")
        print(f"   Vade: {Fore.CYAN}{max_eth['Vade']}")
        print(Fore.CYAN + "-" * 60 + "\n")
    
    # Genel
    if not df.empty:
        overall = df.loc[df['APR (%)'].idxmax()]
        print(Fore.MAGENTA + Style.BRIGHT + "🏆 GENEL EN YÜKSEK APR")
        print(Fore.CYAN + "-" * 60)
        print(f"   Parite: {Fore.GREEN + Style.BRIGHT}{overall['Parite']}")
        print(f"   APR: {Fore.GREEN + Style.BRIGHT}{overall['APR (%)']:.2f}%")
        print(f"   Yön: {Fore.YELLOW}{overall['Yön']}")
        print(f"   Strike: {Fore.CYAN}{overall['Strike']:,.2f}")
        print(f"   Vade: {Fore.CYAN}{overall['Vade']}")
        print(Fore.CYAN + "-" * 60 + "\n")
    
    # Top 5
    if len(df) > 0:
        print(Fore.CYAN + "📋 TOP 5 ÜRÜN")
        print(Fore.CYAN + "=" * 70)
        top5 = df.nlargest(5, 'APR (%)')
        for idx, (_, row) in enumerate(top5.iterrows(), 1):
            medal = ["🥇", "🥈", "🥉"][idx-1] if idx <= 3 else f"{idx}."
            print(f"{medal} {row['Parite']} | {row['Yön']} | APR: {Fore.GREEN}{row['APR (%)']:.2f}%")
        print(Fore.CYAN + "=" * 70 + "\n")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(Fore.RED + "\n❌ Durduruldu")
        sys.exit(0)
    except Exception as e:
        print(Fore.RED + f"\n❌ Hata: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
