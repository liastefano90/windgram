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
PLACE = "Crap Sogn Gion"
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
  const boxOf = s => {
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) {
      if (w.currentNode.nodeValue.trim().startsWith(s)) {
        let e = w.currentNode.parentElement, best = e;
        while (e.parentElement && e.parentElement !== document.body) {
          const b = R(e.parentElement);
          if (b.r - b.l > 200 || b.b - b.t > 140) break;
          e = e.parentElement; best = e;
        }
        return R(best);
      }
    }
    return null;
  };
  const bxs = ['Vento ora', 'Vento tendenza', 'Vento avg', 'Vento giornaliero'].map(boxOf).filter(x => x);
  let caselle = null;
  if (bxs.length) {
    caselle = {l: Math.min(...bxs.map(b => b.l)), r: Math.max(...bxs.map(b => b.r)),
               t: Math.min(...bxs.map(b => b.t)), b: Math.max(...bxs.map(b => b.b))};
  }
  return {tabella: R(t), celle: cells, titolo: tit, medie: findText('Medie'), pannello: pannello, info: info, caselle: caselle};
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


def scatta(page, l, t, r, b, grigio=True):
    page.screenshot(path="/tmp/_c.png", clip={"x": l, "y": t, "width": r - l, "height": b - t})
    im = Image.open("/tmp/_c.png").convert("RGB")
    if not grigio:
        return im
    return ImageOps.autocontrast(im.convert("L"), cutoff=1)


def rosa_bianca(im):
    """Nella rosa dei venti le fette verdi diventano bianche; numero e freccia (verde chiaro) diventano neri."""
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            gr = g - max(r, b)
            if gr >= 40:
                px[x, y] = (0, 0, 0) if g > 170 else (255, 255, 255)
            elif gr >= 12:
                if g > 170:
                    px[x, y] = (40, 40, 40)
                else:
                    t = (gr - 12) / 28.0
                    px[x, y] = (round(r + (255 - r) * t), round(g + (255 - g) * t), round(b + (255 - b) * t))
            elif r < 30 and b < 30 and 30 <= g < 100:
                px[x, y] = (0, 0, 0)
    return im


def inizio_foto(blocco, w_max, start):
    """Prima riga (dall'alto) in cui comincia la foto: sotto la barra bianca con il titolo."""
    g = blocco.convert("L").crop((0, 0, w_max, blocco.height))
    for y in range(max(start, 0), g.height):
        riga = g.crop((0, y, g.width, y + 1))
        if sum(riga.tobytes()) / g.width < 200:
            return y
    return max(start, 0)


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
        if debug:
            with open("debug_holfuy/rects.json", "w") as f:
                json.dump(g, f)
        if "errore" in g:
            raise SystemExit(g["errore"])
        tab, celle, tit, med, cas = g["tabella"], g["celle"], g["titolo"], g["medie"], g.get("caselle")
        if not tit or not med:
            raise SystemExit("titolo o riga 'Medie' non trovati")
        lab, dati = celle[0], celle[1:][-NCOL:]
        if len(dati) < 2:
            raise SystemExit("poche colonne")
        half = (len(dati) + 1) // 2
        x0 = g["pannello"]
        x1 = g["info"]["l"] - 12 if g.get("info") else x0 + TOP_W_CSS - 12
        y0, y1 = tit["t"] - 3, med["t"] - 2
        larg, alt = x1 - x0, y1 - y0
        if (not cas or cas["r"] - cas["l"] > 420 or cas["r"] - cas["l"] < 250
                or cas["b"] - cas["t"] > 160 or cas["b"] - cas["t"] < 80 or cas["l"] - x0 < 0.25 * larg):
            print("ATTENZIONE: caselle non riconosciute bene, uso le proporzioni:", cas)
            cas = {"l": x0 + 0.355 * larg, "r": x1, "t": y0 + 0.13 * alt, "b": y0 + 0.69 * alt}
        page.evaluate(JS_HIDE_RIGHT, [x1, y0, y1])
        if debug:
            page.screenshot(path="debug_holfuy/pagina_1920.png", full_page=False)
        blocco = scatta(page, x0, y0, x1, y1, grigio=False)
        ya, yb = tab["t"] - 1, tab["b"] + 1
        A = scatta(page, lab["l"] - 1, ya, dati[half - 1]["r"] + 1, yb)
        lbl = scatta(page, lab["l"] - 1, ya, lab["r"], yb)
        part = scatta(page, dati[half]["l"], ya, dati[-1]["r"] + 1, yb)
        B = Image.new("L", (lbl.width + part.width, lbl.height), 255)
        B.paste(lbl, (0, 0))
        B.paste(part, (lbl.width, 0))
        browser.close()

    # dal blocco in alto: rosa dei venti (a sinistra) e caselle (a destra)
    bl = round((cas["l"] - x0) * DSF)
    bt = round((cas["t"] - y0) * DSF)
    br = round((cas["r"] - x0) * DSF)
    bb = round((cas["b"] - y0) * DSF)
    bl, bt = max(bl, 0), max(bt, 0)
    br, bb = min(br, blocco.width), min(bb, blocco.height)
    foto_top = inizio_foto(blocco, max(bl - 6, 10), round((tit["b"] - y0 + 1) * DSF))
    rosa = blocco.crop((0, foto_top, max(bl - 3 * DSF, 10), blocco.height))
    rosa = rosa_bianca(rosa)
    rosa = ImageOps.autocontrast(rosa.convert("L"), cutoff=1)
    caselle = ImageOps.autocontrast(blocco.crop((bl, bt, br, bb)).convert("L"), cutoff=1)
    if debug:
        rosa.save("debug_holfuy/rosa.png")
        caselle.save("debug_holfuy/caselle.png")
    return rosa, caselle, A, B


def etichetta(d, canvas, x, y, h):
    """Etichetta ben visibile: simbolo aggiorna + ora (Europe/Rome) + luogo, scritta in orizzontale (poi si ruota tutto)."""
    when = datetime.now(ZoneInfo("Europe/Rome")).strftime("%H:%M")
    ic = refresh_icon(34)
    cy = y + h // 2
    canvas.paste(ic, (x, cy - 17))
    tf = font(30)
    d.text((x + 42, cy), when, fill=0, font=tf, anchor="lm")
    tw = d.textlength(when, font=tf)
    d.text((x + 42 + tw + 16, cy), PLACE, fill=0, font=tf, anchor="lm")


def componi(rosa, caselle, A, B):
    """Tela in orizzontale 800x600 (come la si legge tenendo il Kindle di traverso), poi ruotata di 90 gradi:
    il testo sul Kindle (600x800) si legge dal basso verso l'alto."""
    W, H = KH, KW                      # 800 x 600
    GAP = 6
    TOPY = 4
    CASY = 58                          # le caselle iniziano sotto l'etichetta
    s_w = 750 / A.width
    s_x = 772 / (rosa.width + caselle.width + 4)
    s_h = (H - TOPY - 3 * GAP - 4) / (max(rosa.height, CASY + caselle.height) + A.height + B.height)
    s = min(s_w, s_x, s_h)

    def sc(im):
        return im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)

    rosa, caselle, A, B = sc(rosa), sc(caselle), sc(A), sc(B)
    casy = CASY
    canvas = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(canvas)
    cx = 776 - caselle.width
    canvas.paste(caselle, (cx, TOPY + casy))
    canvas.paste(rosa, (cx - 4 - rosa.width, TOPY))
    etichetta(d, canvas, cx + 6, TOPY, casy - 4)
    y = TOPY + max(rosa.height, casy + caselle.height) + GAP
    canvas.paste(A, ((W - A.width) // 2, y))
    y += A.height + GAP
    d.line([(8, y - GAP // 2), (W - 8, y - GAP // 2)], fill=0, width=1)
    canvas.paste(B, ((W - B.width) // 2, y))
    y += B.height
    if y > H:
        print("attenzione: contenuto oltre il bordo inferiore", y)
    print("scala", round(s, 3), "altezza usata", y)
    return canvas.rotate(90, expand=True)       # 600 x 800


if __name__ == "__main__":
    debug = len(sys.argv) > 1 and sys.argv[1] == "debug"
    if debug:
        os.makedirs("debug_holfuy", exist_ok=True)
    img = componi(*cattura(debug))
    img.save("holfuy.png")
    print("salvato holfuy.png", img.size)
