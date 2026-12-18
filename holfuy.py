"""Cattura la parte alta della pagina Holfuy e crea holfuy.png (600x800, grigi) per il Kindle.
Uso: python holfuy.py [debug] [url_alternativo]"""
import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageOps
from playwright.sync_api import sync_playwright

from genera import font, refresh_icon

URL = "https://holfuy.com/it/weather/1809"
PLACE = "Holfuy, Crap Sogn Gion"
KW, KH = 600, 800
TOP_MARGIN = 32        # fascia della barra di stato del Kindle
PAD = 51               # margine sinistro dell'etichetta (come nei windgram)
DSF = 3                # nitidezza della cattura
NCOL = 32              # colonne da mostrare (8 ore a 15 minuti)
TOP_W_CSS = 562        # larghezza del blocco rosa+caselle, a partire dal bordo sinistro della tabella
GAP = 14

JS_RECTS = """
() => {
  const sx = window.scrollX, sy = window.scrollY;
  const R = e => { const b = e.getBoundingClientRect();
                   return {l: b.left + sx, r: b.right + sx, t: b.top + sy, b: b.bottom + sy}; };
  const tabs = [...document.querySelectorAll('table')].filter(
      t => /Velocit/.test(t.innerText) && /Tempo/.test(t.innerText));
  if (!tabs.length) return {errore: 'tabella non trovata'};
  const t = tabs[0];
  const cells = [...t.rows[0].cells].map(c => R(c));
  const findText = s => {
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) { if (w.currentNode.nodeValue.trim().startsWith(s)) return R(w.currentNode.parentElement); }
    return null;
  };
  const tit = findText('Crap Sogn Gion');
  let pannello = tit ? tit.l - 20 : null;
  if (tit) {
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) {
      if (w.currentNode.nodeValue.trim().startsWith('Crap Sogn Gion')) {
        let e = w.currentNode.parentElement;
        while (e && e !== document.body) {
          const b = R(e);
          if (b.l < tit.l - 5) { pannello = b.l; break; }
          e = e.parentElement;
        }
        break;
      }
    }
  }
  let info = null;
  if (tit) {
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) {
      if (w.currentNode.nodeValue.trim() === 'INFO') {
        const b = R(w.currentNode.parentElement);
        if (Math.abs(b.t - tit.t) < 20 && b.l > tit.l + 300) { info = b; break; }
      }
    }
  }
  return {tabella: R(t), celle: cells, titolo: tit, medie: findText('Medie'), pannello: pannello, info: info};
}
"""

JS_HIDE_RIGHT = """
([x1, y0, y1]) => {
  let n = 0;
  for (const e of document.querySelectorAll('body *')) {
    const b = e.getBoundingClientRect();
    const l = b.left + scrollX, t = b.top + scrollY;
    if (l >= x1 - 1 && t >= y0 - 4 && b.bottom + scrollY <= y1 + 4) { e.style.visibility = 'hidden'; n++; }
  }
  return n;
}
"""


def chiudi_cookie(page):
    for testo in ("Required only", "Solo necessari", "Accept all"):
        try:
            page.get_by_text(testo, exact=True).first.click(timeout=3000)
            print("cookie chiusi con:", testo)
            return
        except Exception:
            pass
    print("banner cookie non trovato (forse già assente)")


def scatta(page, l, t, r, b):
    page.screenshot(path="/tmp/_c.png", clip={"x": l, "y": t, "width": r - l, "height": b - t})
    im = Image.open("/tmp/_c.png").convert("L")
    return ImageOps.autocontrast(im, cutoff=1)


def cattura(debug):
    url = sys.argv[2] if len(sys.argv) > 2 else URL
    with sync_playwright() as p:
        kw = {}
        if os.environ.get("CHROME_PATH"):
            kw["executable_path"] = os.environ["CHROME_PATH"]
        browser = p.chromium.launch(**kw)
        ctx = browser.new_context(viewport={"width": 1920, "height": 1300}, device_scale_factor=DSF,
                                  locale="it-IT", timezone_id="Europe/Rome")
        page = ctx.new_page()
        page.goto(url, wait_until="load", timeout=60000)
        page.wait_for_timeout(5000)
        chiudi_cookie(page)
        page.wait_for_timeout(6000)
        g = page.evaluate(JS_RECTS)
        print(json.dumps(g))
        if "errore" in g:
            raise SystemExit(g["errore"])
        tab, celle, tit, med = g["tabella"], g["celle"], g["titolo"], g["medie"]
        if not tit or not med:
            raise SystemExit("titolo o riga 'Medie' non trovati")
        lab, dati = celle[0], celle[1:][-NCOL:]
        if len(dati) < 2:
            raise SystemExit("poche colonne")
        half = (len(dati) + 1) // 2
        x0 = g["pannello"]
        x1 = g["info"]["l"] - 12 if g.get("info") else x0 + TOP_W_CSS - 12
        y0, y1 = tit["t"] - 3, med["t"] - 2
        page.evaluate(JS_HIDE_RIGHT, [x1, y0, y1])
        if debug:
            page.screenshot(path="debug_holfuy/pagina_1920.png", full_page=False)
        top = scatta(page, x0, y0, x1, y1)
        ya, yb = tab["t"] - 1, tab["b"] + 1
        A = scatta(page, lab["l"] - 1, ya, dati[half - 1]["r"] + 1, yb)
        lbl = scatta(page, lab["l"] - 1, ya, lab["r"], yb)
        part = scatta(page, dati[half]["l"], ya, dati[-1]["r"] + 1, yb)
        B = Image.new("L", (lbl.width + part.width, lbl.height), 255)
        B.paste(lbl, (0, 0))
        B.paste(part, (lbl.width, 0))
        browser.close()
    return top, A, B


def componi(top, A, B):
    s = KW / max(top.width, A.width, B.width)
    blocchi = [im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS) for im in (top, A, B)]
    canvas = Image.new("L", (KW, KH), 255)
    d = ImageDraw.Draw(canvas)
    # etichetta: simbolo aggiorna + ora (Europe/Rome) + luogo
    when = datetime.now(ZoneInfo("Europe/Rome")).strftime("%H:%M")
    ICON, cy = 22, TOP_MARGIN + 14
    canvas.paste(refresh_icon(ICON), (PAD, cy - ICON // 2))
    tf, lf = font(18), font(22)
    d.text((PAD + ICON + 6, cy), when, fill=0, font=tf, anchor="lm")
    tw = d.textlength(when, font=tf)
    d.text((PAD + ICON + 6 + tw + 14, cy), PLACE, fill=0, font=lf, anchor="lm")
    y = TOP_MARGIN + 28 + 6
    for i, im in enumerate(blocchi):
        if y + im.height > KH:
            print("attenzione: contenuto oltre il bordo inferiore")
        canvas.paste(im, ((KW - im.width) // 2, y))
        y += im.height + GAP
        if i == 1:
            d.line([(8, y - GAP // 2), (KW - 8, y - GAP // 2)], fill=0, width=1)
    return canvas


if __name__ == "__main__":
    debug = len(sys.argv) > 1 and sys.argv[1] == "debug"
    if debug:
        os.makedirs("debug_holfuy", exist_ok=True)
    img = componi(*cattura(debug))
    img.save("holfuy.png")
    print("salvato holfuy.png", img.size)
