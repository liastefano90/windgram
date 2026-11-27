"""Sopralluogo giorni: clicca la doppia freccia 'giorno successivo' e salva uno screenshot per giorno."""
import os
import re

from playwright.sync_api import sync_playwright

URL = "https://meteo-parapente.com/v5/#/45.887,8.9134,14"
MAX_CLICK = 9                 # quanti giorni avanti provare al massimo
NEXT_DAY = (1601, 1051)       # doppia freccia a destra (viewport 1920x1080)
LABEL_RE = re.compile(r"\b([a-zà]{3} \d{1,2}º) - (\d{1,2}:\d{2})")

os.makedirs("debug_giorni", exist_ok=True)


def label(page):
    m = LABEL_RE.search(page.inner_text("body"))
    return m.group(1) if m else None


with sync_playwright() as p:
    browser = p.chromium.launch(
        args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
    )
    ctx = browser.new_context(viewport={"width": 1920, "height": 1080},
                              locale="it-IT", timezone_id="Europe/Rome")
    page = ctx.new_page()
    page.goto(URL, wait_until="load", timeout=60000)
    page.wait_for_selector("text=Raffiche al suolo", timeout=60000)
    page.wait_for_timeout(6000)

    seen = []
    for n in range(MAX_CLICK + 1):
        lab = label(page)
        page.screenshot(path=f"debug_giorni/giorno_{n}.png")
        print(f"giorno {n}: etichetta = {lab}")
        seen.append(lab)
        if n > 0 and lab == seen[n - 1]:
            print("l'etichetta non cambia piu': fine dei giorni disponibili (o clic fuori bersaglio)")
            break
        page.mouse.click(*NEXT_DAY)
        page.wait_for_timeout(7000)

    browser.close()

with open("debug_giorni/riepilogo.txt", "w") as f:
    f.write("\n".join(f"{i}: {s}" for i, s in enumerate(seen)) + "\n")
print("fatto")
