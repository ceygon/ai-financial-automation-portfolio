import pandas as pd
import json
import os
from datetime import datetime
import numpy as np

"""
🏦 TL MEVDUAT vs USDC ARBİTRAJ HESAPLAYICI 🏦

Bu program, TL mevduat yatırımı ile USDC arbitraj yatırımı arasında 
karşılaştırma yaparak hangi yatırımın daha avantajlı olduğunu hesaplar.

📊 HESAPLANAN DEĞERLER:

1. TL MEVDUAT GETİRİSİ:
   - Günlük bileşik faiz hesaplaması (30 gün)
   - %17.5 stopaj vergisi düşülür
   - Net getiri hesaplanır

2. USDC ARBİTRAJ GETİRİSİ:
   - TL'yi USD'ye çevirme (mevcut kur ile)
   - USD yıllık getiri oranı (varsayılan %6.56)
   - 30 günlük getiri hesaplama
   - Farklı kur senaryolarında USD'yi tekrar TL'ye çevirme

3. KARŞILAŞTIRMA:
   - Her iki yatırımın sonuçları karşılaştırılır
   - Hangi yatırımın daha avantajlı olduğu belirlenir
   - Farklı faiz ve kur senaryoları analiz edilir

📈 GİRDİ PARAMETRELERİ:
- Günlük net TL faiz oranı (%)
- Başlangıç miktarı (TRY)
- Şu anki USD/TRY kuru
- USD yıllık getiri oranı (%)

📋 ÇIKTI:
- Farklı faiz ve kur senaryolarında karşılaştırma tablosu
- Her senaryoda hangi yatırımın avantajlı olduğu
- TL ve USD yatırımlarının sonuçları
- İki yatırım arasındaki fark

💡 KULLANIM AMACI:
Bu program, yatırımcıların TL mevduat ile USDC arbitraj arasında
karar vermelerine yardımcı olmak için geliştirilmiştir.
"""

# Ayarları kaydetmek için dosya yolu
SETTINGS_FILE = "Tablo yapan/son_ayarlar.json"

def ayarlari_yukle():
    """Son kullanılan ayarları yükle"""
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    
    # Varsayılan ayarlar
    return {
        "gunluk_faiz_yuzdesi": 0.10,
        "baslangic_miktar": 100000,
        "usd_try_baslangic": 40.7,
        "usd_yillik_getiri": 6.56,
        "son_guncelleme": None
    }

def ayarlari_kaydet(ayarlar):
    """Ayarları dosyaya kaydet"""
    ayarlar["son_guncelleme"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
        with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
            json.dump(ayarlar, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"Ayarlar kaydedilemedi: {e}")

def kullanici_girisi_al():
    """Kullanıcıdan güncellenmiş ayarları al"""
    ayarlar = ayarlari_yukle()
    
    print("\n" + "="*60)
    print("🏦 TL MEVDUAT vs USDC ARBİTRAJ HESAPLAYICI 🏦")
    print("="*60)
    
    if ayarlar["son_guncelleme"]:
        print(f"📅 Son güncelleme: {ayarlar['son_guncelleme']}")
        print("💡 Enter'a basarak önceki değerleri kullanabilirsiniz\n")
    
    # Günlük faiz oranı girişi
    while True:
        try:
            faiz_girisi = input(f"📈 Günlük net TL faiz oranı (%) [Önceki: {ayarlar['gunluk_faiz_yuzdesi']:.3f}%]: ").strip()
            
            if faiz_girisi == "":
                gunluk_faiz = ayarlar['gunluk_faiz_yuzdesi']
                print(f"✅ Önceki değer kullanılıyor: {gunluk_faiz:.3f}%")
            else:
                gunluk_faiz = float(faiz_girisi)
                if gunluk_faiz <= 0:
                    print("❌ Faiz oranı 0'dan büyük olmalıdır!")
                    continue
                ayarlar['gunluk_faiz_yuzdesi'] = gunluk_faiz
            break
        except ValueError:
            print("❌ Lütfen geçerli bir sayı girin!")
    
    # Başlangıç miktar girişi
    while True:
        try:
            miktar_girisi = input(f"💰 Başlangıç miktarı (TRY) [Önceki: {ayarlar['baslangic_miktar']:,}]: ").strip()
            
            if miktar_girisi == "":
                baslangic_miktar = ayarlar['baslangic_miktar']
                print(f"✅ Önceki değer kullanılıyor: {baslangic_miktar:,} TRY")
            else:
                baslangic_miktar = float(miktar_girisi)
                if baslangic_miktar <= 0:
                    print("❌ Başlangıç miktarı 0'dan büyük olmalıdır!")
                    continue
                ayarlar['baslangic_miktar'] = baslangic_miktar
            break
        except ValueError:
            print("❌ Lütfen geçerli bir sayı girin!")
    
    # USD/TRY başlangıç kuru girişi
    while True:
        try:
            kur_girisi = input(f"💱 Şu anki USD/TRY kuru [Önceki: {ayarlar['usd_try_baslangic']}]: ").strip()
            
            if kur_girisi == "":
                usd_try_baslangic = ayarlar['usd_try_baslangic']
                print(f"✅ Önceki değer kullanılıyor: {usd_try_baslangic}")
            else:
                usd_try_baslangic = float(kur_girisi)
                if usd_try_baslangic <= 0:
                    print("❌ Kur 0'dan büyük olmalıdır!")
                    continue
                ayarlar['usd_try_baslangic'] = usd_try_baslangic
            break
        except ValueError:
            print("❌ Lütfen geçerli bir sayı girin!")
    
    # USD yıllık getiri girişi
    while True:
        try:
            getiri_girisi = input(f"📊 USD yıllık getiri oranı (%) [Önceki: {ayarlar['usd_yillik_getiri']}%]: ").strip()
            
            if getiri_girisi == "":
                usd_yillik_getiri = ayarlar['usd_yillik_getiri']
                print(f"✅ Önceki değer kullanılıyor: {usd_yillik_getiri}%")
            else:
                usd_yillik_getiri = float(getiri_girisi)
                if usd_yillik_getiri < 0:
                    print("❌ Getiri oranı negatif olamaz!")
                    continue
                ayarlar['usd_yillik_getiri'] = usd_yillik_getiri
            break
        except ValueError:
            print("❌ Lütfen geçerli bir sayı girin!")
    
    # Ayarları kaydet
    ayarlari_kaydet(ayarlar)
    
    return {
        'gunluk_faiz': gunluk_faiz / 100,  # Yüzdeyi ondalığa çevir
        'baslangic_miktar': baslangic_miktar,
        'usd_try_baslangic': usd_try_baslangic,
        'usd_yillik_getiri': usd_yillik_getiri / 100  # Yüzdeyi ondalığa çevir
    }

def hesapla_1_aylik_getiri(baslangic_try, gunluk_tl_faiz, usd_try_baslangic, usd_yillik_getiri=0.0656, ay_gun=30):
    """Bir aylık getiri hesapla"""
    # TL mevduat net getirisi (bileşik) - Stopaj zaten düşülmüş net faiz
    tl_son = baslangic_try * ((1 + gunluk_tl_faiz) ** ay_gun)
    
    # USD arbitraj
    usd_miktar = baslangic_try / usd_try_baslangic
    usd_son = usd_miktar * (1 + usd_yillik_getiri * ay_gun / 365)
    
    return tl_son, usd_son

def varyasyon_tablosu(baslangic_try, gunluk_faiz, usd_try_baslangic, usd_yillik_getiri):
    """Farklı kur senaryoları için tablo oluştur"""
    # Kur varyasyonları (verdiğiniz kurdan başlayarak sadece artış)
    kur_varyasyonlari = []
    for i in range(0, 41, 2):  # %0'dan %40'a kadar %2'lik adımlarla
        kur = usd_try_baslangic * (1 + i/100)
        kur_varyasyonlari.append(kur)
    
    data = []
    mevcut_faiz = gunluk_faiz
    
    print(f"🔍 Debug: Başlangıç faizi: {mevcut_faiz*100:.3f}%")
    print(f"🔍 Debug: gunluk_faiz değeri: {gunluk_faiz*100:.3f}%")
    
    # Her faiz oranı için tüm kur varyasyonlarını hesapla
    faiz_sayaci = 0
    for faiz_adim in range(100):  # 100 adım (0.100'den 0.001'e kadar)
        mevcut_faiz = gunluk_faiz - (faiz_adim * 0.001)
        print(f"🔍 Debug: Adım {faiz_adim}, hesaplanan faiz: {mevcut_faiz*100:.3f}%")
        if mevcut_faiz < 0.0001:  # %0.01'den küçükse dur (0.001 yerine 0.0001)
            print(f"🔍 Debug: Faiz {mevcut_faiz*100:.3f}% < 0.01%, döngü bitiyor")
            break
            
        print(f"🔍 Debug: Hesaplanan faiz: {mevcut_faiz*100:.3f}% (İterasyon: {faiz_sayaci})")
        
        for kur in kur_varyasyonlari:
            tl_son, usd_son = hesapla_1_aylik_getiri(
                baslangic_try, mevcut_faiz, usd_try_baslangic, usd_yillik_getiri
            )
            usd_try_son = usd_son * kur
            
            # Kar/zarar hesaplama
            tl_kar_zarar = tl_son - baslangic_try
            usdc_kar_zarar = usd_try_son - baslangic_try
            
            fark = usd_try_son - tl_son
            avantaj = "🟢 USDC Arbitraj" if fark > 0 else "🔴 TL Mevduat"
            
            data.append({
                "Günlük Net Faiz (%)": round(mevcut_faiz*100, 3),
                "USD/TRY Kuru": round(kur, 2),
                "Edinilen Kar/Zarar (TRY)": f"{round(tl_kar_zarar, 2):,}",
                "Vade Sonu Toplam (TRY)": f"{round(tl_son, 2):,}",
                "USDC Sonu (TRY)": f"{round(usd_try_son, 2):,}",
                "Fark (TRY)": f"{round(fark, 2):,}",
                "Avantajlı Senaryo": avantaj
            })
        
        faiz_sayaci += 1
        print(f"🔍 Debug: Sonraki faiz: {(mevcut_faiz - 0.001)*100:.3f}%")
    
    print(f"🔍 Debug: Toplam {len(data)} satır oluşturuldu")
    df = pd.DataFrame(data)
    return df

def main():
    """Ana program"""
    try:
        # Kullanıcıdan ayarları al
        ayarlar = kullanici_girisi_al()
        
        print("\n" + "="*80)
        print("📊 HESAPLAMA SONUÇLARI")
        print("="*80)
        
        # Tabloyu oluştur ve göster
        tablo = varyasyon_tablosu(
            ayarlar['baslangic_miktar'],
            ayarlar['gunluk_faiz'],
            ayarlar['usd_try_baslangic'],
            ayarlar['usd_yillik_getiri']
        )
        
        # Tabloyu güzelleştir
        pd.set_option('display.max_columns', None)
        pd.set_option('display.width', None)
        pd.set_option('display.max_colwidth', None)
        
        # Tabloyu renklendirerek göster
        print("\n" + "="*120)
        print("📊 DETAYLI KARŞILAŞTIRMA TABLOSU")
        print("="*120)
        
        # Başlık satırı
        headers = ["Günlük Net Faiz (%)", "USD/TRY Kuru", "Edinilen Kar/Zarar (TRY)", 
                  "Vade Sonu Toplam (TRY)", "USDC Sonu (TRY)", "Fark (TRY)", "Avantajlı Senaryo"]
        
        # Başlık formatı
        header_format = "{:>12} {:>12} {:>20} {:>20} {:>18} {:>15} {:>20}"
        print(header_format.format(*headers))
        print("-" * 120)
        
        # Veri satırları - sayfalama ile
        satir_sayisi = len(tablo)
        sayfa_boyutu = 50  # Her sayfada 50 satır
        
        for sayfa in range(0, satir_sayisi, sayfa_boyutu):
            print(f"\n📄 Sayfa {sayfa//sayfa_boyutu + 1} (Toplam {satir_sayisi} satır)")
            print("-" * 120)
            
            for i in range(sayfa, min(sayfa + sayfa_boyutu, satir_sayisi)):
                row = tablo.iloc[i]
                
                # Renk kodları
                if "🟢" in str(row['Avantajlı Senaryo']):
                    color_start = "\033[92m"  # Yeşil
                    color_end = "\033[0m"
                elif "🔴" in str(row['Avantajlı Senaryo']):
                    color_start = "\033[91m"  # Kırmızı
                    color_end = "\033[0m"
                else:
                    color_start = ""
                    color_end = ""
                
                # Satır formatı
                row_format = "{:>12.3f} {:>12.2f} {:>20} {:>20} {:>18} {:>15} {:>20}"
                formatted_row = row_format.format(
                    row['Günlük Net Faiz (%)'],
                    row['USD/TRY Kuru'],
                    row['Edinilen Kar/Zarar (TRY)'],
                    row['Vade Sonu Toplam (TRY)'],
                    row['USDC Sonu (TRY)'],
                    row['Fark (TRY)'],
                    row['Avantajlı Senaryo']
                )
                
                print(f"{color_start}{formatted_row}{color_end}")
            
            # Son sayfa değilse devam etmek için bekle
            if sayfa + sayfa_boyutu < satir_sayisi:
                input("\n⏸️  Devam etmek için Enter'a basın...")
        
        print("-" * 120)
        
        print("\n" + "="*80)
        print("✅ Hesaplama tamamlandı!")
        print("💾 Ayarlarınız kaydedildi. Bir dahaki sefere Enter'a basarak aynı değerleri kullanabilirsiniz.")
        print("="*80)
        
    except KeyboardInterrupt:
        print("\n\n❌ Program kullanıcı tarafından durduruldu.")
    except Exception as e:
        print(f"\n❌ Bir hata oluştu: {e}")

if __name__ == "__main__":
    main()
