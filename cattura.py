"""Apre il punto su Meteo-Parapente e salva uno screenshot 1920x1080 per ogni giorno disponibile.

Produce: full_0.png ... full_N.png (giorno 0 = oggi), label_0.txt ... (es. 'sab 28º'), days.txt (quanti giorni), ora.txt (ora della cattura) e quota.txt (quota del punto, se disponibile).
"""
import re
from datetime import datetime

from playwright.sync_api import sync_playwright

URL = "https://meteo-parapente.com/v5/#/46.8344,9.2157,17"   # decollo di Laax
PLACE_NAME = "Laax"           # scritta nell'etichetta del windgram
MAX_DAYS = 5                  # il sito ne offre 5 (oggi + 4); se ne cambia il numero basta alzare questo
NEXT_DAY = (1601, 1051)       # doppia freccia 'giorno successivo' (viewport 1920x1080)
LABEL_RE = re.compile(r"\b([a-zà]{3} \d{1,2}º) - \d{1,2}:\d{2}")


def read_label(page):
    m = LABEL_RE.search(page.inner_text("body"))
    return m.group(1) if m else ""


def utm32(lat_deg, lon_deg):
    """Latitudine/longitudine (WGS84) -> coordinate UTM fuso 32N (EPSG:32632), in metri."""
    import math
    a = 6378137.0
    f = 1 / 298.257223563
    k0 = 0.9996
    lat, lon, lon0 = math.radians(lat_deg), math.radians(lon_deg), math.radians(9)
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    N = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    T = math.tan(lat) ** 2
    C = ep2 * math.cos(lat) ** 2
    A = math.cos(lat) * (lon - lon0)
    M = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * lat
             - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * lat)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * lat)
             - (35 * e2 ** 3 / 3072) * math.sin(6 * lat))
    x = k0 * N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep2) * A ** 5 / 120) + 500000
    y = k0 * (M + N * math.tan(lat) * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A ** 4 / 24
                                       + (61 - 58 * T + T * T + 600 * C - 330 * ep2) * A ** 6 / 720))
    return x, y


def quota_punto():
    """Quota (m) del punto scelto nell'URL.

    Ordine: 1) quota_manuale.txt (se esiste: quota verificata dall'utente, vince su tutto);
            2) Regione Lombardia, modello del terreno a 5 m (DTM5) - solo dentro la Lombardia;
            3) EU-DEM 25 m (OpenTopoData);   4) Copernicus 90 m (Open-Meteo).
    Tutte le fonti vengono stampate (per confrontarle nei messaggi dell'esecuzione); vale la prima che risponde.
    Se nulla e' disponibile restituisce None e il windgram viene generato senza la riga del decollo.
    """
    import json
    import math
    import os
    import urllib.parse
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

    def lombardia5():
        x, y = utm32(lat, lon)
        # il servizio copre solo la Lombardia (estensione in UTM 32N)
        if not (460001 <= x <= 692666 and 4944901 <= y <= 5166901):
            raise ValueError("punto fuori dall'estensione del servizio")
        geom = json.dumps({"x": round(x, 2), "y": round(y, 2), "spatialReference": {"wkid": 32632}})
        q = urllib.parse.urlencode({"geometry": geom, "geometryType": "esriGeometryPoint",
                                    "returnGeometry": "false", "returnCatalogItems": "false", "f": "json"})
        url = "https://www.cartografia.servizirl.it/arcgis2/rest/services/BaseMap/DTM5_RL_img/ImageServer/identify?" + q
        with urllib.request.urlopen(url, timeout=25) as r:
            data = json.load(r)
        val = data.get("value")
        if val in (None, "", "NoData"):
            raise ValueError(f"nessun valore nel servizio ({str(data)[:120]})")
        return float(val)

    d = 0.00018                                    # circa 20 m in latitudine
    dl = d / max(0.2, abs(math.cos(math.radians(lat))))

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
    for nome, f in [("Lombardia DTM 5 m", lombardia5), ("EU-DEM 25 m", eudem25), ("Copernicus 90 m", copernicus90)]:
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
    with open("luogo.txt", "w") as f:
        f.write(PLACE_NAME)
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
