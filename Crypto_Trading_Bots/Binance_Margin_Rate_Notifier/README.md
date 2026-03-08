# Binance Margin Faiz Oranı Bildirim Botu

Bu betik, Binance API'sini kullanarak belirtilen bir varlığın (örn. USDC) marjin borçlanma faiz oranını saatlik olarak kontrol eder. Eğer oran, belirlenen bir eşiğin altına düşerse, Telegram üzerinden bir bildirim gönderir.

## Kurulum

1.  **Gerekli Kütüphaneleri Yükleyin:**
    ```bash
    pip install -r requirements.txt
    ```

2.  **Yapılandırma Dosyasını Düzenleyin:**
    `config.ini` dosyasını açın ve aşağıdaki alanları kendi bilgilerinizle doldurun:
    -   `[binance]` bölümüne Binance API anahtarınızı ve gizli anahtarınızı girin. API anahtarlarınızın marjin bilgisi okuma yetkisine sahip olduğundan emin olun.
    -   `[telegram]` bölümüne Telegram botunuzun token'ını ve bildirimlerin gönderileceği `chat_id`'yi girin.
    -   `[settings]` bölümünde, izlemek istediğiniz varlığı (`asset`), bildirim gönderilecek faiz oranı eşiğini (`threshold_rate`) ve kontrol aralığını saat cinsinden (`check_interval_hours`) belirleyebilirsiniz.

3.  **Betiği Çalıştırın:**
    ```bash
    python binance_margin_rate_notifier.py
    ```

## Nasıl Çalışır?

-   Betik, `config.ini` dosyasından ayarları okuyarak başlar.
-   `check_interval_hours` ile belirtilen saat aralığında bir döngüye girer.
-   Her döngüde, Binance API'sinin `/sapi/v1/margin/interestRateHistory` uç noktasını kullanarak `asset` için en güncel günlük faiz oranını çeker.
-   Çekilen faiz oranı, `threshold_rate` ile belirtilen eşik değerinden düşükse, Telegram botu aracılığıyla `chat_id`'ye bir bildirim mesajı gönderir.
-   Bu işlem, betik durdurulana kadar devam eder.

## Notlar

-   Telegram bot token'ı almak için @BotFather ile konuşun.
-   Telegram `chat_id`'nizi öğrenmek için @userinfobot gibi botları kullanabilirsiniz.
-   Binance API anahtarlarınızı dikkatli bir şekilde saklayın ve kimseyle paylaşmayın.
