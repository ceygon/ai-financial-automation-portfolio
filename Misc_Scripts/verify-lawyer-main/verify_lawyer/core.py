"""
Core functionality for lawyer verification and search
"""

import asyncio
import json
from playwright.async_api import async_playwright


async def search_lawyers(
    name: str = None,
    sicil: str = None,
    surname: str = None,
    baro_id: str = "0",
    tip: str = "Avukat",
    verbose: bool = True
):
    """
    Search for lawyers and return all matching results

    Args:
        name: First name
        sicil: Registration number
        surname: Last name
        baro_id: Bar Association ID (0=all, 34=Istanbul, 6=Ankara, 35=Izmir)
        tip: Type ("Avukat" or "Stajyer")
        verbose: Print progress messages

    Returns:
        dict: {'count': int, 'results': [{'baro': str, 'sicil': str, 'ad': str, 'soyad': str}]}
    """
    # Parse name if surname not provided
    if name and not surname and ' ' in name:
        parts = name.rsplit(' ', 1)
        name = parts[0]
        surname = parts[1]

    async with async_playwright() as p:
        try:
            # Launch browser with headless=False but positioned off-screen
            browser = await p.chromium.launch(
                headless=False,
                args=['--window-position=-2400,-2400', '--window-size=1,1']
            )
            context = await browser.new_context()
            page = await context.new_page()

            if verbose:
                print("🔍 Sayfaya bağlanılıyor...")

            # Navigate to the page
            await page.goto("https://www.barobirlik.org.tr/AvukatArama", wait_until='networkidle')
            
            if verbose:
                print("⏳ Cloudflare kontrol ediliyor (10 saniye)...")
            await asyncio.sleep(10)  # Wait for Cloudflare

            if verbose:
                print("📝 Form dolduruluyor...")

            # Fill form fields
            await page.fill('input[name="ad"]', name if name else '')
            await page.fill('input[name="soyad"]', surname if surname else '')
            await page.fill('input[name="barosicil"]', sicil if sicil else '')
            await page.select_option('select[name="baroId"]', value=baro_id)
            
            if verbose:
                print("🚀 Arama başlatılıyor...")
            
            # Click the search button
            await page.click(f'button[type="submit"][name="tip"][value="{tip}"]')
            
            if verbose:
                print("⏳ Sonuçlar bekleniyor...")
            await asyncio.sleep(5)

            # Extract results
            result = await page.evaluate('''() => {
                var table = document.querySelector('table.table-bordered');
                if (!table) return JSON.stringify({count: 0, results: []});
                var tbody = table.querySelector('tbody');
                if (!tbody) return JSON.stringify({count: 0, results: []});
                var rows = tbody.querySelectorAll('tr');
                if (rows.length === 0) return JSON.stringify({count: 0, results: []});

                var results = [];
                for (var i = 0; i < rows.length; i++) {
                    var cells = rows[i].querySelectorAll('td');
                    if (cells.length >= 5) {
                        results.push({
                            baro: cells[1].textContent.trim(),
                            sicil: cells[2].textContent.trim(),
                            ad: cells[3].textContent.trim(),
                            soyad: cells[4].textContent.trim()
                        });
                    }
                }
                return JSON.stringify({count: results.length, results: results});
            }''')

            await browser.close()
            return json.loads(result)

        except Exception as e:
            if verbose:
                print(f"❌ Hata: {str(e)}")
            return {'count': 0, 'results': []}


async def verify_lawyer(
    name: str,
    sicil: str = None,
    surname: str = None,
    baro_id: str = "34",
    tip: str = "Avukat",
    verbose: bool = True
):
    """
    Verify if a specific lawyer exists

    Args:
        name: First name or full name
        sicil: Registration number
        surname: Last name
        baro_id: Bar Association ID (default: 34 for Istanbul)
        tip: Type ("Avukat" or "Stajyer")
        verbose: Print progress messages

    Returns:
        dict: {'exists': bool, 'baro': str, 'sicil': str, 'ad': str, 'soyad': str} or {'exists': False}
    """
    results = await search_lawyers(
        name=name,
        sicil=sicil,
        surname=surname,
        baro_id=baro_id,
        tip=tip,
        verbose=verbose
    )

    if results['count'] > 0:
        first = results['results'][0]
        return {
            'exists': True,
            'baro': first['baro'],
            'sicil': first['sicil'],
            'ad': first['ad'],
            'soyad': first['soyad']
        }

    return {'exists': False}
