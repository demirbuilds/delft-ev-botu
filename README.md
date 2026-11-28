# Delft oda bildirim botu

ROOM (roommatch.nl, DUWO) ve Plaza'da yeni bir **Delft** ilanı çıkınca Telegram'a mesaj atar.
Başvuru yapmaz, giriş yapmaz, şifre istemez. Sadece sitelerin herkese açık ilan listesini (JSON) okur.

## Kurulum (yaklaşık 10 dakika, bilgisayarına bir şey kurman gerekmiyor)

### 1. Telegram botu oluştur
1. Telegram'da **@BotFather**'a yaz, `/newbot` gönder, bir isim ver.
2. Verdiği **token**'ı bir yere kopyala (kimseyle paylaşma, Claude'a da yapıştırma).
3. Yeni botuna kendi hesabından bir mesaj gönder (ör. "merhaba").
4. Tarayıcıda `https://api.telegram.org/bot<TOKEN>/getUpdates` aç; çıkan yazıda `"chat":{"id": 123456789` kısmındaki sayı senin **chat id**'n.

### 2. GitHub'a koy
1. github.com'da yeni bir **public** repo aç (ör. `delft-ev-botu`). Public olunca GitHub Actions ücretsiz ve sınırsız; token gizli "secret" olarak saklandığı için görünmez.
2. Bu klasördeki dosyaları repoya yükle (`bot.py`, `README.md`, `.gitignore`, `.github/workflows/check.yml`).
3. Repo → **Settings → Secrets and variables → Actions → New repository secret**:
   - `TELEGRAM_BOT_TOKEN` = BotFather token'ı
   - `TELEGRAM_CHAT_ID` = chat id
4. (İsteğe bağlı) aynı sayfada **Variables** sekmesi:
   - `MAX_RENT` = kira üst sınırı, varsayılan `1100` (bu tutarın üstündeki ilanları bildirmez)
   - `CITIES` = ör. `Delft,Rijswijk` (varsayılan sadece Delft)
5. **Actions** sekmesi → "Delft ilan kontrolu" → **Run workflow**. Telegram'a "✅ Bot çalışıyor" mesajı gelmeli.

Bundan sonra her ~10 dakikada bir otomatik kontrol eder.

## Bilmen gerekenler
- "Seçim: ilk gelen alır" yazan ilanlarda (reactiedatum) hız önemli; bildirim gelince hemen başvur.
- "kayıt süresine göre" ilanlarda kayıt süresi uzun olan kazanır; yine de başvurmak bedava.
- GitHub zamanlanmış işleri bazen 5–15 dk geciktirir. Daha hızlısı gerekirse aynı `bot.py` bilgisayarında da çalışır: `python3 bot.py` (Python 3, ek paket yok).
- Botu durdurmak için: Actions → workflow → "Disable workflow".

## Yerelde deneme
```
DRY_RUN=1 python3 bot.py
```
Telegram'a göndermek yerine ekrana yazar.
