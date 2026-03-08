import subprocess
import re

def list_all_deleted_files():
    print("Geri Dönüşüm Kutusu'ndaki tüm dosyalar listeleniyor...")

    # PowerShell komutu ile Geri Dönüşüm Kutusu'nu listele
    command = """
    $shell = New-Object -ComObject Shell.Application
    $recycleBin = $shell.NameSpace(0xa)
    $items = @($recycleBin.Items())
    foreach ($item in $items) {
        $name = $item.Name
        $deletedDate = $recycleBin.GetDetailsOf($item, 2)
        $originalLocation = $recycleBin.GetDetailsOf($item, 1)
        $size = $recycleBin.GetDetailsOf($item, 3)
        Write-Output "$name|$deletedDate|$originalLocation|$size"
    }
    """

    # PowerShell komutunu çalıştır
    result = subprocess.run(["powershell", "-Command", command], capture_output=True, text=True)
    output = result.stdout.strip()

    if not output:
        print("\nGeri Dönüşüm Kutusu boş veya erişilemiyor.")
        return

    # Sonuçları işle
    print("\nGeri Dönüşüm Kutusu'ndaki dosyalar:\n")
    for line in output.split('\n'):
        if line.strip():
            parts = line.split('|')
            if len(parts) >= 3:
                file_name = parts[0]
                deleted_date = parts[1]
                original_location = parts[2]
                file_size = parts[3] if len(parts) > 3 else "Bilinmiyor"
                
                # Kullanıcı adını çıkar
                user_match = re.search(r'C:\\Users\\([^\\]+)', original_location)
                user_name = user_match.group(1) if user_match else "Bilinmiyor"

                print(f"Dosya: {file_name}")
                print(f"Silinme Tarihi: {deleted_date}")
                print(f"Orijinal Konum: {original_location}")
                print(f"Dosya Boyutu: {file_size}")
                print(f"Silen Kullanıcı: {user_name}")
                print("-" * 50)

if __name__ == "__main__":
    list_all_deleted_files()

    # Programın kapanmaması için
    input("\nÇıkmak için Enter tuşuna basın...")