"""Dallo screenshot 1920x1080 di Meteo-Parapente al PNG 600x800 per il Kindle 4."""
import colorsys
import math
import os
import statistics
import sys
from datetime import datetime

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

# ---- impostazioni ----
HOURS = range(9, 19)          # 9h ... 18h
FIRST_COL_X, COL_W = 50, 48   # colonna delle 6h parte a x=50, larghezza 48
FIRST_HOUR = 6
FRACTION = 2 / 3              # parte bassa del grafico da mostrare
GROUND_STRIP = 34             # px di grigio sotto il suolo (qui stanno le raffiche)
LABEL_STRIP = (22, 70)        # righe pioggia+ore, relative allo zero dell'asse
RAIN_ROW = 37                 # riga della pioggia, relativa allo zero
AXIS_W = 50                   # larghezza striscia asse sul Kindle
TOP_MARGIN = 32               # fascia libera per la barra di stato (misurata: arriva a 30 px)
LABEL_H = 0                   # il grafico parte subito sotto la barra di stato
LABEL_BOX_H = 28              # altezza del riquadro bianco dell'etichetta
PLACE = "Laax"                # nome del decollo (se esiste il file luogo.txt, vale quello)
SEG1_MAX = 620                # altezza massima (px sul Kindle) della parte di grafico sopra le righe delle ore
KW, KH = 600, 800


def measure_axis(g):
    """Ritorna (y_zero, px_per_metro) dalle etichette nere dell'asse (x 5..48)."""
    rows = [any(g.getpixel((x, y)) < 150 for x in range(5, 48)) for y in range(100, 1010)]
    groups, s = [], None
    for i, v in enumerate(rows + [False]):
        y = 100 + i
        if v and s is None:
            s = y
        if not v and s is not None:
            groups.append((s + y - 1) / 2)
            s = None
    if len(groups) < 5:
        raise RuntimeError(f"asse non riconosciuto: etichette trovate {groups}")
    # scarta le scritte che non sono tacche dell'asse (es. "pioggia" sotto lo zero): passo diverso da quello tipico
    def passi(gr):
        return [b - a for a, b in zip(gr, gr[1:])]
    tipico = statistics.median(passi(groups))
    while len(groups) > 2 and abs(groups[-1] - groups[-2] - tipico) > 3:
        groups = groups[:-1]
    while len(groups) > 2 and abs(groups[1] - groups[0] - tipico) > 3:
        groups = groups[1:]
    steps = passi(groups)
    if len(groups) < 5:
        raise RuntimeError(f"asse non riconosciuto: etichette trovate {groups}")
    if max(steps) - min(steps) > 3:
        raise RuntimeError(f"passo dell'asse irregolare: {steps}")
    return groups[-1], statistics.mean(steps) / 500.0   # ultima etichetta = 0 m


def measure_ground(im, y_zero, columns):
    """y dove inizia il grigio del suolo (colore uniforme sopra lo zero; piccola tolleranza per la compressione)."""
    starts = []
    for c in columns:
        x = FIRST_COL_X + COL_W * (c - FIRST_HOUR) + 4
        ref = im.getpixel((x, int(y_zero) - 8))
        y = int(y_zero) - 8
        while y > 300 and all(abs(p - q) <= 10 for p, q in zip(im.getpixel((x, y)), ref)):
            y -= 1
        starts.append(y + 1)
    return statistics.median(starts)


def is_thermal(px):
    r, g, b = px
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    return 25 <= h * 360 <= 70 and s > 0.2 and v > 0.45


def thermal_top(im, col, ground_y, plot_top):
    best = None
    for off in (4, COL_W - 4):            # bordi della colonna: niente frecce
        x = FIRST_COL_X + COL_W * (col - FIRST_HOUR) + off
        y, gap, top = int(ground_y) - 1, 0, None
        while y > plot_top:
            if is_thermal(im.getpixel((x, y))):
                top, gap = y, 0
            else:
                gap += 1
                if gap > 4 and top is not None:
                    break
                if gap > 14 and top is None:
                    break
            y -= 1
        if top is not None and (best is None or top < best):
            best = top
    return best


def font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


def refresh_icon(size):
    """Simbolo 'aggiorna': due frecce che formano un cerchio. Restituisce un'immagine L (nero su bianco)."""
    k = 8                                   # disegno ingrandito, poi ridotto (bordi morbidi)
    S = size * k
    im = Image.new("L", (S, S), 255)
    d = ImageDraw.Draw(im)
    c = S / 2
    w = round(S * 0.13)                     # spessore dell'arco
    r = S * 0.34                            # raggio (al centro dello spessore)
    box = [c - r, c - r, c + r, c + r]
    for start in (200, 20):                 # due archi di 130 gradi, uno opposto all'altro
        end = start + 130
        d.arc(box, start, end, fill=0, width=w)
        a = math.radians(end)               # punta in fondo all'arco (verso orario)
        px, py = c + r * math.cos(a), c + r * math.sin(a)
        tx, ty = -math.sin(a), math.cos(a)  # direzione di marcia
        nx, ny = math.cos(a), math.sin(a)   # direzione radiale
        hw, hl = S * 0.17, S * 0.24
        d.polygon([(px + tx * hl, py + ty * hl),
                   (px + nx * hw, py + ny * hw),
                   (px - nx * hw, py - ny * hw)], fill=0)
    return im.resize((size, size), Image.LANCZOS)


def stamp_text(arg=""):
    """Ora dell'aggiornamento: dall'argomento, dal file ora.txt (scritto da cattura.py) o dall'orologio."""
    if arg:
        return arg
    if os.path.exists("ora.txt"):
        return open("ora.txt").read().strip()
    return datetime.now().strftime("%H:%M")


def takeoff_alt(arg=""):
    """Quota del decollo in metri: dall'argomento, oppure dal file quota.txt (scritto da cattura.py)."""
    raw = arg
    if not raw and os.path.exists("quota.txt"):
        raw = open("quota.txt").read().strip()
    try:
        return float(raw)
    except ValueError:
        return None


def place_name():
    """Nome del decollo: dal file luogo.txt (scritto da cattura.py), altrimenti il valore di PLACE."""
    if os.path.exists("luogo.txt"):
        name = open("luogo.txt").read().strip()
        if name:
            return name
    return PLACE


def day_text(raw):
    """'sab 28º' -> 'Sab 28'"""
    if not raw:
        return ""
    raw = raw.strip().replace("º", "").replace("°", "")
    return raw[:1].upper() + raw[1:]


def build(src_path, out_path, day="", stamp="", quota=""):
    im = Image.open(src_path).convert("RGB")
    g = ImageOps.grayscale(im)

    y0, ppm = measure_axis(g)
    plot_top = y0 - 4000 * ppm
    ground_y = measure_ground(im, y0, HOURS)
    seg1_bottom = ground_y + GROUND_STRIP
    # Il grafico parte dal suolo (sotto di esso non c'e' niente da vedere) e sale fin dove c'e' posto sul Kindle,
    # al massimo fino alla cima della scala del sito.
    scale_est = (KW - AXIS_W) / (COL_W * len(HOURS))
    top_y = max(plot_top, seg1_bottom - SEG1_MAX / scale_est)
    lab_top, lab_bot = y0 + LABEL_STRIP[0], y0 + LABEL_STRIP[1]

    tops = [thermal_top(im, c, ground_y, plot_top) for c in HOURS]
    alts = [None if t is None else round((y0 - t) / ppm / 10) * 10 for t in tops]
    print(f"zero asse y={y0:.1f}  px/m={ppm:.4f}  suolo y={ground_y:.0f} "
          f"(~{(y0 - ground_y) / ppm:.0f} m)  taglio y={top_y:.0f} (~{(y0 - top_y) / ppm:.0f} m)")
    print("ore  ", list(HOURS))
    print("quota", alts)

    x0 = FIRST_COL_X + COL_W * (HOURS[0] - FIRST_HOUR)
    x1 = x0 + COL_W * len(HOURS)
    seg1 = im.crop((x0, round(top_y), x1, round(seg1_bottom)))
    seg2 = im.crop((x0, round(lab_top), x1, round(lab_bot)))
    stacked = Image.new("RGB", (seg1.width, seg1.height + seg2.height), "white")
    stacked.paste(seg1, (0, 0))
    stacked.paste(seg2, (0, seg1.height))

    gray = ImageOps.grayscale(stacked)
    scale = (KW - AXIS_W) / gray.width
    gray = gray.resize((round(gray.width * scale), round(gray.height * scale)), Image.LANCZOS)
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray = ImageEnhance.Contrast(gray).enhance(1.6)

    canvas = Image.new("L", (KW, KH), 255)
    canvas.paste(gray, (AXIS_W, TOP_MARGIN + LABEL_H))
    d = ImageDraw.Draw(canvas)

    def cy(y_src):   # y sorgente (dentro seg1) -> y canvas
        return TOP_MARGIN + LABEL_H + (y_src - round(top_y)) * scale

    # asse quote
    seg1_h = seg1.height * scale
    d.line([(AXIS_W - 1, TOP_MARGIN + LABEL_H), (AXIS_W - 1, TOP_MARGIN + LABEL_H + round(seg1_h))], fill=0, width=2)
    alt = 500
    while True:
        ys = y0 - alt * ppm
        if ys < top_y + 8:
            break
        if ys < ground_y + GROUND_STRIP - 4:
            c = round(cy(ys))
            d.text((AXIS_W - 9, c), str(alt), fill=0, font=font(15), anchor="rm")
            d.line([(AXIS_W - 7, c), (AXIS_W - 1, c)], fill=0, width=2)
        alt += 500
    rain_y = TOP_MARGIN + LABEL_H + seg1_h + (RAIN_ROW - LABEL_STRIP[0]) * scale
    d.text((AXIS_W // 2, round(rain_y)), "mm", fill=0, font=font(14), anchor="mm")

    # riga sottile (1 px) alla quota del decollo, a tutta larghezza; non compare se cade fuori dal grafico mostrato
    takeoff = takeoff_alt(quota)
    if takeoff is not None:
        ys = y0 - takeoff * ppm
        if top_y <= ys <= seg1_bottom:
            ty = round(cy(ys))
            d.line([(AXIS_W, ty), (KW - 1, ty)], fill=0, width=1)
            print(f"riga decollo a {takeoff:.0f} m (y={ty})")
        else:
            print(f"decollo a {takeoff:.0f} m: fuori dalla parte mostrata, riga non disegnata")

    # riga e valori della cima delle termiche
    cw = COL_W * scale
    for i, t in enumerate(tops):
        xa = round(AXIS_W + i * cw) + 3
        xb = round(AXIS_W + (i + 1) * cw) - 3
        if t is not None:
            y = round(cy(t))
            d.line([(xa, y), (xb, y)], fill=255, width=7)
            d.line([(xa, y), (xb, y)], fill=0, width=4)
    row_y = TOP_MARGIN + LABEL_H + round(seg1_h) + round(seg2.height * scale) + 22
    d.text((AXIS_W // 2, row_y), "max", fill=0, font=font(14), anchor="mm")
    for i, a in enumerate(alts):
        label = "-" if a is None else str(a)
        size = 19 if len(label) <= 3 else 16      # 4 cifre: carattere piu' piccolo
        d.text((round(AXIS_W + i * cw + cw / 2), row_y), label, fill=0, font=font(size), anchor="mm")

    # etichetta in alto a destra, su fondo bianco, sotto la fascia della barra di stato
    # in alto a sinistra: simbolo "aggiorna" + ora dell'aggiornamento, poi "Monte Orsa, Sab 28"
    text = place_name() + (", " + day_text(day) if day_text(day) else "")
    lf = font(22)
    tf = font(18)
    when = stamp_text(stamp)
    cy_label = TOP_MARGIN + LABEL_BOX_H // 2
    ICON = 22
    PAD = 51                                      # margine dal bordo sinistro
    tl, tt, tr, tb = d.textbbox((0, 0), when, font=tf, anchor="lm")
    time_x = PAD + ICON + 4                       # ora, a destra del simbolo
    place_x = time_x + (tr - tl) + 16             # testo, a destra dell'ora
    l, t, r, b = d.textbbox((place_x, cy_label), text, font=lf, anchor="lm")
    d.rectangle([PAD - 6, TOP_MARGIN, r + 8, TOP_MARGIN + LABEL_BOX_H - 1], fill=255)   # solo quanto serve
    canvas.paste(refresh_icon(ICON), (PAD, cy_label - ICON // 2))
    d.text((time_x, cy_label), when, fill=0, font=tf, anchor="lm")
    d.text((place_x, cy_label), text, fill=0, font=lf, anchor="lm")

    canvas.save(out_path)
    print("salvato", out_path, canvas.size, "| ingrandimento", round(scale, 3))
    return alts


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "",
          sys.argv[4] if len(sys.argv) > 4 else "",
          sys.argv[5] if len(sys.argv) > 5 else "")
