import asyncio
import sys
sys.path.insert(0, '.')

from verify_lawyer.core import search_lawyers, verify_lawyer

# Örnek 1: Tek avukat doğrulama
async def verify_example():
    result = await verify_lawyer(
        name="MEHMET",
        surname="YILMAZ",
        sicil="12345",
        baro_id="34"
    )

    if result['exists']:
        print(f"✅ Bulundu: {result['ad']} {result['soyad']}")
        print(f"Baro: {result['baro']}")
        print(f"Sicil: {result['sicil']}")
    else:
        print("❌ Bulunamadı")

    return result

# Örnek 2: Birden fazla avukat arama
async def search_example():
    results = await search_lawyers(
        name="MEHMET",
        baro_id="34",
        verbose=True  # İlerleme mesajlarını göster
    )

    print(f"\nToplam {results['count']} avukat bulundu\n")

    for lawyer in results['results'][:10]:  # İlk 10 sonuç
        print(f"- {lawyer['ad']} {lawyer['soyad']} (Sicil: {lawyer['sicil']})")

    return results

# Çalıştırma
if __name__ == "__main__":
    print("=" * 60)
    print("Avukat Doğrulama Testi")
    print("=" * 60)
    
    # Doğrulama örneği
    result = asyncio.run(verify_example())

    print("\n" + "=" * 60)
    print("Avukat Arama Testi")
    print("=" * 60)
    
    # Arama örneği
    results = asyncio.run(search_example())

