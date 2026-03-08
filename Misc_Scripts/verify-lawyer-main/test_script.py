#!/usr/bin/env python3
"""
Test script for lawyer verification
"""

import asyncio
import sys
sys.path.insert(0, '.')

from verify_lawyer.core import search_lawyers, verify_lawyer


async def test_search():
    print("=" * 60)
    print("TEST: İstanbul barosunda 'AHMET' isimli avukatları arama")
    print("=" * 60)
    
    result = await search_lawyers(
        name="AHMET",
        baro_id="34",
        verbose=True
    )
    
    print(f"\n✅ Toplam {result['count']} sonuç bulundu\n")
    
    # İlk 5 sonucu göster
    for i, lawyer in enumerate(result['results'][:5], 1):
        print(f"{i}. {lawyer['ad']} {lawyer['soyad']}")
        print(f"   {lawyer['baro']} - Sicil: {lawyer['sicil']}")
        print()


async def test_verify():
    print("\n" + "=" * 60)
    print("TEST: Belirli bir avukatı doğrulama")
    print("=" * 60)
    
    result = await verify_lawyer(
        name="MEHMET",
        surname="YILMAZ",
        baro_id="34",
        verbose=True
    )
    
    if result['exists']:
        print(f"\n✅ BULUNDU: {result['ad']} {result['soyad']}")
        print(f"   {result['baro']} - {result['sicil']}")
    else:
        print("\n❌ BULUNAMADI")


if __name__ == "__main__":
    print("\n🔍 Avukat Arama ve Doğrulama Testi\n")
    
    # Sadece arama testini çalıştır
    asyncio.run(test_search())
    
    # İsteğe bağlı: Doğrulama testini de çalıştır
    # asyncio.run(test_verify())

