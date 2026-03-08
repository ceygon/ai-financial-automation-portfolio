import subprocess
import re
import os
import datetime
import time
import argparse
from pathlib import Path
import pandas as pd

class RecycleBinMonitor:
    def __init__(self):
        self.previous_files = set()
        self.current_files = set()

    def get_recyclebin_files(self):
        """Geri Dönüşüm Kutusu'ndaki dosyaları listeler"""
        try:
            # UTF-8 kodlaması ile PowerShell komutunu çalıştır
            command = """
            $OutputEncoding = [System.Text.Encoding]::UTF8
            $shell = New-Object -ComObject Shell.Application
            $recycleBin = $shell.NameSpace(0xa)
            $items = @($recycleBin.Items())
            foreach ($item in $items) {
                $name = $item.Name
                $deletedDate = $recycleBin.GetDetailsOf($item, 2)
                $originalLocation = $recycleBin.GetDetailsOf($item, 1)
                $size = $recycleBin.GetDetailsOf($item, 3)
                $type = $recycleBin.GetDetailsOf($item, 4)
                $dateCreated = $recycleBin.GetDetailsOf($item, 5)
                $dateModified = $recycleBin.GetDetailsOf($item, 6)
                Write-Output "$name|$deletedDate|$originalLocation|$size|$type|$dateCreated|$dateModified"
            }
            """

            # UTF-8 kodlaması ile çıktıyı al
            startupinfo = None
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

            result = subprocess.run(
                ["powershell", "-Command", command], 
                capture_output=True, 
                text=False,  # Binary modda çıktıyı al
                startupinfo=startupinfo
            )
            
            # UTF-8 ile decode et, hatalı karakterleri yoksay
            output = result.stdout.decode('utf-8', errors='ignore').strip()

            files = set()
            file_details = {}

            if output:
                for line in output.split('\n'):
                    if line.strip():
                        parts = line.split('|')
                        if len(parts) >= 7:
                            file_name = parts[0]
                            files.add(file_name)
                            file_details[file_name] = {
                                "name": file_name,
                                "deleted_date": parts[1],
                                "original_location": parts[2],
                                "size": parts[3],
                                "type": parts[4],
                                "date_created": parts[5],
                                "date_modified": parts[6]
                            }

            return files, file_details
        except Exception as e:
            print(f"Hata: Geri Dönüşüm Kutusu dosyaları alınamadı: {e}")
            return set(), {}

    def get_user_from_path(self, path):
        """Dosya yolundan kullanıcı adını çıkarır"""
        try:
            user_match = re.search(r'C:\\Users\\([^\\]+)', path)
            return user_match.group(1) if user_match else "Bilinmiyor"
        except:
            return "Bilinmiyor"

    def restore_file(self, file_name):
        """Geri Dönüşüm Kutusu'ndan dosyayı geri yükler"""
        try:
            command = f"""
            $shell = New-Object -ComObject Shell.Application
            $recycleBin = $shell.NameSpace(0xa)
            $items = @($recycleBin.Items())
            foreach ($item in $items) {{
                if ($item.Name -eq "{file_name}") {{
                    $item.InvokeVerb("Restore")
                    exit
                }}
            }}
            """
            subprocess.run(["powershell", "-Command", command], check=True)
            print(f"\n'{file_name}' başarıyla geri yüklendi.")
            return True
        except Exception as e:
            print(f"\nHata: '{file_name}' geri yüklenemedi. {e}")
            return False

    def empty_recycle_bin(self):
        """Geri Dönüşüm Kutusu'nu boşaltır"""
        try:
            command = """
            $shell = New-Object -ComObject Shell.Application
            $recycleBin = $shell.NameSpace(0xa)
            $recycleBin.InvokeVerb("EmptyRecycleBin")
            """
            subprocess.run(["powershell", "-Command", command], check=True)
            print("\nGeri Dönüşüm Kutusu başarıyla boşaltıldı.")
            return True
        except Exception as e:
            print(f"\nHata: Geri Dönüşüm Kutusu boşaltılamadı. {e}")
            return False

    def get_event_log_file_deletions(self, hours=24):
        """Event Viewer'dan dosya silme işlemlerini alır"""
        try:
            # Son X saat içindeki dosya silme olaylarını al
            time_filter = f"*[System[TimeCreated[timediff(@SystemTime) <= {hours * 60 * 60 * 1000}]]]"

            command = f"""
            $OutputEncoding = [System.Text.Encoding]::UTF8
            try {{
                Get-WinEvent -FilterHashtable @{{
                    LogName = 'Security';
                    Id = 4663;
                }} -MaxEvents 100 -ErrorAction Stop | Where-Object {{
                    $_.Message -like '*Delete*'
                }} | Select-Object TimeCreated, Message | Format-List
            }} catch {{
                Write-Output "Event log erişim hatası: $_"
            }}
            """

            # UTF-8 kodlaması ile çıktıyı al
            startupinfo = None
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

            result = subprocess.run(
                ["powershell", "-Command", command], 
                capture_output=True, 
                text=False,
                startupinfo=startupinfo
            )
            
            # UTF-8 ile decode et, hatalı karakterleri yoksay
            output = result.stdout.decode('utf-8', errors='ignore').strip()

            deletions = []
            if output and "Event log erişim hatası" not in output:
                # Event log çıktısını işle
                events = output.split("\r\n\r\n")
                for event in events:
                    if "Delete" in event:
                        time_match = re.search(r'TimeCreated : (.*)', event)
                        time_str = time_match.group(1) if time_match else "Bilinmiyor"

                        file_match = re.search(r'Object Name:\s+(.*?)(?:\r|\n)', event)
                        file_path = file_match.group(1) if file_match else "Bilinmiyor"

                        user_match = re.search(r'Account Name:\s+(.*?)(?:\r|\n)', event)
                        user_name = user_match.group(1) if user_match else "Bilinmiyor"

                        deletions.append({
                            "time": time_str,
                            "file_path": file_path,
                            "user": user_name
                        })
            elif "Event log erişim hatası" in output:
                print("\nUyarı: Event log'larına erişim için yönetici hakları gerekiyor.")

            return deletions
        except Exception as e:
            print(f"\nHata: Event log bilgileri alınamadı. {e}")
            return []

    def monitor_recycle_bin(self, interval=5):
        """Geri Dönüşüm Kutusu'nu belirli aralıklarla izler"""
        try:
            print(f"Geri Dönüşüm Kutusu izleniyor (Ctrl+C ile çıkış yapabilirsiniz)...")
            self.previous_files, _ = self.get_recyclebin_files()

            while True:
                time.sleep(interval)
                self.current_files, file_details = self.get_recyclebin_files()

                # Yeni eklenen dosyaları bul
                new_files = self.current_files - self.previous_files
                if new_files:
                    print(f"\n{len(new_files)} yeni dosya Geri Dönüşüm Kutusu'na eklendi:")
                    for file in new_files:
                        details = file_details.get(file, {})
                        user = self.get_user_from_path(details.get("original_location", ""))
                        print(f"  - {file} (Silen: {user}, Zaman: {details.get('deleted_date', 'Bilinmiyor')})")

                # Geri Dönüşüm Kutusu'ndan silinen dosyaları bul
                removed_files = self.previous_files - self.current_files
                if removed_files:
                    print(f"\n{len(removed_files)} dosya Geri Dönüşüm Kutusu'ndan kaldırıldı (kalıcı olarak silindi veya geri yüklendi):")
                    for file in removed_files:
                        print(f"  - {file}")

                self.previous_files = self.current_files

        except KeyboardInterrupt:
            print("\nİzleme durduruldu.")

    def search_deleted_files(self, search_term):
        """Geri Dönüşüm Kutusu'nda arama yapar"""
        _, file_details = self.get_recyclebin_files()

        matching_files = []
        for file_name, details in file_details.items():
            if search_term.lower() in file_name.lower() or search_term.lower() in details.get("original_location", "").lower():
                matching_files.append(details)

        return matching_files

    def list_all_deleted_files(self):
        """Geri Dönüşüm Kutusu'ndaki tüm dosyaları listeler"""
        print("Geri Dönüşüm Kutusu'ndaki tüm dosyalar listeleniyor...")

        _, file_details = self.get_recyclebin_files()

        if not file_details:
            print("\nGeri Dönüşüm Kutusu boş veya erişilemiyor.")
            return

        print(f"\nGeri Dönüşüm Kutusu'nda {len(file_details)} dosya bulundu:\n")
        for i, (file_name, details) in enumerate(file_details.items(), 1):
            user = self.get_user_from_path(details.get("original_location", ""))

            print(f"{i}. Dosya: {file_name}")
            print(f"   Silinme Tarihi: {details.get('deleted_date', 'Bilinmiyor')}")
            print(f"   Orijinal Konum: {details.get('original_location', 'Bilinmiyor')}")
            print(f"   Dosya Boyutu: {details.get('size', 'Bilinmiyor')}")
            print(f"   Dosya Türü: {details.get('type', 'Bilinmiyor')}")
            print(f"   Oluşturulma Tarihi: {details.get('date_created', 'Bilinmiyor')}")
            print(f"   Değiştirilme Tarihi: {details.get('date_modified', 'Bilinmiyor')}")
            print(f"   Silen Kullanıcı: {user}")
            print("-" * 50)

    def check_permanently_deleted_files(self, hours=24):
        """Event Viewer loglarını kullanarak kalıcı olarak silinmiş olabilecek dosyaları kontrol eder"""
        print(f"\nSon {hours} saat içinde kalıcı olarak silinmiş olabilecek dosyalar kontrol ediliyor...")

        deletions = self.get_event_log_file_deletions(hours)

        if not deletions:
            print("\nKalıcı olarak silinen dosya bulunamadı veya log kayıtlarına erişilemiyor.")
            return

        print(f"\nSon {hours} saat içinde {len(deletions)} dosya silme işlemi bulundu:\n")
        for i, deletion in enumerate(deletions, 1):
            print(f"{i}. Dosya Yolu: {deletion.get('file_path', 'Bilinmiyor')}")
            print(f"   Silinme Zamanı: {deletion.get('time', 'Bilinmiyor')}")
            print(f"   Silen Kullanıcı: {deletion.get('user', 'Bilinmiyor')}")
            print("-" * 50)

    def export_to_csv(self, filename="silinen_dosyalar.csv"):
        """Geri Dönüşüm Kutusu'ndaki dosyaların listesini CSV dosyasına aktarır"""
        print(f"\nGeri Dönüşüm Kutusu bilgileri '{filename}' dosyasına aktarılıyor...")
        _, file_details = self.get_recyclebin_files()

        if not file_details:
            print("Geri Dönüşüm Kutusu boş veya erişilemiyor. CSV oluşturulmadı.")
            return

        df_data = []
        for file_name, details in file_details.items():
            user = self.get_user_from_path(details.get("original_location", ""))
            df_data.append([
                details.get('name', 'Bilinmiyor'),
                details.get('deleted_date', 'Bilinmiyor'),
                details.get('original_location', 'Bilinmiyor'),
                details.get('size', 'Bilinmiyor'),
                details.get('type', 'Bilinmiyor'),
                details.get('date_created', 'Bilinmiyor'),
                details.get('date_modified', 'Bilinmiyor'),
                user
            ])
        
        df = pd.DataFrame(df_data, columns=[
            "Dosya Adı", "Silinme Tarihi", "Orijinal Konum", "Boyut", 
            "Tür", "Oluşturulma Tarihi", "Değiştirilme Tarihi", "Silen Kullanıcı"
        ])

        try:
            # Betik adından türetilmiş sonuçlar için klasör oluştur
            SCRIPT_NAME = os.path.splitext(os.path.basename(__file__))[0]
            RESULTS_DIR = f"{SCRIPT_NAME}_results"
            os.makedirs(RESULTS_DIR, exist_ok=True)

            # Çıktı dosyasının tam yolu
            output_file_path = os.path.join(RESULTS_DIR, filename)

            df.to_csv(output_file_path, index=False, encoding='utf-8-sig')
            print(f"Veriler başarıyla '{output_file_path}' dosyasına kaydedildi.")
        except Exception as e:
            print(f"Hata: CSV dosyası oluşturulamadı. {e}")

    def get_simple_recyclebin_files(self):
        """Daha basit bir yöntemle Geri Dönüşüm Kutusu'ndaki dosyaları listeler"""
        try:
            # Daha basit bir PowerShell komutu kullan
            command = """
            $OutputEncoding = [System.Text.Encoding]::UTF8
            $items = Get-ChildItem -Path 'C:\\$Recycle.Bin' -Force -Recurse -ErrorAction SilentlyContinue | 
                Where-Object { -not $_.PSIsContainer } | 
                Select-Object Name, FullName, Length, LastWriteTime
            foreach ($item in $items) {
                Write-Output "$($item.Name)|$($item.LastWriteTime)|$($item.FullName)|$($item.Length)"
            }
            """

            # UTF-8 kodlaması ile çıktıyı al
            startupinfo = None
            if os.name == 'nt':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

            result = subprocess.run(
                ["powershell", "-Command", command], 
                capture_output=True, 
                text=False,
                startupinfo=startupinfo
            )
            
            # UTF-8 ile decode et, hatalı karakterleri yoksay
            output = result.stdout.decode('utf-8', errors='ignore').strip()

            files = set()
            file_details = {}

            if output:
                for line in output.split('\n'):
                    if line.strip():
                        parts = line.split('|')
                        if len(parts) >= 4:
                            file_name = parts[0]
                            files.add(file_name)
                            file_details[file_name] = {
                                "name": file_name,
                                "deleted_date": parts[1],
                                "original_location": parts[2],
                                "size": parts[3]
                            }

            return files, file_details
        except Exception as e:
            print(f"Hata: Geri Dönüşüm Kutusu dosyaları alınamadı: {e}")
            return set(), {}

    def list_simple_deleted_files(self):
        """Daha basit bir yöntemle Geri Dönüşüm Kutusu'ndaki tüm dosyaları listeler"""
        print("Geri Dönüşüm Kutusu'ndaki tüm dosyalar listeleniyor (basit yöntem)...")

        _, file_details = self.get_simple_recyclebin_files()

        if not file_details:
            print("\nGeri Dönüşüm Kutusu boş veya erişilemiyor.")
            return

        print(f"\nGeri Dönüşüm Kutusu'nda {len(file_details)} dosya bulundu:\n")
        for i, (file_name, details) in enumerate(file_details.items(), 1):
            user = self.get_user_from_path(details.get("original_location", ""))

            print(f"{i}. Dosya: {file_name}")
            print(f"   Silinme Tarihi: {details.get('deleted_date', 'Bilinmiyor')}")
            print(f"   Orijinal Konum: {details.get('original_location', 'Bilinmiyor')}")
            print(f"   Dosya Boyutu: {details.get('size', 'Bilinmiyor')} bayt")
            print(f"   Silen Kullanıcı: {user}")
            print("-" * 50)

def main():
    parser = argparse.ArgumentParser(description='Windows Geri Dönüşüm Kutusu İzleme Aracı')
    parser.add_argument('--list', action='store_true', help='Geri Dönüşüm Kutusu\'ndaki tüm dosyaları listele')
    parser.add_argument('--simple', action='store_true', help='Basit yöntemle Geri Dönüşüm Kutusu\'ndaki dosyaları listele')
    parser.add_argument('--monitor', action='store_true', help='Geri Dönüşüm Kutusu\'nu gerçek zamanlı izle')
    parser.add_argument('--interval', type=int, default=5, help='İzleme aralığı (saniye)')
    parser.add_argument('--restore', type=str, help='Belirtilen dosyayı geri yükle')
    parser.add_argument('--empty', action='store_true', help='Geri Dönüşüm Kutusu\'nu boşalt')
    parser.add_argument('--search', type=str, help='Geri Dönüşüm Kutusu\'nda arama yap')
    parser.add_argument('--check-permanent', action='store_true', help='Kalıcı olarak silinen dosyaları kontrol et')
    parser.add_argument('--hours', type=int, default=24, help='Kaç saat öncesine kadar kontrol edilecek')
    parser.add_argument('--export', action='store_true', help='Silinen dosyaları CSV dosyasına aktar')
    parser.add_argument('--filename', type=str, default='silinen_dosyalar.csv', help='CSV dosyasının adı')

    args = parser.parse_args()

    rb_monitor = RecycleBinMonitor()

    if args.list:
        rb_monitor.list_all_deleted_files()
    elif args.simple:
        rb_monitor.list_simple_deleted_files()
    elif args.monitor:
        rb_monitor.monitor_recycle_bin(args.interval)
    elif args.restore:
        rb_monitor.restore_file(args.restore)
    elif args.empty:
        rb_monitor.empty_recycle_bin()
    elif args.search:
        results = rb_monitor.search_deleted_files(args.search)
        if results:
            print(f"\n{len(results)} eşleşen dosya bulundu:\n")
            for i, details in enumerate(results, 1):
                user = rb_monitor.get_user_from_path(details.get("original_location", ""))
                print(f"{i}. Dosya: {details.get('name', 'Bilinmiyor')}")
                print(f"   Silinme Tarihi: {details.get('deleted_date', 'Bilinmiyor')}")
                print(f"   Orijinal Konum: {details.get('original_location', 'Bilinmiyor')}")
                print(f"   Silen Kullanıcı: {user}")
                print("-" * 50)
        else:
            print(f"\nArama kriterine uyan dosya bulunamadı: '{args.search}'")
    elif args.check_permanent:
        rb_monitor.check_permanently_deleted_files(args.hours)
    elif args.export:
        rb_monitor.export_to_csv(args.filename)
    else:
        # Varsayılan olarak basit yöntemle dosyaları listele
        rb_monitor.list_simple_deleted_files()

    # Programın kapanmaması için
    if not any([args.monitor, args.restore, args.empty, args.export]):
        input("\nÇıkmak için Enter tuşuna basın...")

if __name__ == "__main__":
    main()