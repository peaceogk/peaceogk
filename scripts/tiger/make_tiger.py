#!/usr/bin/env python3
"""
Tigre branco correndo para o card do terminal: HALFTONE / DOT MATRIX + detalhes ASCII.

Duas fontes, cada uma com um papel:
  --corrida  vídeo do gato correndo (as placas de Muybridge): só o MOVIMENTO.
             Cada placa vira uma silhueta; as 12 formam um ciclo de galope.
  --tigre    imagem do tigre branco: a APARÊNCIA. Listras do flanco, rosto
             (olho, focinho, boca), pontos laranja e textura granulada saem dela.

Como cada quadro é montado:
  1. Silhueta da placa (gato escuro sobre fundo claro), sem grade nem sombra do chão.
  2. Alinhamento: tronco sempre no mesmo x (corre no lugar) e chão na mesma altura,
     então o sobe e desce natural do tronco no galope é mantido.
  3. Tronco -> coordenadas (u, v) = (do quadril ao ombro, das costas à barriga). O mesmo
     (u, v) é lido no flanco do tigre da imagem: as listras são as dele.
  4. Cabeça -> recorte do rosto da imagem. Patas e cauda -> faixas e anéis no ritmo
     das listras da imagem (pata dianteira quase branca, como na referência).
  5. Matriz de 96 x 69 células: o brilho vira o TAMANHO do ponto (halftone); listra =
     sem ponto. Ruído fixo por célula dá o granulado (não pisca entre quadros).
  6. ASCII só onde faz sentido: na borda das listras, com o caractere na direção da
     listra ( | - / \\ ), e ':' em xadrez nas sombras da barriga.

Saída: assets/tiger-anim.json (lido pelo scripts/gen_card.py, sem dependências).

Precisa: ffmpeg, e  pip install numpy scipy pillow fonttools brotli
Uso:     python3 scripts/tiger/make_tiger.py --corrida gato.mp4 --tigre tigre.png [--previa pasta]
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "tiger-anim.json"
FONT = ROOT / "assets" / "fonts" / "JetBrainsMono-Regular.woff2"

# ---------------------------------------------------------------- matriz e tempo
C, R = 96, 69                 # colunas x linhas (mesma caixa da arte no terminal)
CW, CH = 560, 403             # tela da silhueta (px do vídeo)
X0, G0 = 320, 350             # onde ficam o centro do tronco e o chão
FPS = 12                      # 12 placas por passada = 1 s por passada
FADE = 0.45                   # parte de cada passo usada para fundir com o próximo

# ---------------------------------------------------------------- aparência
THRESH = [0.10, 0.28, 0.46, 0.64, 0.82]                    # luz mínima dos níveis 1..5
DOT_COL = ["#444444", "#727272", "#a8a8a8", "#dcdcdc", "#ffffff"]
DOT_SIZE = [0.28, 0.38, 0.50, 0.62, 0.72]                  # diâmetro / célula
ORANGE, ORANGE_SIZE = "#ff5a36", 0.62
ASC_COL = "#b4b4b4"
GLYPHS = ["|", "-", "/", "\\", ":"]

# flanco do tigre na imagem de referência: linha das costas e da barriga (quadril -> ombro)
BACK = np.array([(150, 305), (260, 330), (380, 385), (500, 425), (620, 445), (745, 458)], float)
BELLY = np.array([(105, 585), (230, 610), (350, 650), (470, 700), (600, 745), (740, 735)], float)
FACE = (840, 515, 995, 760)   # rosto: olho do lado de cá, focinho e boca


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def disk(r):
    y, x = np.mgrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


# ======================================================================
#  1. Placas do vídeo -> silhuetas alinhadas
# ======================================================================
def read_plates(video: Path):
    """Uma imagem por placa, na ordem do vídeo, só o primeiro ciclo."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), f"{tmp}/f%04d.png"], check=True)
        frames = [np.asarray(Image.open(f).convert("L")).astype(float) for f in sorted(Path(tmp).glob("f*.png"))]
    segs = [[frames[0]]]
    for a, b in zip(frames, frames[1:]):
        if np.abs(b - a).mean() > 10:
            segs.append([b])
        else:
            segs[-1].append(b)
    plates = []
    for s in segs:
        p = s[len(s) // 2]
        if plates and np.abs(p - plates[0]).mean() < 3:
            break                                   # voltou à primeira placa: ciclo completo
        if not any(np.abs(p - q).mean() < 3 for q in plates):
            plates.append(p)
    return plates


def remove_lines(m):
    """Linhas retas da grade que encostaram no gato: colunas/linhas finas e compridas."""
    out = m.copy()
    for axis in (0, 1):
        mm = m if axis == 0 else m.T
        o = out if axis == 0 else out.T
        # largura da 'faixa' horizontal em cada pixel
        run = ndimage.uniform_filter1d(mm.astype(float), 9, axis=1) * 9
        thin = mm & (run <= 6.5)
        cnt = thin.sum(axis=0)
        for c in np.where(cnt > 70)[0]:
            o[thin[:, c], c] = False
    lab, n = ndimage.label(out)
    if n:
        out = lab == (np.argmax(ndimage.sum(out, lab, range(1, n + 1))) + 1)
    return out


def segment(im, diff):
    sm = ndimage.gaussian_filter(im, 1.2)
    bg = ndimage.gaussian_filter(ndimage.maximum_filter(ndimage.gaussian_filter(im, 2), size=121), 12)
    dark = (bg - sm) > diff
    dark = ndimage.binary_opening(dark, structure=ndimage.iterate_structure(ndimage.generate_binary_structure(2, 1), 2))
    dark = ndimage.binary_closing(dark, structure=np.ones((5, 5)))
    lab, n = ndimage.label(dark)
    m = lab == (np.argmax(ndimage.sum(dark, lab, range(1, n + 1))) + 1)
    holes = ndimage.binary_fill_holes(m) & ~m                # miolo escuro entra; vão claro entre patas não
    hl, hn = ndimage.label(holes)
    for i in range(1, hn + 1):
        reg = hl == i
        if reg.sum() < 400 or im[reg].mean() < bg[reg].mean() - 45:
            m |= reg
    m = remove_lines(m)
    ys, _ = np.where(m)                                      # sombra fina no chão, grudada nas patas
    band = np.zeros_like(m)
    band[ys.max() - 14:, :] = True
    m = (m & ~band) | ndimage.binary_opening(m & band, structure=np.ones((9, 1)))
    lab, n = ndimage.label(m)
    m = lab == (np.argmax(ndimage.sum(m, lab, range(1, n + 1))) + 1)
    return ndimage.binary_opening(m, structure=np.ones((2, 2))), bg


def silhouettes(plates):
    raw = []
    for im in plates:
        m, bg = segment(im, 48)
        raw.append((im, m, bg))
    med = np.median([m.sum() for _, m, _ in raw])
    out = []
    for im, m, bg in raw:
        if m.sum() < 0.85 * med:                             # gato rajado mais claro: limiar menor
            m, bg = segment(im, 34)
        ys, xs = np.where(m)
        paw = ys.max()
        # chão pela sombra: faixa mais escura logo abaixo do gato
        dk = bg - ndimage.gaussian_filter(im, 1.5)
        near = ndimage.binary_dilation(m, iterations=3)
        best, shadow = -1, paw
        for y in range(paw - 25, min(im.shape[0] - 2, paw + 40)):
            row = dk[y, xs.min():xs.max()][~near[y, xs.min():xs.max()]]
            if len(row) and row.mean() > best:
                best, shadow = row.mean(), y
        ground = paw if (abs(paw - (shadow + 10)) <= 6 or paw > shadow + 10 or shadow + 10 - paw > 40) else shadow + 10
        torso = ndimage.binary_opening(m, structure=np.ones((31, 31)))
        tx = np.where(torso)[1].mean()
        c = np.zeros((CH, CW), bool)
        ny = np.round(ys + (G0 - ground)).astype(int)
        nx = np.round(xs + (X0 - tx)).astype(int)
        ok = (nx >= 0) & (nx < CW) & (ny >= 0) & (ny < CH)
        c[ny[ok], nx[ok]] = True
        out.append(ndimage.binary_closing(c, iterations=1))
    return out


# ======================================================================
#  2. Aparência do tigre em cada quadro
# ======================================================================
class Reference:
    def __init__(self, path: Path):
        rgb = np.asarray(Image.open(path).convert("RGB")).astype(float) / 255
        gray = rgb.mean(axis=2)
        self.lum = ndimage.gaussian_filter(gray, 4.0)
        # listras do rosto são finas: o mínimo local engrossa o escuro para caber na matriz
        self.face = ndimage.gaussian_filter(ndimage.minimum_filter(gray, size=9), 2.0)
        r, g = rgb[..., 0], rgb[..., 1]
        self.orange = ndimage.gaussian_filter(((r > 0.6) & (g < 0.55) & (r - g > 0.25)).astype(float), 2.0)

    @staticmethod
    def sample(img, x, y):
        return ndimage.map_coordinates(img, [y, x], order=1, mode="nearest")


def curve(pts, u):
    t = np.linspace(0, 1, len(pts))
    return np.interp(u, t, pts[:, 0]), np.interp(u, t, pts[:, 1])


TAIL_RINGS = np.cumsum([14, 9, 15, 6, 13, 9, 12, 6, 11, 8, 10, 6, 9, 7, 8, 6, 8, 6, 8, 6])


def frame_fields(m, ref: Reference):
    m = ndimage.binary_dilation(m, structure=disk(2))            # tigre é mais encorpado que o gato
    torso = ndimage.binary_opening(m, structure=disk(21))
    lab, n = ndimage.label(torso)
    torso = lab == (np.argmax(ndimage.sum(torso, lab, range(1, n + 1))) + 1)
    ys, xs = np.where(torso)
    x_l, x_r = xs.min(), xs.max()
    x_h = x_r - 80                                               # cabeça: 80 px na frente

    yy, xx = np.mgrid[0:CH, 0:CW]
    head = torso & (xx >= x_h)
    hy = np.where(head.any(axis=1))[0]
    hy0 = hy.min()
    hy1 = min(hy.max(), hy0 + 60)                                # cabeça ~60 px de altura
    paws = head & (yy > hy1)                                     # abaixo do queixo: patas
    head &= ~paws
    torso &= ~paws

    bright = np.zeros((CH, CW))
    stripe = np.zeros((CH, CW))
    orange = np.zeros((CH, CW))
    part = np.zeros((CH, CW), np.uint8)       # 1 tronco, 2 cabeça, 3 pata traseira, 4 dianteira, 5 cauda

    # ---- tronco: (u, v) -> flanco do tigre
    top = np.full(CW, np.nan)
    bot = np.full(CW, np.nan)
    for x in range(x_l, x_r + 1):
        col = np.where(torso[:, x])[0]
        if len(col):
            top[x], bot[x] = col.min(), col.max()
    ok = ~np.isnan(top)
    xv = np.arange(CW)[ok]
    top_s = np.interp(np.arange(CW), xv, ndimage.gaussian_filter1d(top[ok], 6))
    bot_s = np.interp(np.arange(CW), xv, ndimage.gaussian_filter1d(bot[ok], 6))
    u = np.clip((xx - x_l) / max(1, x_h - x_l), 0, 1)
    v = np.clip((yy - top_s[xx]) / np.maximum(1, bot_s[xx] - top_s[xx]), 0, 1.2)
    bx, by = curve(BACK, u)
    lx, ly = curve(BELLY, u)
    vv = np.clip(v, 0, 1)
    t_l = ref.sample(ref.lum, bx + (lx - bx) * vv, by + (ly - by) * vv)
    body = torso & (xx < x_h)
    part[body] = 1
    stripe[body] = (1 - smoothstep(0.22, 0.52, t_l))[body]
    bright[body] = (0.95 - 0.30 * smoothstep(0.62, 1.05, v))[body]      # barriga em sombra

    # ---- cabeça: rosto da imagem
    fx0, fy0, fx1, fy1 = FACE
    sx = fx0 + (xx - x_h) / max(1, x_r - x_h) * (fx1 - fx0)
    sy = fy0 + (yy - hy0) / max(1, hy1 - hy0) * (fy1 - fy0)
    part[head] = 2
    stripe[head] = (1 - smoothstep(0.30, 0.58, ref.sample(ref.face, sx, sy)))[head]
    bright[head] = 0.97
    orange[head] = ref.sample(ref.orange, sx, sy)[head]

    # ---- patas e cauda: faixas perpendiculares ao membro (distância até o tronco)
    limbs = m & ~ndimage.binary_dilation(torso, iterations=1)
    dist = ndimage.distance_transform_edt(~torso)
    ring_torso = ndimage.binary_dilation(torso, iterations=3) & ~torso
    lab, n = ndimage.label(limbs)
    for i in range(1, n + 1):
        reg = lab == i
        if reg.sum() < 40:
            part[reg] = 1
            bright[reg] = 0.9
            continue
        cy_, cx_ = np.array(np.where(reg)).mean(axis=1)
        d = dist[reg]
        att = reg & ring_torso
        ay, ax = np.array(np.where(att)).mean(axis=1) if att.any() else (cy_, cx_)
        ax = int(np.clip(round(ax), 0, CW - 1))
        v_att = (ay - top_s[ax]) / max(1.0, bot_s[ax] - top_s[ax])
        if v_att < 0.5 and cx_ < x_l + 80:                      # cauda: sai do alto do quadril
            part[reg] = 5
            ring = (np.searchsorted(TAIL_RINGS, d) % 2) == 1
            tip = d > d.max() - 24
            stripe[reg] = np.where(tip, 0.85, np.where(ring, 1.0, 0.0))
            bright[reg] = 0.9
        else:
            hind = cx_ < X0 - 20
            part[reg] = 3 if hind else 4
            bands = ((d > 5) & (d < 11)) | ((d > 19) & (d < 23)) if hind else ((d > 7) & (d < 11))
            stripe[reg] = bands * 0.95
            bright[reg] = np.where(d > d.max() - 12, 0.97, 0.86 if hind else 0.92)
    return bright, stripe, orange, part, m


def to_cells(a):
    return np.asarray(Image.fromarray(a.astype(np.float32)).resize((C, R), Image.BOX))


def dither_matrix():
    rng = np.random.default_rng(5)
    nz = rng.random((R, C))
    nz = nz - ndimage.gaussian_filter(nz, 1.0)               # ruído "azul": granulado fino
    return (nz - nz.mean()) / (nz.std() + 1e-6)


DITHER = dither_matrix()


def build_cells(m, ref):
    bright, stripe, orange, part, mask = frame_fields(m, ref)
    cov = to_cells(mask.astype(float))
    lumc = to_cells(bright * (1 - stripe) * mask)
    orc = to_cells(orange * mask)
    strc = to_cells(stripe * mask)
    sm = ndimage.gaussian_filter(stripe * mask, 2.0)
    gy, gx = np.gradient(sm)
    gxc, gyc = to_cells(gx), to_cells(gy)
    pure = np.zeros((CH, CW), np.uint8)                        # célula 100% dentro de uma parte só
    for pid in (1, 2, 5):
        pure[ndimage.binary_erosion(part == pid, iterations=4)] = pid
    partc = np.asarray(Image.fromarray(pure).resize((C, R), Image.NEAREST))
    partc = np.where(to_cells((pure > 0).astype(float)) > 0.99, partc, 0)

    inside = cov > 0.40
    val = np.where(inside, lumc / np.maximum(cov, 1e-6) * np.clip(cov * 1.4, 0, 1), 0)
    val = val + 0.10 * DITHER * inside                         # granulado
    lv = np.zeros((R, C), np.uint8)
    for i, th in enumerate(THRESH):
        lv[(val >= th) & inside] = i + 1
    org = inside & (orc / np.maximum(cov, 1e-6) > 0.30)

    asc = np.full((R, C), -1, np.int8)
    yy, xx = np.mgrid[0:R, 0:C]
    edge = inside & (strc > 0.22) & (strc < 0.70) & ~org & ((partc == 1) | (partc == 5))
    ang = (np.degrees(np.arctan2(gyc, gxc)) + 180) % 180      # a listra corre perpendicular a isso
    ch = np.where((ang < 22.5) | (ang >= 157.5), 0, np.where(ang < 67.5, 3, np.where(ang < 112.5, 1, 2)))
    pick = edge & (((xx + 2 * yy) % 3) == 0)
    asc[pick] = ch[pick]
    shade = inside & (lv >= 1) & (lv <= 2) & (partc == 1) & (((xx + 2 * yy) % 3) == 0) & (asc < 0)
    asc[shade] = 4
    lv[(asc >= 0) | org] = 0
    return lv, org, asc, inside


# ======================================================================
#  3. Saída
# ======================================================================
def glyph_paths():
    """Contorno de cada caractere (JetBrains Mono) numa caixa 1 x 1."""
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont

    font = TTFont(FONT)
    gs = font.getGlyphSet()
    cmap = font.getBestCmap()
    upm = font["head"].unitsPerEm
    asc, desc = 820, -230                      # faixa vertical usada pela letra na célula
    s = 0.94 / ((asc - desc) / upm) / upm
    out = {}
    for ch in GLYPHS:
        name = cmap[ord(ch)]
        adv = gs[name].width
        pen = SVGPathPen(gs, ntos=lambda v: f"{v:.3f}")
        dx = 0.5 - adv * s / 2
        gs[name].draw(TransformPen(pen, (s, 0, 0, -s, dx, 0.03 + asc * s)))
        out[ch] = pen.getCommands()
    return out


def cloud_image():
    """Ruído suave que se repete na horizontal: as 'nuvens' de pontos do fundo."""
    rng = np.random.default_rng(21)
    w, h = 64, 24
    nz = rng.random((h, w))
    nz = ndimage.gaussian_filter(nz, (2.2, 3.0), mode="wrap")
    nz = (nz - nz.min()) / (nz.max() - nz.min())
    nz = smoothstep(0.35, 0.85, nz)
    buf = io.BytesIO()
    Image.fromarray((nz * 255).astype(np.uint8), "L").save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def png_bands(lv, org, asc, inside):
    bands = [lv == i + 1 for i in range(len(THRESH))] + [org] + [asc == g for g in range(len(GLYPHS))] + [inside]
    img = Image.fromarray(np.vstack(bands).astype(np.uint8) * 255, "L").convert("1")
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def preview(lv, org, asc, cell=8):
    img = Image.new("RGB", (C * cell, R * cell), "#000000")
    d = ImageDraw.Draw(img)
    for y in range(R):
        for x in range(C):
            cx, cy = x * cell + cell / 2, y * cell + cell / 2
            if org[y, x]:
                r_ = cell * ORANGE_SIZE / 2
                d.ellipse((cx - r_, cy - r_, cx + r_, cy + r_), fill=ORANGE)
            elif asc[y, x] >= 0:
                d.text((cx, cy), GLYPHS[asc[y, x]], fill=ASC_COL, anchor="mm")
            elif lv[y, x]:
                r_ = cell * DOT_SIZE[lv[y, x] - 1] / 2
                d.ellipse((cx - r_, cy - r_, cx + r_, cy + r_), fill=DOT_COL[lv[y, x] - 1])
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corrida", type=Path, required=True, help="vídeo do gato correndo (movimento)")
    ap.add_argument("--tigre", type=Path, required=True, help="imagem do tigre (aparência)")
    ap.add_argument("--previa", type=Path, help="salva PNGs de prévia nessa pasta")
    args = ap.parse_args()

    plates = read_plates(args.corrida)
    sils = silhouettes(plates)
    ref = Reference(args.tigre)
    cells = [build_cells(m, ref) for m in sils]

    images, seq, seen = [], [], {}
    for c in cells:
        b64 = png_bands(*c)
        if b64 not in seen:
            seen[b64] = len(images)
            images.append(b64)
        seq.append(seen[b64])
    layers = ([{"tipo": "ponto", "tamanho": s, "cor": c} for s, c in zip(DOT_SIZE, DOT_COL)]
              + [{"tipo": "ponto", "tamanho": ORANGE_SIZE, "cor": ORANGE, "nome": "laranja"}]
              + [{"tipo": "glifo", "glifo": g, "cor": ASC_COL} for g in GLYPHS])
    data = {
        "fonte": (f"movimento: {len(plates)} placas do gato correndo (Muybridge); aparência: imagem do "
                  "tigre branco. Gerado por scripts/tiger/make_tiger.py"),
        "colunas": C, "linhas": R, "fps": FPS, "fade": FADE,
        "camadas": layers,
        "glifos": glyph_paths(),
        "camada_silhueta": True,
        "quadro_parado": 6,
        "imagens": images,
        "sequencia": seq,
        "fundo": {"tipo": "pontos", "nuvem": cloud_image(), "linha_chao": round(G0 / (CH / R)) + 1},
    }
    OUT.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"· {OUT.relative_to(ROOT)}: {len(plates)} placas, {len(images)} imagens, "
          f"{OUT.stat().st_size // 1024} KB")
    if args.previa:
        args.previa.mkdir(parents=True, exist_ok=True)
        for i, (lv, org, asc, _) in enumerate(cells):
            preview(lv, org, asc).save(args.previa / f"t{i:02d}.png")


if __name__ == "__main__":
    main()
