import requests
from bs4 import BeautifulSoup
import os
from dotenv import load_dotenv
import json
import google.generativeai as genai
import google.api_core.exceptions
import textwrap

# .env dosyasındaki değişkenleri yüklemek için
load_dotenv()

# --- CoinGecko Coin Listesini Yönetme ---
def load_coin_list():
    """
    Yerel coin listesi (coins.json) var mı diye kontrol eder. Yoksa API'den indirir.
    Bu, her çalıştırmada API'ye yüzlerce istek atmayı önler.
    """
    if os.path.exists('coins.json'):
        with open('coins.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    else:
        print("İlk çalıştırma, CoinGecko coin listesi indiriliyor... (Bu işlem bir kez yapılır)")
        try:
            url = 'https://api.coingecko.com/api/v3/coins/list'
            response = requests.get(url)
            response.raise_for_status()
            coin_list = response.json()
            with open('coins.json', 'w', encoding='utf-8') as f:
                json.dump(coin_list, f, ensure_ascii=False, indent=4)
            print("Coin listesi başarıyla indirildi ve 'coins.json' olarak kaydedildi.")
            return coin_list
        except requests.exceptions.RequestException as e:
            print(f"HATA: Coin listesi indirilemedi: {e}")
            return None

def select_coin_id(user_input, coin_list):
    """
    Kullanıcının girdisine uyan tüm olası coinleri bulur.
    Birden fazla eşleşme varsa, kullanıcıya seçtirir.
    """
    if not coin_list:
        return None
    
    search_term = user_input.lower()
    matches = []

    # Tüm potansiyel eşleşmeleri bul (sembol, isim veya id)
    for coin in coin_list:
        if (coin['symbol'].lower() == search_term or 
            coin['name'].lower() == search_term or 
            coin['id'].lower() == search_term):
            matches.append(coin)
    
    # Eşleşme durumlarını yönet
    if not matches:
        print(f"HATA: '{user_input}' ile eşleşen bir coin bulunamadı. Lütfen tekrar deneyin.")
        return None
    
    if len(matches) == 1:
        # Tek eşleşme varsa direkt onu döndür
        return matches[0]['id']
    
    # Birden fazla eşleşme varsa kullanıcıya seçtir
    print(f"\n'{user_input}' için birden fazla sonuç bulundu. Lütfen hangisini istediğinizi seçin:")
    
    # Olası karışıklığı önlemek için isimleri kısaltarak sırala
    matches.sort(key=lambda x: len(x['name']))

    for i, coin in enumerate(matches):
        print(f"  {i + 1}. {coin['name']} ({coin['symbol'].upper()})")
    
    while True:
        try:
            choice = int(input(f"Lütfen bir numara girin (1-{len(matches)}): "))
            if 1 <= choice <= len(matches):
                return matches[choice - 1]['id']
            else:
                print("Geçersiz numara. Lütfen listeden bir numara seçin.")
        except ValueError:
            print("Lütfen sadece bir numara girin.")


# --- 1. Dinamik Coin Verisi Çekme ---
def get_coin_data(coin_id):
    """
    Belirtilen coin_id'sine göre CoinGecko'dan temel piyasa verilerini çeker.
    Örnek: coin_id = 'bitcoin', 'ethereum', 'aster'
    """
    url = f'https://api.coingecko.com/api/v3/coins/{coin_id}'
    try:
        response = requests.get(url)
        response.raise_for_status()  # HTTP hatası varsa (404 gibi) hata fırlatır
        data = response.json()
        return {
            'name': data.get('name', 'Bilinmiyor'),
            'ticker': data.get('symbol', '').upper(),
            'price': data.get('market_data', {}).get('current_price', {}).get('usd', 0),
            'change24h': data.get('market_data', {}).get('price_change_percentage_24h', 0)
        }
    except requests.exceptions.RequestException as e:
        print(f"HATA: Coin verisi çekilirken bir sorun oluştu: {e}")
        return None

# --- 2. Coine Özel Haberleri Bulma ---
def get_coin_specific_news(coin_name):
    """
    Belirtilen coinin adını içeren haberleri RSS feed'den arar.
    Sadece başlıkları değil, açıklamaları da alır.
    """
    rss_url = 'https://www.kriptoparahaber.com/feed/'
    relevant_news = []
    try:
        response = requests.get(rss_url)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, features='xml')
        items = soup.find_all('item')
        
        for item in items:
            title = item.title.text
            description = item.description.text
            # Haber başlığında veya açıklamasında coin adı geçiyor mu diye kontrol et (büyük/küçük harf duyarsız)
            if coin_name.lower() in title.lower() or coin_name.lower() in description.lower():
                relevant_news.append(f"Başlık: {title}\nAçıklama: {description}\n")
        
        return relevant_news
    except requests.exceptions.RequestException as e:
        print(f"HATA: Haberler çekilirken bir sorun oluştu: {e}")
        return []

# --- 3. Gelişmiş Özetleme Fonksiyonları ---

def summarize_with_gemini(text, api_key):
    """Verilen metni Google Gemini Pro kullanarak özetler."""
    print(f"{'='*20}\n🤖 Google Gemini Pro kullanılıyor...\n{'='*20}")
    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel('gemini-1.5-pro-latest')
        
        prompt = (
            f"Aşağıdaki kripto para haber metinlerini analiz et. "
            f"Bu haberlerden yola çıkarak '{coin_name}' adlı kripto para birimi hakkındaki "
            f"önemli gelişmeleri, piyasa duyarlılığını (pozitif/negatif/nötr) ve olası gelecek beklentilerini "
            f"kısa ve anlaşılır bir Türkçe paragraf olarak özetle:\n\n{text_to_summarize}"
        )
        
        response = model.generate_content(prompt)
        return response.text
    except google.api_core.exceptions.ResourceExhausted as e:
        print(
            "HATA: Gemini API kota limitini aştınız. "
            "Lütfen Google AI Studio/Cloud projenizde ödeme planınızı kontrol edin veya bir süre bekleyip tekrar deneyin."
        )
        return "HATA_KOTA" # Fallback için özel hata kodu
    except Exception as e:
        print(f"HATA: Gemini API kullanılırken bir sorun oluştu: {e}")
        return "HATA_GENEL" # Fallback için özel hata kodu

def summarize_with_perplexity(text, api_key):
    """Verilen metni Perplexity AI kullanarak özetler."""
    print(f"{'='*20}\n🤖 Perplexity AI kullanılıyor...\n{'='*20}")
    url = 'https://api.perplexity.ai/chat/completions'
    headers = {
        'accept': 'application/json',
        'content-type': 'application/json',
        'Authorization': f'Bearer {api_key}'
    }
    
    prompt = (
        f"Aşağıdaki kripto para haber metinlerini analiz et ve '{coin_name}' özelindeki "
        f"önemli gelişmeleri, piyasa duyarlılığını (pozitif/negatif/nötr) ve gelecek beklentilerini "
        f"kısa, net bir Türkçe paragraf olarak özetle:\n\n{text_to_summarize}"
    )

    payload = {
        "model": "llama-3-sonar-small-32k-online",
        "messages": [{"role": "user", "content": prompt}]
    }

    try:
        response = requests.post(url, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()
        return data['choices'][0]['message']['content']
    except Exception as e:
        return f"HATA: Perplexity API kullanılırken bir sorun oluştu: {e}"

def summarize_with_openai(text, api_key):
    """Verilen metni OpenAI GPT kullanarak özetler."""
    print(f"{'='*20}\n🤖 OpenAI GPT kullanılıyor...\n{'='*20}")
    prompt = (
        f"Aşağıdaki kripto para haber metinlerini analiz et. "
        f"Bu haberlerden yola çıkarak '{coin_name}' adlı kripto para birimi hakkındaki "
        f"önemli gelişmeleri, piyasa duyarlılığını (pozitif/negatif/nötr) ve olası gelecek beklentilerini "
        f"kısa ve anlaşılır bir Türkçe paragraf olarak özetle:\n\n{text_to_summarize}"
    )

    url = 'https://api.openai.com/v1/chat/completions'
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {api_key}'
    }
    data = {
        'model': 'gpt-3.5-turbo',
        'messages': [{"role": "user", "content": prompt}],
        'temperature': 0.5
    }

    try:
        response = requests.post(url, headers=headers, json=data)
        response.raise_for_status()
        summary = response.json()['choices'][0]['message']['content']
        return summary
    except requests.exceptions.RequestException as e:
        return f"HATA: OpenAI API'sine bağlanırken bir sorun oluştu: {e}"
    except (KeyError, IndexError):
        return "HATA: OpenAI'den gelen yanıtta bir sorun var. Yanıt formatı beklenenden farklı."

def summarize_text(text_to_summarize, news_items):
    """Metni özetlemek için mevcut en iyi AI servisini seçer ve kullanır."""
    gemini_api_key = os.getenv("GEMINI_API_KEY")
    perplexity_api_key = os.getenv("PERPLEXITY_API_KEY")
    openai_api_key = os.getenv("OPENAI_API_KEY")

    if gemini_api_key:
        summary = summarize_with_gemini(text_to_summarize, gemini_api_key)
        if not summary.startswith("HATA"):
            return summary, news_items
        # Gemini başarısız olursa diğerlerini dene
        print("   -> Gemini başarısız oldu, başka bir servis deneniyor...")

    if perplexity_api_key:
        summary = summarize_with_perplexity(text_to_summarize, perplexity_api_key)
        if not summary.startswith("HATA"):
            return summary, news_items
        # Perplexity başarısız olursa diğerlerini dene
        print("   -> Perplexity başarısız oldu, başka bir servis deneniyor...")

    if openai_api_key:
        summary = summarize_with_openai(text_to_summarize, openai_api_key)
        if not summary.startswith("HATA"):
            return summary, news_items
        # OpenAI başarısız olursa diğerlerini dene
        print("   -> OpenAI başarısız oldu.")
    
    error_message = "HATA: Tüm AI servisleri denendi ancak hiçbiri başarılı olamadı. Lütfen API anahtarlarınızı ve kotalarınızı kontrol edin."
    return error_message, []

# --- Ana Program Akışı ---
if __name__ == "__main__":
    # Programın başında coin listesini yükle veya indir
    full_coin_list = load_coin_list()
    if not full_coin_list:
        print("Program sonlandırılıyor.")
        exit()

    # Kullanıcıdan Coin adını veya sembolünü al
    user_input = input("Hakkında bilgi almak istediğiniz coinin adını veya sembolünü girin (örn: 'BTC' veya 'Ethereum'): ")

    # Kullanıcının girdisine karşılık gelen ID'yi bul
    target_coin_id = select_coin_id(user_input, full_coin_list)

    # ID bulunduysa devam et
    if target_coin_id:
        # 1. Coin verisini çek
        coin_info = get_coin_data(target_coin_id)

        if coin_info:
            print("\n" + "="*50)
            print(f"📈 {coin_info['name']} ({coin_info['ticker']}) Güncel Bilgileri")
            print(f"   Fiyat: ${coin_info['price']:.4f}")
            print(f"   24s Değişim: {coin_info['change24h']:.2f}%")
            print("="*50)

            # 2. Coine özel haberleri çek
            print(f"\n🔍 {coin_info['name']} ile ilgili haberler aranıyor...")
            news_items = get_coin_specific_news(coin_info['name'])

            if not news_items:
                print(f"   -> Son haber akışında {coin_info['name']} ile ilgili bir haber bulunamadı.")
            else:
                print(f"   -> {len(news_items)} adet ilgili haber bulundu.")
                
                # 3. Haberleri birleştirip en uygun AI ile özetle
                full_news_text = "\n---\n".join(item['content'] for item in news_items)
                summary, news_for_print = summarize_text(full_news_text, news_items)
                
                print("\n" + "="*50)
                print("📰 YAPAY ZEKA HABER ÖZETİ")
                if summary.startswith("HATA"):
                    print(summary)
                else:
                    # Metni daha okunabilir hale getirmek için satırları böl
                    wrapped_summary = "\n".join(textwrap.wrap(summary, width=100))
                    print(wrapped_summary)

                    # Haber kaynaklarını yazdır
                    print("\n" + "-"*50)
                    print("🔗 KAYNAKLAR:")
                    for i, item in enumerate(news_for_print, 1):
                        print(f"  {i}. {item['title']}: {item['url']}")
                print("="*50)
