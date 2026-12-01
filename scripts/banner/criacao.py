"""
Banner animado "A Criação de Adão" em matriz de pontos/caracteres (estilo LED/ASCII):
  pintura (zoom) -> pixelização -> só as mãos -> mãos se aproximam -> explosão -> tela branca -> loop

Pintura: Michelangelo, A Criação de Adão (c. 1512), domínio público. Baixe de
https://commons.wikimedia.org/wiki/File:Michelangelo_-_Creation_of_Adam_(cropped).jpg
e salve como local/criacao-de-adao.jpg (pasta fora do git).

Uso (no seu PC, precisa de: pip install pillow numpy):
    python3 scripts/banner/criacao.py
Gera assets/banner.webp.
"""
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SRC = ROOT / "local" / "criacao-de-adao.jpg"
MASK = HERE / "maos-mascara.png"          # recorte dos dois braços (feito à mão sobre a pintura)
FRAMES_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else None

CELL = 7
COLS, ROWS = 140, 56
W, H = COLS * CELL, ROWS * CELL            # 980 x 392
FPS = 15

CROP = (780, 480)                          # canto do recorte das mãos na pintura
HANDS_VIEW = (206, 96, 906, 376)           # janela das mãos (coords do recorte), proporção 2.5
WIDE_VIEW = (40 - 780, 194 - 480, 2640 - 780, 1234 - 480)   # pintura aberta (coords do recorte)
CONTACT = (556, 246)                       # ponto entre os dedos (coords do recorte)

BG = (13, 17, 23)
GRID = (22, 26, 33)
WHITE = (242, 242, 240)
LGRAY = (196, 198, 200)
GRAY = (146, 148, 152)
DGRAY = (92, 95, 100)
BLUE = (38, 98, 255)
LBLUE = (96, 152, 255)
YELLOW = (246, 226, 72)

rng = random.Random(11)

# ---------------------------------------------------------------- recursos
paint = Image.open(SRC).convert("RGB")
crop_box = (CROP[0], CROP[1], CROP[0] + 1120, CROP[1] + 520)
crop = paint.crop(crop_box)
mask = Image.open(MASK).convert("L")

# luminância com mais detalhe (realce de contraste local) para as mãos
lum = crop.convert("L")
detail = Image.blend(lum, lum.filter(ImageFilter.UnsharpMask(radius=6, percent=180, threshold=2)), 0.85)
la = np.asarray(detail).astype(float)
mv = np.asarray(mask) > 127
lo, hi = np.percentile(la[mv], 3), np.percentile(la[mv], 98)
la = np.clip((la - lo) / (hi - lo), 0, 1) ** 0.78
lum_img = Image.fromarray((la * 255).astype(np.uint8))

# separa as duas mãos (Adão à esquerda do ponto de contato, Deus à direita)
m_arr = np.asarray(mask).copy()
xx = np.arange(m_arr.shape[1])[None, :]
adam_m = Image.fromarray(np.where(xx < CONTACT[0], m_arr, 0).astype(np.uint8))
god_m = Image.fromarray(np.where(xx >= CONTACT[0], m_arr, 0).astype(np.uint8))

def _font():
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
                 "C:/Windows/Fonts/consolab.ttf", "/System/Library/Fonts/Menlo.ttc", "DejaVuSansMono-Bold.ttf"):
        try:
            return ImageFont.truetype(path, 9)
        except OSError:
            continue
    return ImageFont.load_default()


FONT = _font()


def tile(kind, color):
    t = Image.new("RGB", (CELL, CELL), BG)
    d = ImageDraw.Draw(t)
    if kind == "sq":
        d.rectangle((0, 0, CELL - 2, CELL - 2), fill=color)
    elif kind == "grid":
        d.rectangle((1, 1, CELL - 3, CELL - 3), fill=color)
    elif kind == "dot":
        d.rectangle((2, 2, 3, 3), fill=color)
    else:
        bb = d.textbbox((0, 0), kind, font=FONT)
        w, h = bb[2] - bb[0], bb[3] - bb[1]
        d.text(((CELL - 1 - w) / 2 - bb[0], (CELL - 1 - h) / 2 - bb[1]), kind, font=FONT, fill=color)
    return t


TILES = {}


def get_tile(kind, color):
    key = (kind, color)
    if key not in TILES:
        TILES[key] = tile(kind, color)
    return TILES[key]


# hash estável por posição (o mesmo caractere acompanha a mão quando ela se move)
HASH = np.random.default_rng(5).random((400, 400))


def h01(x, y):
    return HASH[int(y) % 400, int(x) % 400]


# ---------------------------------------------------------------- amostragem
def sample(img: Image.Image, view, size=(COLS, ROWS)):
    """Média de cada célula da grade dentro da janela 'view' (coords do recorte)."""
    return np.asarray(img.resize(size, Image.BOX, box=tuple(view))).astype(float)


def hands_layers(offset):
    """Compõe as duas mãos deslocadas (Adão -offset, Deus +offset)."""
    L = Image.new("L", crop.size, 0)
    A = Image.new("L", crop.size, 0)
    ID = Image.new("L", crop.size, 0)
    for m, dx, ident in ((adam_m, -offset, 1), (god_m, offset, 2)):
        shifted_m = m.transform(crop.size, Image.AFFINE, (1, 0, -dx, 0, 1, 0))
        shifted_l = lum_img.transform(crop.size, Image.AFFINE, (1, 0, -dx, 0, 1, 0))
        L.paste(shifted_l, (0, 0), shifted_m)
        A.paste(shifted_m, (0, 0), shifted_m)
        ID.paste(Image.new("L", crop.size, ident), (0, 0), shifted_m)
    cov = sample(A, HANDS_VIEW) / 255
    lum_s = sample(L, HANDS_VIEW) / 255
    lum_s = np.where(cov > 0.01, lum_s / np.maximum(cov, 1e-3), 0)
    ident = np.asarray(ID.transform((COLS, ROWS), Image.EXTENT, HANDS_VIEW, Image.NEAREST))
    return cov, np.clip(lum_s, 0, 1), ident


def hand_cell(cov, L, hx, hy):
    """Escolhe o desenho de uma célula da mão pela luz daquele ponto."""
    if cov < 0.33:
        return None
    r = h01(hx, hy)
    edge = cov < 0.6
    if L >= 0.80 and not edge:
        return ("sq", WHITE)
    if L >= 0.68:
        return ("sq", LGRAY) if (r < 0.5 and not edge) else ("0", WHITE)
    if L >= 0.56:
        return ("01x"[int(r * 3)], LGRAY)
    if L >= 0.46:
        return ("xs>"[int(r * 3)], GRAY)
    if L >= 0.37:
        return ("sq", BLUE) if r < 0.22 else (("1", GRAY) if r < 0.65 else ("s", DGRAY))
    if L >= 0.27:
        return ("sq", BLUE) if r < 0.12 else (("x" if r < 0.55 else ">"), GRAY if r < 0.4 else DGRAY)
    return (("s" if r < 0.5 else ":"), DGRAY)


# ---------------------------------------------------------------- explosão
cx_cell = (CONTACT[0] - HANDS_VIEW[0]) / (HANDS_VIEW[2] - HANDS_VIEW[0]) * COLS
cy_cell = (CONTACT[1] - HANDS_VIEW[1]) / (HANDS_VIEW[3] - HANDS_VIEW[1]) * ROWS
gy, gx = np.mgrid[0:ROWS, 0:COLS]
dxc, dyc = gx + 0.5 - cx_cell, (gy + 0.5 - cy_cell) * 1.0
dist = np.sqrt(dxc ** 2 + dyc ** 2)
ang = np.arctan2(dyc, dxc)
RAYS = [(rng.uniform(0, 2 * math.pi), rng.uniform(0.018, 0.045), rng.uniform(0.55, 1.3)) for _ in range(22)]
RAYS += [(a, 0.03, 1.4) for a in (-math.pi / 2, math.pi / 2, -math.pi * 0.62, -math.pi * 0.38)]
NOISE = np.random.default_rng(9).random((ROWS, COLS))
NOISE2 = np.random.default_rng(21).random((ROWS, COLS))
MAXD = float(dist.max())

# contorno irregular do núcleo: mais comprido na direção dos raios
_star = np.zeros_like(dist)
for a, wdt, ln in RAYS:
    da = np.angle(np.exp(1j * (ang - a)))
    _star = np.maximum(_star, np.exp(-(da / (wdt * 4)) ** 2) * ln)
STAR = 1 + 0.55 * _star + 0.12 * (NOISE2 - 0.5)


def explosion_fields(t):
    """t: 0 (faísca) -> 1 (tela toda branca). Devolve núcleo, raios e brilho (0..1)."""
    grow = t ** 2.2
    core_r = 1.2 + 9 * min(t / 0.35, 1) + grow * (MAXD * 1.15)
    core = np.clip((core_r * STAR - dist) / 3.5, 0, 1)
    ray = np.zeros_like(dist)
    reach = 8 + 150 * min(1, t / 0.45)
    for a, wdt, ln in RAYS:
        da = np.angle(np.exp(1j * (ang - a)))
        width = wdt * (1 + 1.2 * t)
        along = np.clip((reach * ln - dist) / 14, 0, 1) * np.exp(-dist / (60 + 120 * t))
        ray = np.maximum(ray, np.exp(-(da / width) ** 2) * along)
    ray *= 1 - np.clip((t - 0.8) / 0.2, 0, 1)          # raios somem no branco final
    glow = np.exp(-dist / (5 + 55 * t))
    return core, ray, glow


# ---------------------------------------------------------------- quadros
def blank_frame():
    img = Image.new("RGB", (W, H), BG)
    g = get_tile("grid", GRID)
    for r in range(ROWS):
        for c in range(COLS):
            img.paste(g, (c * CELL, r * CELL))
    return img


BLANK = blank_frame()


def draw_cells(cells):
    img = BLANK.copy()
    for (c, r), (kind, color) in cells.items():
        img.paste(get_tile(kind, color), (c * CELL, r * CELL))
    return img


def frame_hands(offset, boom=None):
    cov, L, ident = hands_layers(offset)
    sx = (HANDS_VIEW[2] - HANDS_VIEW[0]) / COLS
    cells = {}
    for r in range(ROWS):
        for c in range(COLS):
            idn = ident[r, c]
            hx = c + (offset / sx if idn == 1 else -offset / sx if idn == 2 else 0)
            cell = hand_cell(cov[r, c], L[r, c], round(hx), r)
            if cell:
                cells[(c, r)] = cell
    if boom is not None:
        core, ray, glow = explosion_fields(boom)
        for r in range(ROWS):
            for c in range(COLS):
                k, ry, gl, n = core[r, c], ray[r, c], glow[r, c], NOISE[r, c]
                cur = cells.get((c, r))
                if k > 0.85:
                    cells[(c, r)] = ("sq", WHITE if n > 0.03 else (232, 236, 246))
                elif k > 0.25:
                    cells[(c, r)] = ("sq", WHITE) if n < k else (("sq", LBLUE) if n < 0.85 else ("sq", YELLOW))
                elif ry > 0.6:
                    cells[(c, r)] = ("sq", BLUE if n < 0.7 else LBLUE)
                elif ry > 0.32:
                    cells[(c, r)] = ("sq", YELLOW) if n < 0.35 else (("x" if n < 0.7 else "1"), BLUE)
                elif ry > 0.16:
                    if n < 0.5:
                        cells[(c, r)] = ((":" if n < 0.25 else "x"), BLUE)
                elif cur:
                    kind, col = cur
                    if gl > 0.12 and n < gl * 1.5:
                        cells[(c, r)] = (kind, YELLOW if col in (WHITE, LGRAY) else BLUE)
                elif gl > 0.3 and n < (gl - 0.3) * 0.6:
                    cells[(c, r)] = ((":", BLUE) if n < 0.1 else ("sq", BLUE))
    return draw_cells(cells)


def view_lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def frame_painting(view):
    x0, y0, x1, y1 = view
    box = (x0 + CROP[0], y0 + CROP[1], x1 + CROP[0], y1 + CROP[1])
    return paint.transform((W, H), Image.EXTENT, box, Image.BICUBIC)


def frame_pixel(t):
    """Pintura vira matriz de pontos: cores posterizadas e manchas escuras crescendo."""
    col = sample(crop, HANDS_VIEW)
    levels = 7
    q = np.round(col / 255 * levels) / levels * 255
    lumc = sample(crop.convert("L"), HANDS_VIEW) / 255
    cells = {}
    dark_cut = 0.34 + 0.32 * t                     # o escuro vira preto e vai crescendo
    for r in range(ROWS):
        for c in range(COLS):
            n = NOISE[r, c]
            L = lumc[r, c]
            if L < dark_cut + 0.08 * (n - 0.5):
                continue
            rgb = tuple(int(v) for v in q[r, c])
            if t > 0.45 and n < (t - 0.45) * 1.2:      # começa a virar o tom "LED"
                rgb = WHITE if L > 0.86 else LGRAY if L > 0.74 else GRAY
                kind = "sq" if L > 0.8 else "01x"[int(n * 9) % 3]
            else:
                kind = "sq"
            cells[(c, r)] = (kind, rgb)
    return draw_cells(cells)


def frame_dissolve(t, offset):
    """Fundo some em blocos; só as mãos ficam (já em branco/cinza/azul)."""
    hand = frame_hands(offset)
    pix = frame_pixel(1.0)
    m = (NOISE > t).astype(np.uint8) * 255
    m_img = Image.fromarray(m).resize((W, H), Image.NEAREST)
    return Image.composite(pix, hand, m_img)


def ease(t):
    return t * t * (3 - 2 * t)


frames = []
APART = 92
# 1) pintura com zoom até as mãos
for i in range(12):
    t = ease(i / 11)
    frames.append(frame_painting(view_lerp(WIDE_VIEW, HANDS_VIEW, t)))
# 2) pintura -> matriz de pontos
base = frames[-1]
for i in range(1, 4):
    frames.append(Image.blend(base, frame_pixel(0.0), i / 4))
for i in range(7):
    frames.append(frame_pixel(i / 6))
# 3) fundo dissolve e as mãos se afastam
for i in range(8):
    t = i / 7
    frames.append(frame_dissolve(t, APART * ease(t)))
# 4) mãos paradas um instante
for i in range(4):
    frames.append(frame_hands(APART))
# 5) aproximação até encostar
for i in range(20):
    t = ease(i / 19)
    frames.append(frame_hands(APART * (1 - t) - 3 * t))
# 6) faísca + explosão até a tela branca
for i in range(18):
    frames.append(frame_hands(-3, boom=i / 17))
# 7) tela branca e volta para a pintura
white = frames[-1]
for i in range(3):
    frames.append(white)
first = frames[0]
for i in range(1, 5):
    frames.append(Image.blend(white, first, i / 5))

durations = [1000 // FPS] * len(frames)
durations[0] = 600          # segura a pintura aberta
durations[11] = 250         # e o zoom nas mãos
if FRAMES_DIR:
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)
    for k, f in enumerate(frames):
        f.save(FRAMES_DIR / f"f{k:03d}.png")
out = ROOT / "assets" / "banner.webp"
frames[0].save(out, save_all=True, append_images=frames[1:], duration=durations, loop=0,
               lossless=False, quality=80, method=6, allow_mixed=True, minimize_size=True, kmax=80)
print(f"· {out.relative_to(ROOT)}: {len(frames)} quadros, {len(frames) / FPS:.1f}s, {out.stat().st_size // 1024} KB")
