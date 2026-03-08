import sys
import os
import multiprocessing
import time
import msvcrt
from colorama import Fore, init

# Projenin ana dizinini Python yoluna ekle
# Bu, `run_script.py` dosyasının projenin kök dizininde olduğunu varsayar.
project_root = os.path.abspath(os.path.dirname(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

# Gerekli fonksiyonları YOL AYARLANDIKTAN SONRA import et
from PAIRS_TRADE.main import main as run_cli_analysis
from app import run_app
from scheduler import start_scheduler

# colorama'yı başlat
init(autoreset=True)

def display_main_menu():
    """Kullanıcıya ana menüyü gösterir ve seçimini alır."""
    print(f"\n{Fore.CYAN}{'--- Pairs Trading Başlatma Menüsü ---'}")
    print(f"{Fore.WHITE}1. CLI'da Tek Seferlik Analiz Çalıştır")
    print(f"{Fore.WHITE}2. Canlı Web Panosunu Başlat (Web Sunucusu + Otomatik Analiz)")
    print(f"{Fore.WHITE}q. Çıkış")
    
    timeout = 3
    start_time = time.time()
    choice = None

    print("") # Boşluk

    while True:
        elapsed_time = time.time() - start_time
        remaining_time = timeout - elapsed_time

        if remaining_time <= 0:
            print("\rSüre doldu. Canlı Web Panosu otomatik olarak başlatılıyor...     ")
            choice = '2'
            break

        # Geri sayımı aynı satırda güncelle
        sys.stdout.write(f"\r{Fore.YELLOW}Web arayüzü T-{remaining_time:.0f} saniye içinde başlayacak... CLI için 1'e, çıkış için q'ya basın.{Fore.RESET} ")
        sys.stdout.flush()

        if msvcrt.kbhit():
            char = msvcrt.getch().decode(errors='ignore').lower()
            if char in ['1', '2', 'q']:
                choice = char
                sys.stdout.write(f"\rSeçiminiz: {choice}                                                      \n")
                sys.stdout.flush()
                break
        
        time.sleep(0.1)

    return choice

def run_web_server():
    """Flask web sunucusunu çalıştırır."""
    print("Web sunucusu başlatılıyor... Tarayıcınızda http://127.0.0.1:5000 adresine gidin.")
    run_app()

def run_scheduler():
    """Ayrı bir işlemde analiz zamanlayıcısını başlatır."""
    print("Otomatik analiz zamanlayıcısı ayrı bir işlemde başlatılıyor...")
    start_scheduler()

if __name__ == "__main__":
    # Windows'ta multiprocessing için gerekli
    multiprocessing.freeze_support()

    while True:
        user_choice = display_main_menu()

        if user_choice == '1':
            print("Tek seferlik analiz çalıştırılıyor...")
            run_cli_analysis()
        elif user_choice == '2':
            print("\nCanlı Web Panosu başlatılıyor...")
            
            server_process = multiprocessing.Process(target=run_web_server)
            scheduler_process = multiprocessing.Process(target=run_scheduler)

            server_process.start()
            scheduler_process.start()
            
            print("Web Panosu ve Zamanlayıcı çalışıyor. Durdurmak için bu terminal penceresini kapatın veya CTRL+C'ye basın.")

            # Ana işlem, alt işlemlerin bitmesini bekler (bu durumda sonsuza kadar)
            server_process.join()
            scheduler_process.join()
            break
        elif user_choice == 'q':
            print("Çıkış yapılıyor...")
            break
        else:
            if user_choice is not None:
                print(f"{Fore.RED}Geçersiz seçim. Lütfen tekrar deneyin.")
