from yt_dlp import YoutubeDL
import os # os modülünü import et

channel_url = 'https://www.youtube.com/channel/UCqHdbxdjV9qyZLPX2kroHbg'

# Betik adından türetilmiş sonuçlar için klasör oluştur
SCRIPT_NAME = os.path.splitext(os.path.basename(__file__))[0]
RESULTS_DIR = f"{SCRIPT_NAME}_results"
os.makedirs(RESULTS_DIR, exist_ok=True)

# Çıktı dosyasının tam yolu
output_file_path = os.path.join(RESULTS_DIR, "video_links.txt")

ydl_opts = {
    'extract_flat': True,
    'skip_download': True,
}

with YoutubeDL(ydl_opts) as ydl:
    info = ydl.extract_info(channel_url, download=False)

    # Tüm bulunan girişleri kontrol edelim
    print(f"[INFO] Toplam video sayısı: {len(info.get('entries', []))}")

    with open(output_file_path, "w", encoding="utf-8") as f: # Güncellenmiş yolu kullan
        for entry in info['entries']:
            if 'id' in entry:
                video_id = entry['id']
                if not video_id.startswith("UC"):  # Kanal ID'lerini dışla
                    video_url = f"https://www.youtube.com/watch?v={video_id}"
                    print(video_url)
                    f.write(video_url + "\n")
