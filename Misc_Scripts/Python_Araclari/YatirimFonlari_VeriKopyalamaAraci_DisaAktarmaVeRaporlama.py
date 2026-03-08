import pandas as pd
import numpy as np

try:
    # Kaynak dosyayı okuma (1.xlsx)
    print("1.xlsx dosyası okunuyor...")
    # İlk satırı header olarak kullan
    kaynak_df = pd.read_excel("1.xlsx", header=0)

    # İlk satırı tekrar kontrol et
    print("\nKaynak dosyanın ilk satırı:")
    print(kaynak_df.iloc[0].tolist())

    # İlk satırı sütun isimleri olarak ayarla
    kaynak_df.columns = kaynak_df.iloc[0]
    kaynak_df = kaynak_df.iloc[1:].reset_index(drop=True)

    print("\nKaynak dosyadaki sütun isimleri (düzeltilmiş):")
    print(kaynak_df.columns.tolist())

    # Hedef dosyayı okuma (ANA.xlsx)
    print("\nANA.xlsx dosyası okunuyor...")
    hedef_df = pd.read_excel("ANA.xlsx", sheet_name="ALL", header=None)

    print("\nHedef dosyanın ilk 3 satırı:")
    print(hedef_df.head(3))

    # Kullanıcıdan hangi satırın başlık olduğunu sor
    satir_no = int(input("\nHedef dosyada (ANA.xlsx) hangi satır başlık satırı? (0'dan başlayarak sayın): "))

    # Seçilen satırı başlık olarak ayarla
    hedef_df.columns = hedef_df.iloc[satir_no]
    hedef_df = hedef_df.iloc[satir_no+1:].reset_index(drop=True)

    print("\nHedef dosyadaki sütun isimleri (düzeltilmiş):")
    print(hedef_df.columns.tolist())

    # Kullanıcıya sütun eşleştirmesi için sorular sor
    print("\nKaynak dosyada 'FON KODU' sütunu var.")
    hedef_fon_kodu = input("Hedef dosyada buna karşılık gelen sütun adı nedir?: ")

    # Yeni bir DataFrame oluştur
    print("\nVeriler işleniyor...")
    yeni_df = hedef_df.copy()

    # Tüm sütunları 'FON YOK' ile doldur
    for col in yeni_df.columns:
        if col != hedef_fon_kodu:
            yeni_df[col] = 'FON YOK'

    # İşlem sayacı
    toplam_islem = len(kaynak_df)
    print(f"\nToplam işlenecek fon sayısı: {toplam_islem}")

    # Kaynak dosyadaki her fon kodu için işlem yap
    for index, row in kaynak_df.iterrows():
        fon_kodu = row['FON KODU']
        if (index + 1) % 100 == 0:
            print(f"İşlenen fon sayısı: {index + 1}/{toplam_islem}")

        hedef_index = yeni_df[yeni_df[hedef_fon_kodu] == fon_kodu].index

        if len(hedef_index) > 0:
            # Mevcut fon kodu varsa, tüm verileri güncelle
            for col in kaynak_df.columns:
                if col in yeni_df.columns:
                    yeni_df.loc[hedef_index, col] = row[col]
        else:
            # Mevcut fon kodu yoksa, yeni satır ekle
            yeni_satir = pd.DataFrame([row])
            yeni_df = pd.concat([yeni_df, yeni_satir], ignore_index=True)

    print("\nDeğişiklikler kaydediliyor...")
    # Değişiklikleri kaydet
    with pd.ExcelWriter("ANA.xlsx", engine='openpyxl', mode='a',
                       if_sheet_exists='replace') as writer:
        yeni_df.to_excel(writer, sheet_name='ALL', index=False)

    # İstatistikleri hesapla
    toplam_fon = len(kaynak_df)
    guncellenen_fon = len(kaynak_df[kaynak_df['FON KODU'].isin(hedef_df[hedef_fon_kodu])])
    yeni_eklenen = toplam_fon - guncellenen_fon
    silinen_fon = len(hedef_df) - guncellenen_fon

    print("\n=== İŞLEM SONUÇLARI ===")
    print(f"Toplam fon sayısı: {toplam_fon}")
    print(f"Güncellenen fon sayısı: {guncellenen_fon}")
    print(f"Yeni eklenen fon sayısı: {yeni_eklenen}")
    print(f"'FON YOK' olarak işaretlenen fon sayısı: {silinen_fon}")
    print("\nModified file: ANA.xlsx")
    print("=== İŞLEM TAMAMLANDI ===")

except FileNotFoundError:
    print("\nHATA: Dosyalardan biri bulunamadı!")
    print("Lütfen '1.xlsx' ve 'ANA.xlsx' dosyalarının aynı klasörde olduğundan emin olun.")
except Exception as e:
    print(f"\nHATA: Bir sorun oluştu!")
    print(f"Hata detayı: {e}")
    print("\nHata detayları:")
    import traceback
    print(traceback.format_exc())

# Kullanıcıdan enter'a basmasını bekle
input('\nProgramı kapatmak için ENTER tuşuna basın...')