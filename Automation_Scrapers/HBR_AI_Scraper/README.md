# HBR Türkiye Full-Text Scraper + AI Özetleyici/Analizleyici

Bu proje, **HBR Türkiye** konu sayfalarındaki (örn. Yapay Zekâ) içerikleri **sayfa sayfa** dolaşarak bulur, her makalenin **tam metnini** makale sayfasına girerek çıkarır ve ardından **Gemini API veya OpenAI** ile:

- Yönetim (IT/Business) perspektifinden analiz
- Sosyolojik perspektiften analiz
- 300–400 kelime civarında detaylı “Executive Summary”
- 3–5 adet sunumda kullanılabilecek alıntı / veri noktası
- Kategorilendirme:  
  `[Stratejik Yönetim, İnsani Yetkinlikler, Operasyonel Verimlilik, Ajantik Sistemler, Sektörel Çözümler]`

çıktılarını üretir ve **kategori klasörlerine Markdown** olarak arşivler.

## Kurulum

```bash
cd HBR_AI_Scraper
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

## Yapılandırma (.env)

`.env.example` dosyasını `.env` olarak kopyalayın ve anahtarları doldurun.

- Gemini kullanacaksanız: `AI_PROVIDER=gemini` ve `GEMINI_API_KEY=...`
- OpenAI kullanacaksanız: `AI_PROVIDER=openai` ve `OPENAI_API_KEY=...`

## Çalıştırma

Örnek: Yapay Zekâ konusu 1–3. sayfalar arası:

```bash
python -m hbr_ai_scraper --topic-path "/konu/yapay-zeka" --start-page 1 --end-page 3
```

Sadece linkleri topla (AI çalıştırmadan):

```bash
python -m hbr_ai_scraper --topic-path "/konu/yapay-zeka" --start-page 1 --end-page 2 --no-ai
```

## Çıktı

- Markdown dosyaları: `output/<kategori>/...md`
- SQLite arşiv DB: `data/scraper.db`
- Log dosyası: `scraping_log.txt`

## Notlar

- Siteye saygı için her HTTP isteği arasında **2 saniye bekleme** vardır.
- Aynı URL tekrar işlenmez (SQLite üzerinden “processed” takibi yapılır).
- İçerik çıkarımı öncelikle sayfadaki `<article>` etiketi üzerinden yapılır; bulunamazsa yedek seçiciler denenir.

