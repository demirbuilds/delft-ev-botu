# Delft oda bildirim botu

ROOM (roommatch.nl, DUWO; geçici/short stay kiralamalar dahil) ve Plaza'da yeni bir **Delft** ilanı ya da boş oda çıkınca Telegram'a mesaj atar. Her mesajda TU Delft EEMCS binasına tahmini bisiklet süresi yazar; 15 dk ve altı ⭐ ile işaretlenir.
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

GitHub'ın kendi zamanlayıcısı yaklaşık 15 dakikada bir çalıştırır, ama sık sık gecikir. Güvenilir 5 dakikalık kontrol için 3. adımı yap.

### 3. 5 dakikada bir tetikleme (cron-job.org, ücretsiz)
**a) GitHub'da sadece bu repo için bir anahtar (token) oluştur**
1. [Fine-grained token sayfası](https://github.com/settings/personal-access-tokens/new) → Token name: `cron-job`, Expiration: 90 days (ya da istediğin süre).
2. **Repository access** → *Only select repositories* → `delft-ev-botu`.
3. **Permissions → Repository permissions → Actions** → *Read and write*. Başka hiçbir izin verme.
4. **Generate token** → çıkan `github_pat_...` değerini kopyala. Bu token sadece bu reponun Actions'ını çalıştırabilir.

**b) cron-job.org'da iş oluştur**
1. [cron-job.org](https://console.cron-job.org/signup) üzerinde ücretsiz hesap aç, giriş yap → **Create cronjob**.
2. URL: `https://api.github.com/repos/demirbuilds/delft-ev-botu/actions/workflows/check.yml/dispatches`
3. Execution schedule: **Every 5 minutes**.
4. **Advanced** sekmesi:
   - Request method: **POST**
   - Headers (her biri ayrı satır):
     - `Authorization` = `Bearer github_pat_...` (kendi token'ın)
     - `Accept` = `application/vnd.github+json`
     - `User-Agent` = `cron-job`
   - Request body: `{"ref":"main"}`
5. **Create** → sonra **Test run**: cevap `204` ise tamam. GitHub Actions sekmesinde yeni bir çalışma görünür.

Token süresi dolunca (ör. 90 gün) aynı adımlarla yenisini oluşturup cron-job.org'daki başlığı güncelle.

## Bilmen gerekenler
- Xior desteği kodda var ama varsayılan olarak kapalı: Xior'un sitesi GitHub sunucularını bot koruması (Cloudflare) ile engelliyor ve bot bunu atlatmaz. Kendi bilgisayarında `XIOR=1 python3 bot.py` ile çalışır.
- Bisiklet süresi kuş uçuşu mesafeden tahmin edilir, gerçek rota birkaç dakika farklı olabilir.
- "Seçim: ilk gelen alır" yazan ilanlarda (reactiedatum) hız önemli; bildirim gelince hemen başvur.
- "kayıt süresine göre" ilanlarda kayıt süresi uzun olan kazanır; yine de başvurmak bedava.
- GitHub zamanlanmış işleri bazen 5–15 dk geciktirir. Daha hızlısı gerekirse aynı `bot.py` bilgisayarında da çalışır: `python3 bot.py` (Python 3, ek paket yok).
- Botu durdurmak için: Actions → workflow → "Disable workflow".

## Yerelde deneme
```
DRY_RUN=1 python3 bot.py
```
Telegram'a göndermek yerine ekrana yazar.
