def guncel_degeri_hesapla(miktar, base_yil, base_ay, target_yil, target_ay):
    fiyat_endeksleri = {
        (2017, "Ocak"): 100.0,
        (2017, "Şubat"): 100.9,
        (2017, "Mart"): 100.7,
        (2017, "Nisan"): 106.0,
        (2017, "Mayıs"): 105.9,
        (2017, "Haziran"): 105.2,
        (2017, "Temmuz"): 105.6,
        (2017, "Ağustos"): 102.8,
        (2017, "Eylül"): 110.5,
        (2017, "Ekim"): 111.7,
        (2017, "Kasım"): 114.1,
        (2017, "Aralık"): 113.0,
        (2018, "Ocak"): 112.6,
        (2018, "Şubat"): 112.6,
        (2018, "Mart"): 118.7,
        (2018, "Nisan"): 120.0,
        (2018, "Mayıs"): 122.6,
        (2018, "Haziran"): 124.0,
        (2018, "Temmuz"): 127.6,
        (2018, "Ağustos"): 134.9,
        (2018, "Eylül"): 141.0,
        (2018, "Ekim"): 147.2,
        (2018, "Kasım"): 147.3,
        (2018, "Aralık"): 146.9,
        (2019, "Ocak"): 145.5,
        (2019, "Şubat"): 145.2,
        (2019, "Mart"): 153.3,
        (2019, "Nisan"): 154.5,
        (2019, "Mayıs"): 152.7,
        (2019, "Haziran"): 153.2,
        (2019, "Temmuz"): 146.2,
        (2019, "Ağustos"): 150.2,
        (2019, "Eylül"): 160.9,
        (2019, "Ekim"): 163.0,
        (2019, "Kasım"): 167.2,
        (2019, "Aralık"): 171.3,
        (2020, "Ocak"): 163.8,
        (2020, "Şubat"): 165.6,
        (2020, "Mart"): 168.5,
        (2020, "Nisan"): 181.6,
        (2020, "Mayıs"): 182.3,
        (2020, "Haziran"): 180.6,
        (2020, "Temmuz"): 177.8,
        (2020, "Ağustos"): 180.4,
        (2020, "Eylül"): 179.7,
        (2020, "Ekim"): 189.6,
        (2020, "Kasım"): 193.1,
        (2020, "Aralık"): 195.7,
        (2021, "Ocak"): 194.6,
        (2021, "Şubat"): 192.6,
        (2021, "Mart"): 198.7,
        (2021, "Nisan"): 208.1,
        (2021, "Mayıs"): 210.4,
        (2021, "Haziran"): 213.9,
        (2021, "Temmuz"): 218.4,
        (2021, "Ağustos"): 221.6,
        (2021, "Eylül"): 232.4,
        (2021, "Ekim"): 248.3,
        (2021, "Kasım"): 290.1,
        (2021, "Aralık"): 306.9,
        (2022, "Ocak"): 322.0,
        (2022, "Şubat"): 339.3,
        (2022, "Mart"): 369.8,
        (2022, "Nisan"): 405.0,
        (2022, "Mayıs"): 429.9,
        (2022, "Haziran"): 445.5,
        (2022, "Temmuz"): 446.1,
        (2022, "Ağustos"): 464.7,
        (2022, "Eylül"): 522.0,
        (2022, "Ekim"): 547.0,
        (2022, "Kasım"): 585.0,
        (2022, "Aralık"): 610.9,
        (2023, "Ocak"): 635.6,
        (2023, "Şubat"): 651.3,
        (2023, "Mart"): 687.1,
        (2023, "Nisan"): 712.7,
        (2023, "Mayıs"): 721.6,
        (2023, "Haziran"): 772.9,
        (2023, "Temmuz"): 807.9,
        (2023, "Ağustos"): 854.0,
        (2023, "Eylül"): 918.8,
        (2023, "Ekim"): 962.9,
        (2023, "Kasım"): 1005.2,
        (2023, "Aralık"): 1050.9,
        (2024, "Ocak"): 1130.5,
        (2024, "Şubat"): 1226.9,
        (2024, "Mart"): 1248.1,
        (2024, "Nisan"): 1296.3,
        (2024, "Mayıs"): 1325.3,
        (2024, "Haziran"): 1347.6,
        (2024, "Temmuz"): 1354.0,
        (2024, "Ağustos"): 1372.9,
        (2024, "Eylül"): 1495.5,
        (2024, "Ekim"): 1562.5,
        (2024, "Kasım"): 1599.2,
        (2024, "Aralık"): 1628.6,
        (2025, "Ocak"): 1628.6
    }

    try:
        base_endeks = fiyat_endeksleri[(base_yil, base_ay)]
        target_endeks = fiyat_endeksleri[(target_yil, target_ay)]
    except KeyError:
        raise ValueError("Girilen başlangıç veya hedef tarih için endeks bulunamadı.")

    carpani = target_endeks / base_endeks
    return miktar * carpani

def ay_kontrol(ay):
    ay_mapping = {
        "1": "Ocak", "01": "Ocak", "ocak": "Ocak",
        "2": "Şubat", "02": "Şubat", "şubat": "Şubat",
        "3": "Mart", "03": "Mart", "mart": "Mart",
        "4": "Nisan", "04": "Nisan", "nisan": "Nisan",
        "5": "Mayıs", "05": "Mayıs", "mayıs": "Mayıs",
        "6": "Haziran", "06": "Haziran", "haziran": "Haziran",
        "7": "Temmuz", "07": "Temmuz", "temmuz": "Temmuz",
        "8": "Ağustos", "08": "Ağustos", "ağustos": "Ağustos",
        "9": "Eylül", "09": "Eylül", "eylül": "Eylül",
        "10": "Ekim", "ekim": "Ekim",
        "11": "Kasım", "kasım": "Kasım",
        "12": "Aralık", "aralık": "Aralık"
    }

    while True:
        if ay.lower() in ay_mapping:
            return ay_mapping[ay.lower()]
        print("Geçersiz ay girdiniz. Lütfen 1-12 arası bir sayı veya ay ismi yazın:")
        ay = input("Ay: ")

def main():
    print("*** Para Değeri Hesaplama Programı ***")
    print("\nBaşlangıç tarihini giriniz:")

    # Default değerler
    default_base_yil = "2024"
    default_base_ay = "2"
    default_miktar = "100000"
    default_target_yil = "2025"
    default_target_ay = "1"

    while True:
        try:
            base_yil_input = input(f"Yıl (2017-2025) [{default_base_yil}]: ")
            base_yil = int(base_yil_input if base_yil_input else default_base_yil)
            if 2017 <= base_yil <= 2025:
                break
            print("Lütfen 2017 ile 2025 arasında bir yıl giriniz.")
        except ValueError:
            print("Lütfen geçerli bir yıl giriniz.")

    base_ay_input = input(f"Ay (1-12 veya ay ismi) [{default_base_ay}]: ")
    base_ay = ay_kontrol(base_ay_input if base_ay_input else default_base_ay)

    while True:
        try:
            miktar_input = input(f"\nMiktar (TL) [{default_miktar}]: ")
            miktar = float(miktar_input if miktar_input else default_miktar)
            if miktar > 0:
                break
            print("Lütfen pozitif bir miktar giriniz.")
        except ValueError:
            print("Lütfen geçerli bir miktar giriniz.")

    print("\nHedef tarihini giriniz:")
    while True:
        try:
            target_yil_input = input(f"Yıl (2017-2025) [{default_target_yil}]: ")
            target_yil = int(target_yil_input if target_yil_input else default_target_yil)
            if 2017 <= target_yil <= 2025:
                break
            print("Lütfen 2017 ile 2025 arasında bir yıl giriniz.")
        except ValueError:
            print("Lütfen geçerli bir yıl giriniz.")

    target_ay_input = input(f"Ay (1-12 veya ay ismi) [{default_target_ay}]: ")
    target_ay = ay_kontrol(target_ay_input if target_ay_input else default_target_ay)

    try:
        guncel_deger = guncel_degeri_hesapla(miktar, base_yil, base_ay, target_yil, target_ay)
        
        # Değişim yüzdesi hesaplama
        degisim = guncel_deger - miktar
        degisim_yuzdesi = (degisim / miktar) * 100

        print("\nSONUÇ:")
        print(f"{base_ay} {base_yil}'deki {miktar:,.2f} TL'nin")
        print(f"{target_ay} {target_yil}'deki karşılığı: {guncel_deger:,.2f} TL")

        if degisim_yuzdesi > 0:
            print(f"Artış Oranı: %{degisim_yuzdesi:.2f}")
        else:
            print(f"Düşüş Oranı: %{abs(degisim_yuzdesi):.2f}")

    except ValueError as e:
        print(f"\nHata: {e}")

if __name__ == "__main__":
    main()