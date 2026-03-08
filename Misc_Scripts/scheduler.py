from apscheduler.schedulers.blocking import BlockingScheduler
import subprocess
import sys
import os
import datetime

# Projenin ana dizinini Python yoluna ekle
project_root = os.path.abspath(os.path.dirname(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from PAIRS_TRADE.database import initialize_db

def run_analysis_job():
    print(f"[{datetime.datetime.now()}] Zamanlanmış görev başlıyor: Analiz script'i çalıştırılıyor...")
    try:
        project_root = os.path.abspath(os.path.dirname(__file__))
        python_executable = sys.executable
        
        # Using Popen for better real-time output streaming from the analysis script
        process = subprocess.Popen(
            [python_executable, "-m", "PAIRS_TRADE.main"],
            cwd=project_root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding='utf-8',
            errors='replace', # Hatalı karakterleri yok say/değiştir
            bufsize=1 # Line buffered
        )

        # Stream stdout from the subprocess in real-time
        print("--- Analiz Script Çıktısı Başlangıcı ---")
        if process.stdout:
            for line in iter(process.stdout.readline, ''):
                print(line, end='')
        print("--- Analiz Script Çıktısı Sonu ---")

        # Wait for the process to complete and capture stderr
        process.wait()
        stderr_output = process.stderr.read() if process.stderr else ""

        if process.returncode != 0:
            print(f"[{datetime.datetime.now()}] Analiz script'i HATA ile tamamlandı. Çıkış Kodu: {process.returncode}")
            if stderr_output:
                print(f"Hata Çıktısı:\n{stderr_output.strip()}")
        else:
            print(f"[{datetime.datetime.now()}] Analiz başarıyla tamamlandı.")

    except Exception as e:
        print(f"[{datetime.datetime.now()}] Zamanlanmış görevde beklenmedik bir hata oluştu: {e}")

def start_scheduler():
    """Zamanlayıcıyı başlatan ana fonksiyon."""
    print("Zamanlayıcı başlatılıyor...")
    # Başlamadan önce veritabanının var olduğundan emin ol
    db_path = os.path.join(project_root, 'PAIRS_TRADE', 'pairs_data.db')
    if not os.path.exists(db_path):
        print("Veritabanı bulunamadı, ilk kez oluşturuluyor...")
        initialize_db()
        print("Veritabanı oluşturuldu.")

    # Zamanlayıcıyı kur
    scheduler = BlockingScheduler()
    # İlk çalıştırmayı hemen yap, sonra her 15 dakikada bir tekrarla
    scheduler.add_job(run_analysis_job, 'interval', minutes=15, next_run_time=datetime.datetime.now())
    
    print("Zamanlayıcı ayarlandı. Analiz her 15 dakikada bir otomatik olarak çalışacak.")
    print("Bu pencereyi açık bırakın. Kapatmak için CTRL+C'ye basın.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        print("Zamanlayıcı durduruldu.")

if __name__ == "__main__":
    start_scheduler()
