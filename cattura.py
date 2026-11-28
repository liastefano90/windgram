"""Apre il punto su Meteo-Parapente e salva uno screenshot 1920x1080 per ogni giorno disponibile.

Produce: full_0.png ... full_N.png (giorno 0 = oggi), label_0.txt ... (es. 'sab 28º'), days.txt (quanti giorni) e ora.txt (ora della cattura).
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
