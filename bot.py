#!/usr/bin/env python3
"""Delft oda bildirim botu: ROOM (roommatch.nl / DUWO) ve Plaza'da yeni Delft
ilani cikinca Telegram'dan haber verir. Basvuru YAPMAZ, sadece bildirir.

Ortam degiskenleri:
  TELEGRAM_BOT_TOKEN  BotFather'dan alinan token
  TELEGRAM_CHAT_ID    Mesajin gidecegi sohbet id'si
  CITIES              Virgulle sehirler (varsayilan: Delft)
  MAX_RENT            Istege bagli, toplam kira ust siniri (EUR)
  STATE_FILE          Gorulen ilanlar dosyasi (varsayilan: seen.json)
  DRY_RUN=1           Telegram'a gondermek yerine ekrana yazar
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

SOURCES = [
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

MODEL_TR = {
    "reactiedatum": "ilk gelen alır (hızlı ol!)",
    "inschrijfduur": "kayıt süresine göre",
    "hospiteren": "hospiteren (ev arkadaşları seçer)",
    "hospitereninschrijfduur": "hospiteren + kayıt süresi",
    "loting": "kura",
}

UA = "Mozilla/5.0 (delft-oda-bildirim; kisisel kullanim)"


def http_get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch_all(src, limit=100):
    items, page = [], 0
    while True:
        q = urllib.parse.urlencode({
            "limit": limit, "locale": "en_GB", "page": page,
            "sort": "-publicationDate",
        })
        j = http_get_json(f"{src['api']}?{q}")
        items += j.get("data", [])
        meta = j.get("_metadata", {})
        page += 1
        if page >= meta.get("page_count", 1) or page > 20:
            return items
        time.sleep(1)


def city_of(x):
    return ((x.get("city") or {}).get("name") or x.get("gemeenteGeoLocatieNaam") or "").strip()


def is_relevant(x, cities, max_rent):
    if city_of(x).lower() not in cities:
        return False
    dt = x.get("dwellingType") or {}
    if dt.get("categorie") == "voorVoertuig":  # park yeri vb.
        return False
    if (x.get("rentBuy") or "Huur") != "Huur":
        return False
    if max_rent and (x.get("totalRent") or 0) > max_rent:
        return False
    return True


def fmt(src, x):
    addr = " ".join(p for p in [x.get("street"), x.get("houseNumber"), x.get("houseNumberAddition")] if p)
    model = ((x.get("model") or {}).get("modelCategorie") or {}).get("code", "")
    if model == "reactiedatum":
        head = f"⚡⚡ <b>DİREKT KİRALAMA – İLK GELEN ALIR – {src['name']}</b>\nHemen başvur!"
    else:
        head = f"🏠 <b>Yeni ilan – {src['name']}</b>"
    lines = [
        head,
        f"{addr}, {city_of(x)}",
        f"💶 €{x.get('totalRent')} / ay" + (f"  ·  {x['areaDwelling']} m²" if x.get("areaDwelling") else ""),
    ]
    dt = (x.get("dwellingType") or {}).get("localizedName")
    if dt:
        lines.append(f"Tip: {dt}")
    if model:
        lines.append(f"Seçim: {MODEL_TR.get(model, model)}")
    if x.get("availableFromDate"):
        lines.append(f"Müsait: {x['availableFromDate'][:10]}")
    if x.get("closingDate"):
        lines.append(f"Son başvuru: {x['closingDate'][:16].replace('T', ' ')} (UTC)")
    lines.append(src["detail"].format(urlKey=x.get("urlKey", x.get("id"))))
    return "\n".join(lines)


def send(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if os.environ.get("DRY_RUN") or not token or not chat:
        print("---\n" + text)
        return
    data = urllib.parse.urlencode({
        "chat_id": chat, "text": text, "parse_mode": "HTML",
        "disable_web_page_preview": "false",
    }).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data)
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()
    time.sleep(1)


def main():
    cities = {c.strip().lower() for c in os.environ.get("CITIES", "Delft").split(",") if c.strip()}
    max_rent = float(os.environ["MAX_RENT"]) if os.environ.get("MAX_RENT") else None
    state_file = os.environ.get("STATE_FILE", "seen.json")
    try:
        with open(state_file) as f:
            seen = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        seen = None  # ilk calisma

    first_run = seen is None
    seen = seen or {}
    new_msgs, current, errors = [], 0, []
    for src in SOURCES:
        try:
            items = fetch_all(src)
        except Exception as e:  # bir site cokerse digerine devam
            errors.append(f"{src['name']}: {e}")
            continue
        for x in items:
            if not is_relevant(x, cities, max_rent):
                continue
            current += 1
            key = f"{src['name']}:{x.get('id')}"
            if key not in seen:
                seen[key] = x.get("publicationDate") or ""
                if not first_run:
                    new_msgs.append(fmt(src, x))

    if first_run:
        send(f"✅ Bot çalışıyor. Şu an {', '.join(sorted(c.title() for c in cities))} için {current} ilan açık; "
             "bundan sonra yalnızca YENİ ilanları bildireceğim.")
    for m in new_msgs:
        send(m)
    for e in errors:
        print("HATA:", e, file=sys.stderr)

    with open(state_file, "w") as f:
        json.dump(seen, f, indent=0, sort_keys=True)
    print(f"{current} uygun ilan, {len(new_msgs)} yeni, {len(errors)} hata")
    if len(errors) == len(SOURCES):
        sys.exit(1)


if __name__ == "__main__":
    main()
