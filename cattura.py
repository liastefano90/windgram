"""Apre il punto su Meteo-Parapente e salva lo screenshot 1920x1080 in full.png."""
from playwright.sync_api import sync_playwright

URL = "https://meteo-parapente.com/v5/#/45.887,8.9134,14"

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
    page.screenshot(path="full.png")
    browser.close()

print("screenshot salvato: full.png")
