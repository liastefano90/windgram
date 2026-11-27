"""Sopralluogo: apre il punto su Meteo-Parapente, salva screenshot e posizione delle etichette."""
import json
import os

from playwright.sync_api import sync_playwright

URL = "https://meteo-parapente.com/v5/#/45.887,8.9134,14"
os.makedirs("debug", exist_ok=True)

# Cerca nel DOM le etichette delle ore (9h, 10h, ...) e delle quote (0, 500, ... 4000)
JS_LABELS = """
() => {
  const out = [];
  for (const el of document.querySelectorAll('*')) {
    if (el.children.length) continue;
    const t = (el.textContent || '').trim();
    if (/^\\d{1,2}h$/.test(t) || /^(0|500|1000|1500|2000|2500|3000|3500|4000)$/.test(t)) {
      const r = el.getBoundingClientRect();
      if (r.width && r.height) {
        out.push({t: t, x: r.x, y: r.y, w: r.width, h: r.height, tag: el.tagName});
      }
    }
  }
  return out;
}
"""


def snap(page, name):
    page.screenshot(path=f"debug/{name}.png")
    labels = page.evaluate(JS_LABELS)
    with open(f"debug/{name}_etichette.json", "w") as f:
        json.dump(labels, f, indent=1)
    with open(f"debug/{name}_url.txt", "w") as f:
        f.write(page.url + "\n")
    print(name, "- etichette trovate:", len(labels), "- url:", page.url)
    return labels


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
    page.wait_for_timeout(15000)

    a = snap(page, "A_apertura_diretta")

    # Se il windgram non si e' aperto da solo, prova a cliccare il centro della mappa
    if not any(l["t"] == "9h" for l in a):
        page.mouse.click(960, 540)
        page.wait_for_timeout(8000)
        snap(page, "B_dopo_click")

    with open("debug/testo_pagina.txt", "w") as f:
        f.write(page.inner_text("body")[:5000])

    browser.close()
