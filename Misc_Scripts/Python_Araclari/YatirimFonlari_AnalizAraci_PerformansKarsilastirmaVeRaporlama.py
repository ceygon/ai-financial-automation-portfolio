import pandas as pd
import os
from tabulate import tabulate
import numpy as np

def find_column_by_keyword(df, keyword):
    """Verilen anahtar kelimeyi içeren sütunu bulur"""
    keyword = str(keyword).upper()
    for column in df.columns:
        column_values = df[column].astype(str).str.upper()
        if column_values.str.contains(keyword).any():
            matching_row = df[column_values.str.contains(keyword)].index[0]
            for col in df.columns:
                cell_value = str(df.at[matching_row, col]).upper()
                if keyword in cell_value:
                    return col
    return None

def get_user_input(prompt, default_value, accept_all=False):
    if accept_all:
        return default_value

    while True:
        user_input = input(f"{prompt} (Varsayılan: {default_value}, Kabul etmek için Enter, Hepsini Kabul Etmek için 'A'): ").strip().lower()
        if user_input == "":
            return default_value
        elif user_input == "a":
            return default_value  # 'ACCEPT_ALL' yerine varsayılan değeri döndür
        try:
            return float(user_input)
        except ValueError:
            print("Hata: Geçerli bir sayı girmelisiniz!")
            continue

def filtre_fonlar(df, sharpe_sutunu, negatif_gun_sutunu, maksimum_kayip_sutunu, fon_kodu_sutunu, fon_adi_sutunu,
                  yillik_getiri_sutunu, yillik_enflasyon,
                  sharpe_orani_esigi, negatif_gun_orani_esigi, maksimum_kayip_esigi):
    """Fonları verilen kriterlere göre filtreler."""
    required_columns = [sharpe_sutunu, negatif_gun_sutunu, maksimum_kayip_sutunu,
                       fon_kodu_sutunu, fon_adi_sutunu, yillik_getiri_sutunu]
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        print(f"Hata: Aşağıdaki sütunlar bulunamadı: {', '.join(missing_columns)}")
        return pd.DataFrame()

    # Sayısal değerlere dönüştürme
    df[sharpe_sutunu] = pd.to_numeric(df[sharpe_sutunu], errors='coerce')
    df[negatif_gun_sutunu] = pd.to_numeric(df[negatif_gun_sutunu], errors='coerce')
    df[maksimum_kayip_sutunu] = pd.to_numeric(df[maksimum_kayip_sutunu], errors='coerce')
    df[yillik_getiri_sutunu] = pd.to_numeric(df[yillik_getiri_sutunu], errors='coerce')

    filtered_df = df[
        (df[sharpe_sutunu].fillna(0) >= sharpe_orani_esigi) &
        (df[negatif_gun_sutunu].fillna(1) <= negatif_gun_orani_esigi) &
        (df[maksimum_kayip_sutunu].fillna(100) <= maksimum_kayip_esigi) &
        (df[yillik_getiri_sutunu].fillna(0) >= yillik_enflasyon)  # Yıllık enflasyon üzeri getiri filtresi
    ]

    # Sonuçları Sharpe oranına göre sırala
    filtered_df = filtered_df.sort_values(by=sharpe_sutunu, ascending=False)

    # İlk 20 fonu seç
    filtered_df = filtered_df.head(20)

    # Sonuç tablosu için sütunları seç ve yeniden adlandır
    result_df = filtered_df[[fon_kodu_sutunu, fon_adi_sutunu, sharpe_sutunu,
                            negatif_gun_sutunu, maksimum_kayip_sutunu, yillik_getiri_sutunu]].copy()
    result_df.columns = ['Fon Kodu', 'Fon Adı', 'Sharpe Oranı',
                        'Negatif Getirili Gün Oranı', 'Maksimum Kayıp (%)', 'Yıllık Getiri (%)']

    return result_df

def ana_filtreleme_programi():
    dosya_yolu = input("Excel dosyasının yolunu girin: ").strip()

    if not os.path.exists(dosya_yolu):
        print(f"Hata: '{dosya_yolu}' dosyası bulunamadı.")
        return

    try:
        df = pd.read_excel(dosya_yolu)
        print("Excel dosyası başarıyla okundu.")
    except Exception as e:
        print(f"Hata: Excel dosyası okuma hatası: {e}")
        return

    print("\nSütunlar aranıyor...")

    # Yıllık enflasyon değerini kullanıcıdan al
    while True:
        try:
            yillik_enflasyon = float(input("Yıllık enflasyon değerini girin (%): ").strip().replace('%', ''))
            print(f"Yıllık enflasyon değeri: %{yillik_enflasyon}")
            break
        except ValueError:
            print("Hata: Geçerli bir sayı girmelisiniz!")
            retry = input("Tekrar denemek ister misiniz? (E/H): ").strip().upper()
            if retry != 'E':
                return

    # Sütunları bul
    sharpe_sutunu = find_column_by_keyword(df, "SHARPE")
    negatif_gun_sutunu = find_column_by_keyword(df, "NEGATİF")
    maksimum_kayip_sutunu = find_column_by_keyword(df, "MAKSİMUM KAYIP")
    fon_kodu_sutunu = find_column_by_keyword(df, "FON KODU")
    fon_adi_sutunu = find_column_by_keyword(df, "FON ADI")
    yillik_getiri_sutunu = find_column_by_keyword(df, "1 YIL")

    # Sütunların bulunup bulunmadığını kontrol et
    for sutun, ad in [
        (sharpe_sutunu, "SHARPE"),
        (negatif_gun_sutunu, "Negatif Getirili Gün"),
        (maksimum_kayip_sutunu, "Maksimum Kayıp"),
        (fon_kodu_sutunu, "Fon Kodu"),
        (fon_adi_sutunu, "Fon Adı"),
        (yillik_getiri_sutunu, "1 Yıllık Getiri")
    ]:
        if sutun:
            print(f"{ad} sütunu bulundu: {sutun}")
        else:
            print(f"{ad} sütunu bulunamadı!")
            return

    # Negatif getirili gün oranı ortalamasını hesapla
    negatif_gun_ortalama = pd.to_numeric(df[negatif_gun_sutunu], errors='coerce').mean()
    print(f"\nNegatif Getirili Gün Oranı Ortalaması: {negatif_gun_ortalama:.2f}")
    print(f"Yıllık Enflasyon: {yillik_enflasyon:.2f}%")

    # Varsayılan filtreleme kriterleri
    varsayilan_sharpe_orani = 1.5
    varsayilan_negatif_gun_orani = negatif_gun_ortalama
    varsayilan_maksimum_kayip = 15

    print("\nFiltreleme kriterlerini girin:")

    # Kullanıcı 'A' seçeneğini seçerse tüm değerler varsayılan olarak kalacak
    ilk_input = input("Tüm değerler için varsayılan değerleri kullanmak ister misiniz? (E/H): ").strip().upper()
    if ilk_input == 'E':
        sharpe_orani_esigi = varsayilan_sharpe_orani
        negatif_gun_orani_esigi = varsayilan_negatif_gun_orani
        maksimum_kayip_esigi = varsayilan_maksimum_kayip
    else:
        sharpe_orani_esigi = get_user_input("Sharpe Oranı Eşiği", varsayilan_sharpe_orani)
        negatif_gun_orani_esigi = get_user_input(f"Negatif Getirili Gün Oranı Eşiği (Ortalama: {negatif_gun_ortalama:.2f})",
                                              varsayilan_negatif_gun_orani)
        maksimum_kayip_esigi = get_user_input("Maksimum Kayıp Eşiği (%)", varsayilan_maksimum_kayip)

    # Filtreleme işlemini uygula
    filtrelenmis_fonlar_df = filtre_fonlar(
        df.copy(),
        sharpe_sutunu,
        negatif_gun_sutunu,
        maksimum_kayip_sutunu,
        fon_kodu_sutunu,
        fon_adi_sutunu,
        yillik_getiri_sutunu,
        yillik_enflasyon,
        sharpe_orani_esigi,
        negatif_gun_orani_esigi,
        maksimum_kayip_esigi
    )

    # Sonuçları göster
    if not filtrelenmis_fonlar_df.empty:
        print("\nFiltrelenmiş Fonlar (İlk 20):")
        print("\nUygulanan Filtreler:")
        print(f"Sharpe Oranı >= {sharpe_orani_esigi}")
        print(f"Negatif Getirili Gün Oranı <= {negatif_gun_orani_esigi}")
        print(f"Maksimum Kayıp (%) <= {maksimum_kayip_esigi}")
        print(f"Yıllık Getiri (%) >= {yillik_enflasyon}")
        print("\n")

        # Tabulate kullanarak düzenli tablo formatında göster
        print(tabulate(filtrelenmis_fonlar_df, headers='keys', tablefmt='grid', showindex=False))

        # Bulunan fon sayısını göster
        print(f"\nToplam {len(filtrelenmis_fonlar_df)} fon bulundu.")
    else:
        print("\nBelirtilen kriterlere uyan fon bulunamadı.")

if __name__ == "__main__":
    ana_filtreleme_programi()