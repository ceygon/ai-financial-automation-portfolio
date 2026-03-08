import pandas as pd
import os

# Kullanıcıdan dosya yolunu alma
file_path = input("Lütfen CSV dosyasının tam yolunu girin: ")

# Dosyanın mevcut olup olmadığını kontrol etme
if not os.path.exists(file_path):
    print(f"{file_path} dosyası mevcut değil. Lütfen doğru bir yol girin.")
else:
    try:
        # CSV dosyasını okuma
        df = pd.read_csv(file_path, delimiter="\t")

        # Sütun adlarını kontrol etme
        print("CSV'deki sütun adları:", df.columns)

        # Sayısal değerleri dönüştürme (Türkçe formatı desteklemek için)
        df["Olası Kar/Zarar (₺)"] = df["Olası Kar/Zarar (₺)"].str.replace(".", "").str.replace(",", ".").astype(float)
        df["Maliyet"] = df["Maliyet"].str.replace(".", "").str.replace(",", ".").astype(float)
        df["Fiyat"] = df["Fiyat"].str.replace(",", ".").astype(float)
        df["Elde Tutulan Gün Sayısı"] = df["Elde Tutulan Gün Sayısı"].astype(int)

        # Günlük oranı hesaplama
        df["Günlük Oran"] = df["Olası Kar/Zarar (₺)"] / df["Maliyet"]

        # Bileşik kazancı hesaplama
        df["Bileşik Kazanç"] = df.apply(
            lambda row: row["Maliyet"] * ((1 + row["Günlük Oran"]) ** row["Elde Tutulan Gün Sayısı"] - 1),
            axis=1
        )

        # Kullanıcıdan PPF oranını alma
        ppf_orani = float(input("Günlük PPF oranını girin (örneğin: 0.0013): "))

        # PPF oranını karşılamayan fonları filtreleme
        uygun_olmayan_fonlar = df[df["Bileşik Kazanç"] < ppf_orani]

        # Sonuçları ekrana yazdırma
        if not uygun_olmayan_fonlar.empty:
            print("PPF oranını karşılamayan fonlar:")
            print(
                uygun_olmayan_fonlar[
                    ["Fon İşlem", "Bileşik Kazanç", "Elde Tutulan Gün Sayısı", "Maliyet"]
                ]
            )
        else:
            print("Tüm fonlar günlük PPF oranını karşılıyor.")

    except Exception as e:
        print(f"Bir hata oluştu: {e}")