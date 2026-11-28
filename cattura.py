"""Apre il punto su Meteo-Parapente e salva uno screenshot 1920x1080 per ogni giorno disponibile.

Produce: full_0.png ... full_N.png (giorno 0 = oggi), label_0.txt ... (es. 'sab 28º'), days.txt (quanti giorni), ora.txt (ora della cattura) e quota.txt (quota del punto, se disponibile).
"""
import re
from datetime import datetime

from playwright.sync_api import sync_playwright

URL = "https://meteo-parapente.com/v5/#/45.887,8.9134,14"
MAX_DAYS = 5                  # il sito ne offre 5 (oggi + 4); se ne cambia il numero basta alzare questo
NEXT_DAY = (1601, 1051)       # doppia freccia 'giorno successivo' (viewport 1920x1080)
LABEL_RE = re.compile(r"\b([a-zà]{3} \d{1,2}º) - \d{1,2}:\d{2}")


def read_label(page):
    m = LABEL_RE.search(page.inner_text("body"))
    return m.group(1) if m else ""


def quota_punto():
    """Quota (m) del punto scelto nell'URL.

    Ordine: 1) file quota_manuale.txt (se esiste, e' la quota verificata dall'utente e vince su tutto);
            2) EU-DEM 25 m (OpenTopoData);  3) Copernicus 90 m (Open-Meteo).
    Per EU-DEM legge anche 4 punti a circa 20 m di distanza e stampa la differenza: se e' grande, la quota
    del punto e' poco affidabile (pendio ripido o cresta). Le fonti vengono stampate tutte, per confrontarle.
    Se nulla e' disponibile restituisce None e il windgram viene generato senza la riga del decollo.
    """
    import json
    import os
    import urllib.request

    if os.path.exists("quota_manuale.txt"):
        try:
            v = round(float(open("quota_manuale.txt").read().strip().replace(",", ".")))
            print(f"quota da quota_manuale.txt: {v} m (verificata dall'utente)")
            return v
        except ValueError:
            print("quota_manuale.txt presente ma non valido: lo ignoro")

    m = re.search(r"#/(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)", URL)
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    d = 0.00018                                    # circa 20 m in latitudine
    dl = d / max(0.2, abs(__import__("math").cos(__import__("math").radians(lat))))

    def eudem25():
        pts = [(lat, lon), (lat + d, lon), (lat - d, lon), (lat, lon + dl), (lat, lon - dl)]
        loc = "|".join(f"{a},{b}" for a, b in pts)
        with urllib.request.urlopen(f"https://api.opentopodata.org/v1/eudem25m?locations={loc}", timeout=25) as r:
            vals = [float(x["elevation"]) for x in json.load(r)["results"]]
        print(f"  EU-DEM, punto + 4 vicini (~20 m): {[round(v) for v in vals]}, differenza max {round(max(vals) - min(vals))} m")
        return vals[0]

    def copernicus90():
        with urllib.request.urlopen(f"https://api.open-meteo.com/v1/elevation?latitude={lat}&longitude={lon}", timeout=20) as r:
            return float(json.load(r)["elevation"][0])

    scelta = None
    for nome, f in [("EU-DEM 25 m", eudem25), ("Copernicus 90 m", copernicus90)]:
        try:
            v = round(f())
            print(f"quota da {nome}: {v} m")
            if scelta is None:
                scelta = v
        except Exception as e:
            print(f"quota da {nome}: non disponibile ({e})")
    return scelta


with sync_playwright() as p:
    browser = p.chromium.launch(
        args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
    )
    ctx = browser.new_context(
        viewport={"width": 1920, "height": 1080},
        locale="it-IT",
        timezone_id="Europe/Rome",
    )
    page = ctx.new_page()
    page.goto(URL, wait_until="load", timeout=60000)
    # il windgram e' pronto quando compare la riga delle raffiche al suolo
    page.wait_for_selector("text=Raffiche al suolo", timeout=60000)
    page.wait_for_timeout(6000)

    # ora (italiana) alla quale sono stati letti i dati: finisce nell'etichetta del windgram
    try:
        from zoneinfo import ZoneInfo
        ora = datetime.now(ZoneInfo("Europe/Rome")).strftime("%H:%M")
    except Exception:
        ora = datetime.now().strftime("%H:%M")
    with open("ora.txt", "w") as f:
        f.write(ora)
    print("ora cattura:", ora)

    quota = quota_punto()
    if quota is not None:
        with open("quota.txt", "w") as f:
            f.write(str(quota))
    print("quota decollo (m):", quota)

    labels = []
    for n in range(MAX_DAYS):
        label = read_label(page)
        if n > 0 and label == labels[-1]:
            print(f"giorno {n}: l'etichetta non cambia ({label}), mi fermo")
            break
        page.screenshot(path=f"full_{n}.png")
        with open(f"label_{n}.txt", "w") as f:
            f.write(label)
        labels.append(label)
        print(f"giorno {n}: {label}")
        if n < MAX_DAYS - 1:
            page.mouse.click(*NEXT_DAY)
            page.wait_for_timeout(7000)

    browser.close()

with open("days.txt", "w") as f:
    f.write(str(len(labels)))
print("giorni salvati:", len(labels))
