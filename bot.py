#!/usr/bin/env python3
"""Delft oda bildirim botu.

ROOM (roommatch.nl / DUWO), Plaza ve Xior'da Delft icin yeni ilan / bos oda
cikinca Telegram'dan haber verir. Basvuru YAPMAZ, giris yapmaz, sadece bildirir.

Ortam degiskenleri:
  TELEGRAM_BOT_TOKEN  BotFather'dan alinan token
  TELEGRAM_CHAT_ID    Mesajin gidecegi sohbet id'si
  CITIES              Virgulle sehirler (varsayilan: Delft)
  MAX_RENT            Istege bagli, toplam kira ust siniri (EUR)
  STATE_FILE          Gorulen ilanlar dosyasi (varsayilan: seen.json)
  DRY_RUN=1           Telegram'a gondermek yerine ekrana yazar
  MAX_BIKE_MIN        Istege bagli, EEMCS'e en fazla bu kadar dk bisiklet
  XIOR=1              Xior Delft sayfalarini da izle (GitHub'da engelleniyor)
"""
import html
import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request

# TU Delft EEMCS binasi (Mekelweg 4)
CAMPUS = (51.99898, 4.37357)
CAMPUS_NAME = "EEMCS"
STAR_MINUTES = 15
OUTAGE_ALERT_SEC = 3600

ZIG_SOURCES = [
    {
        "name": "ROOM (DUWO)",
        "api": "https://roommatching-aanbodapi.zig365.nl/api/v1/actueel-aanbod",
        "detail": "https://www.roommatch.nl/en/offerings/to-rent/details/{urlKey}",
    },
    {
        "name": "Plaza",
        "api": "https://mosaic-plaza-aanbodapi.zig365.nl/api/v1/actueel-aanbod",
        "detail": "https://plaza.newnewnew.space/aanbod/huurwoningen/details/{urlKey}",
    },
]

XIOR_CITY = "https://www.xiorstudenthousing.eu/nl/netherlands/delft/"

MODEL_TR = {
    "reactiedatum": "ilk gelen alır (hızlı ol!)",
    "inschrijfduur": "kayıt süresine göre",
    "hospiteren": "hospiteren (ev arkadaşları seçer)",
    "hospitereninschrijfduur": "hospiteren + kayıt süresi",
    "loting": "kura",
}

UA = "Mozilla/5.0 (delft-oda-bildirim; kisisel kullanim)"


# ---------------------------------------------------------------- yardimcilar

def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def bike_minutes(lat, lng):
    """Kus ucusu mesafe x 1.35 yol katsayisi, 15 km/s ortalama hizla tahmin."""
    if not lat or not lng:
        return None
    la1, lo1, la2, lo2 = map(math.radians, (float(lat), float(lng), *CAMPUS))
    d = 2 * 6371 * math.asin(math.sqrt(
        math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))
    return max(1, round(d * 1.35 / 15 * 60))


def bike_line(lat, lng):
    m = bike_minutes(lat, lng)
    if m is None:
        return None, None
    return m, f"🚲 {CAMPUS_NAME}'e ~{m} dk bisiklet (tahmini)"


# ---------------------------------------------------------- ROOM ve Plaza (ZIG)

def zig_fetch_all(src, limit=100):
    items, page = [], 0
    while True:
        q = urllib.parse.urlencode({"limit": limit, "locale": "en_GB", "page": page, "sort": "-publicationDate"})
        j = json.loads(http_get(f"{src['api']}?{q}"))
        items += j.get("data", [])
        page += 1
        if page >= j.get("_metadata", {}).get("page_count", 1) or page > 20:
            return items
        time.sleep(1)


def city_of(x):
    return ((x.get("city") or {}).get("name") or x.get("gemeenteGeoLocatieNaam") or "").strip()


def norm(t):
    return re.sub(r"[^a-z]", "", (t or "").lower())


PRIORITY_STREETS = {norm(t) for t in os.environ.get("PRIORITY_STREETS", "Van Embdenstraat").split(",") if t.strip()}


def is_priority(x):
    """Hedef sokak: kira/bisiklet filtresine takilmadan her zaman bildirilir."""
    return norm(x.get("street")) in PRIORITY_STREETS


def zig_relevant(x, cities, max_rent, max_bike=None):
    if city_of(x).lower() not in cities:
        return False
    if (x.get("dwellingType") or {}).get("categorie") == "voorVoertuig":  # park yeri vb.
        return False
    if is_priority(x):
        return True
    if max_bike:
        m = bike_minutes(x.get("latitude"), x.get("longitude"))
        if m is not None and m > max_bike:
            return False
    if (x.get("rentBuy") or "Huur") != "Huur":
        return False
    if max_rent and (x.get("totalRent") or 0) > max_rent:
        return False
    return True


def zig_message(src, x):
    addr = " ".join(p for p in [x.get("street"), x.get("houseNumber"), x.get("houseNumberAddition")] if p)
    model = ((x.get("model") or {}).get("modelCategorie") or {}).get("code", "")
    mins, bike = bike_line(x.get("latitude"), x.get("longitude"))
    if is_priority(x):
        head = f"🎯🎯 <b>HEDEF SOKAK: {x.get('street')} – {src['name']}</b>\nHemen bak!"
    elif model == "reactiedatum":
        head = f"⚡⚡ <b>DİREKT KİRALAMA – İLK GELEN ALIR – {src['name']}</b>\nHemen başvur!"
    else:
        head = f"🏠 <b>Yeni ilan – {src['name']}</b>"
    if mins is not None and mins <= STAR_MINUTES:
        head = "⭐ " + head
    lines = [head, f"{addr}, {city_of(x)}",
             f"💶 €{x.get('totalRent')} / ay" + (f"  ·  {x['areaDwelling']} m²" if x.get("areaDwelling") else "")]
    if bike:
        lines.append(bike)
    dt = (x.get("dwellingType") or {}).get("localizedName")
    if dt:
        lines.append(f"Tip: {dt}")
    if model:
        lines.append(f"Seçim: {MODEL_TR.get(model, model)}")
    if x.get("tijdelijkVerhuur"):
        till = (x.get("availableTillDate") or "")[:10]
        lines.append("⏳ Geçici kiralama" + (f" ({till} tarihine kadar)" if till else ""))
    if x.get("availableFromDate"):
        lines.append(f"Müsait: {x['availableFromDate'][:10]}")
    if x.get("closingDate"):
        lines.append(f"Son başvuru: {x['closingDate'][:16].replace('T', ' ')} (UTC)")
    lines.append(src["detail"].format(urlKey=x.get("urlKey", x.get("id"))))
    return "\n".join(lines)


def zig_source(src, cities, max_rent, max_bike=None):
    """(anahtar, durum, mesaj) listesi dondurur."""
    out = []
    for x in zig_fetch_all(src):
        if zig_relevant(x, cities, max_rent, max_bike):
            out.append((f"{src['name']}:{x.get('id')}", "open", zig_message(src, x)))
    return out


# ---------------------------------------------------------------------- Xior
# Xior'un bos oda sorgusu Cloudflare korumasinin arkasinda; onu ATLATMIYORUZ.
# Sadece herkese acik residence sayfalarini okuyup oda tipinin durumunu
# ("No rooms available" <-> "Controleer beschikbaarheid") izliyoruz.

def strip_tags(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()


def xior_residences(city_html):
    urls = sorted(set(re.findall(
        r'href="(https://www\.xiorstudenthousing\.eu/nl/netherlands/delft/[a-z0-9-]+-student-accommodation/)"',
        city_html)))
    coords = {}
    for m in re.finditer(r'Delft\+-\+([A-Za-z+]+)/@([\d.]+),([\d.]+)', city_html):
        coords[m.group(1).replace("+", " ").lower()] = (m.group(2), m.group(3))
    return urls, coords


def xior_rooms(page_html):
    rooms = []
    for block in page_html.split('class="rooms-slider-block"')[1:]:
        block = block.split("rooms-disclaimer")[0]
        name = re.search(r"<h3[^>]*>(.*?)</h3>", block, re.S)
        price = re.search(r"€\s?([\d.,]+)", block)
        rid = re.search(r'data-room-id="(\d+)"', block)
        area = re.search(r"(\d[\d-]*)\s*m<sup>2", block)
        rooms.append({
            "name": strip_tags(name.group(1)) if name else "Oda",
            "price": price.group(1) if price else "?",
            "area": area.group(1) if area else None,
            "id": rid.group(1) if rid else None,
            "open": "No rooms available" not in block,
            "partner_only": "exclusively reserved for partner universities" in block,
        })
    return rooms


def xior_source(cities, max_rent):
    if "delft" not in cities:
        return []
    city_html = http_get(XIOR_CITY)
    urls, coords = xior_residences(city_html)
    out = []
    for url in urls:
        time.sleep(1)
        slug = url.rstrip("/").split("/")[-1].replace("-student-accommodation", "")
        res_name = slug.replace("-", " ").title()
        lat, lng = coords.get(slug.replace("-", " "), (None, None))
        for i, r in enumerate(xior_rooms(http_get(url))):
            try:
                price = float(r["price"].replace(".", "").replace(",", "."))
            except ValueError:
                price = 0
            if max_rent and price > max_rent:
                continue
            key = f"Xior:{slug}:{r['id'] or r['name'] + str(i)}"
            if not r["open"] or r["partner_only"]:
                out.append((key, "closed", None))
                continue
            mins, bike = bike_line(lat, lng)
            head = f"🏢 <b>Xior – oda açıldı olabilir</b>"
            if mins is not None and mins <= STAR_MINUTES:
                head = "⭐ " + head
            lines = [head, f"{res_name} · {r['name']}" + (f" · {r['area']} m²" if r["area"] else ""),
                     f"💶 €{r['price']}'dan başlayan / ay (+ servis ücretleri)"]
            if bike:
                lines.append(bike)
            lines.append("Sayfada 'Controleer beschikbaarheid' ile müsaitliğe bak.")
            lines.append(url)
            out.append((key, "open", "\n".join(lines)))
    return out


# -------------------------------------------------------------------- Telegram

def send(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if os.environ.get("DRY_RUN") or not token or not chat:
        print("---\n" + text)
        return
    data = urllib.parse.urlencode({"chat_id": chat, "text": text, "parse_mode": "HTML",
                                   "disable_web_page_preview": "false"}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data)
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()
    time.sleep(1)


# ------------------------------------------------------------------------ ana

def main():
    cities = {c.strip().lower() for c in os.environ.get("CITIES", "Delft").split(",") if c.strip()}
    max_rent = float(os.environ["MAX_RENT"]) if os.environ.get("MAX_RENT") else None
    max_bike = float(os.environ["MAX_BIKE_MIN"]) if os.environ.get("MAX_BIKE_MIN") else None
    state_file = os.environ.get("STATE_FILE", "seen.json")
    try:
        with open(state_file) as f:
            seen = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        seen = None
    first_run = seen is None
    seen = seen or {}

    sources = [(s["name"], (lambda s=s: zig_source(s, cities, max_rent, max_bike))) for s in ZIG_SOURCES]
    # Xior, GitHub sunucularini Cloudflare ile engelliyor (403). Kendi bilgisayarinda
    # calistirirsan XIOR=1 ile acabilirsin.
    if os.environ.get("XIOR") == "1":
        sources.append(("Xior", lambda: xior_source(cities, max_rent)))

    new_msgs, current, errors = [], 0, []
    for name, fn in sources:
        # Xior ilk kez eklendiyse sessizce kaydet (mevcut odalar icin spam atma)
        silent = first_run or not any(k.startswith(name + ":") for k in seen)
        try:
            items = fn()
        except Exception as e:  # bir site cokerse digerine devam
            errors.append(f"{name}: {e}")
            continue
        for key, status, msg in items:
            if status == "open":
                current += 1
            prev = seen.get(key)
            # eski format: deger tarih string'i idi -> "open" say
            prev_status = None if prev is None else (prev if prev in ("open", "closed") else "open")
            if status == "open" and prev_status != "open" and not silent:
                new_msgs.append(msg)
            seen[key] = status

    if first_run:
        send(f"✅ Bot çalışıyor. Şu an {', '.join(sorted(c.title() for c in cities))} için {current} açık ilan var; "
             "bundan sonra yalnızca YENİ ilanları bildireceğim.")
    for m in new_msgs:
        send(m)
    for e in errors:
        print("HATA:", e, file=sys.stderr)

    # Sitelerin gecici cokmesi normal; her seferinde "basarisiz" maili yerine
    # 1 saatten uzun surerse Telegram'dan bir kez haber ver, duzelince yine haber ver.
    now = time.time()
    if len(errors) == len(sources):
        since = seen.setdefault("_outage_since", now)
        if now - since > OUTAGE_ALERT_SEC and not seen.get("_outage_alerted"):
            send("⚠️ ROOM/Plaza siteleri 1 saattir yanıt vermiyor. Bot denemeye devam ediyor; "
                 "düzelince haber vereceğim.")
            seen["_outage_alerted"] = True
    else:
        if seen.get("_outage_alerted"):
            send("✅ Siteler tekrar yanıt veriyor, bot normal çalışmaya döndü.")
        seen.pop("_outage_since", None)
        seen.pop("_outage_alerted", None)

    with open(state_file, "w") as f:
        json.dump(seen, f, indent=0, sort_keys=True)
    print(f"{current} açık ilan, {len(new_msgs)} yeni bildirim, {len(errors)} hata")


if __name__ == "__main__":
    main()
