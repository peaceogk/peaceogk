#!/usr/bin/env python3
"""
Tigre branco correndo para o card do terminal: DOT MATRIX (halftone) + ASCII seletivo, só preto e branco.

Três fontes, cada uma com um papel:
  --corrida  vídeo da onça correndo (render 3D em pontinhos lilás): o MOVIMENTO, inclusive a cabeça.
  --tigre    imagem do tigre de perfil (gravura): as LISTRAS do corpo, das patas e da cauda.
  --pixelart tigre em pixel art de perfil: COMPLETA a cabeça do render (orelha, testa, focinho,
             olho, listras da cara e mandíbula), sem trocar a cabeça.

Etapas:
  1. Vídeo -> poses. Só o trecho limpo do render entra. O vídeo é 60 fps de um render de ~24 poses
     por segundo, então quadros repetidos (ou quase) viram uma pose só. A passada é o trecho de
     poses que melhor fecha o loop (18 poses = 0,75 s).
  2. Chão. As patas apoiadas andam para trás junto com o chão; elas dizem a altura do chão em cada
     pose e a velocidade dele. Cada pose desce/sobe para a pata apoiada pisar sempre na mesma linha.
  3. Aparência. Tronco -> coordenadas (u, v) na gravura (listras verticais acompanham as costas e a
     barriga); patas e cauda -> faixas ao longo do membro. A cabeça é a do próprio render, animada
     com o corpo; a pixel art só completa a parte de cima dela, com o brilho do próprio render.
  4. Matriz 132 x N. Luz (o sombreado do render dá o volume) -> tamanho e brilho do ponto; listra
     -> sem ponto; ruído fixo por célula -> granulado. ASCII só nas bordas das listras (como os
     traços de uma gravura).
  5. Chão pontilhado: linha de pontos, marcas que passam na velocidade do chão, pegadas de pontos
     sob as patas apoiadas e poeira de pontos quando a pata toca e quando empurra o chão.

Saída: assets/tiger-anim.json (lido pelo scripts/gen_card.py, que não precisa de nada instalado).

Precisa: ffmpeg, e  pip install numpy scipy pillow fonttools brotli
Uso:     python3 scripts/tiger/make_tiger.py --corrida onca.mp4 --tigre tigre-perfil.png \
             --pixelart tigre-pixel.png [--previa pasta]
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import math
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage, signal

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "tiger-anim.json"
FONT = ROOT / "assets" / "fonts" / "JetBrainsMono-Regular.woff2"

# ---------------------------------------------------------------- matriz e tempo
C = 132                      # colunas da matriz
PX = 5.5                     # px do vídeo por célula
FPS = 24                     # poses por segundo (o ritmo do render original)
FADE = 0.15                  # parte de cada passo usada para fundir com o próximo (pouca: imagem nítida)

# ---------------------------------------------------------------- aparência
THRESH = [0.10, 0.27, 0.44, 0.62, 0.80]                    # luz mínima dos níveis 1..5
DOT_COL = ["#4a4a4a", "#787878", "#a9a9a9", "#d9d9d9", "#ffffff"]
DOT_SIZE = [0.36, 0.48, 0.60, 0.72, 0.84]                  # diâmetro / célula
ASC_COL = "#9c9c9c"
GLYPHS = ["|", "-", "/", "\\", ":"]
GROUND_COL = ["#6a6a6a", "#353535", "#9a9a9a", "#f0f0f0"]  # linha do chão, 2ª fileira, marcas que passam, pegadas/poeira
GROUND_SIZE = [0.46, 0.40, 0.50, 0.62]

# ---------------------------------------------------------------- gravura do tigre de perfil (735 x 468)
P_BACK = np.array([(92, 114), (150, 99), (250, 96), (350, 104), (430, 97), (500, 106)], float)
P_BELLY = np.array([(100, 262), (200, 252), (300, 264), (400, 258), (470, 262), (500, 258)], float)
P_HIND = ((130, 256), (126, 394))           # eixo da pata traseira (de cima até o pé)
P_FRONT = ((405, 262), (400, 394))          # eixo da pata dianteira
P_TAIL = ((86, 122), (84, 318))             # cauda pendurada atrás da coxa
LEG_HALF = 13                               # meia largura usada para ler a pata/cauda
TEX_U = (0.0, 1.0)                          # trecho do tronco da gravura usado no tronco

# ---------------------------------------------------------------- rosto (pixel art de perfil)
# A cabeça continua sendo a do render. A pixel art do tigre de perfil (--pixelart) só COMPLETA ela,
# 1 pixel da arte = 1 célula: orelha, testa e focinho rombudo, olho, listras da cara e a mandíbula
# fechada (a boca aberta do render deixava a mandíbula solta, descolada da cabeça).
# O brilho dos pontos continua vindo do sombreado do render (mesmo pincel do corpo).
FACE_BOX = (86, 37, 105, 54)                # cabeça na pixel art, da orelha ao queixo (x0, y0, x1, y1)
FACE_NOSE_COL = 104                         # última coluna do focinho na arte
FACE_TOP_ROW = 41                           # topo da cabeça na arte (acima disso é a orelha)
FACE_EAR_COL = 94                           # coluna da orelha na arte
FACE_JAW_COL = 93                           # da garganta para a frente, a mandíbula segue a arte
FACE_JAW_ROWS = 4                           # linhas abaixo do queixo onde some a mandíbula aberta do render


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def disk(r):
    y, x = np.mgrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r * r


def largest(m):
    lab, n = ndimage.label(m)
    if n == 0:
        return m
    return lab == (np.argmax(ndimage.sum(m, lab, range(1, n + 1))) + 1)


def wrap_smooth(v, sigma):
    return ndimage.gaussian_filter1d(np.asarray(v, float), sigma, mode="wrap")


# ======================================================================
#  1. Vídeo -> poses
# ======================================================================
def is_clean(a):
    """Render liso (sem as letras/pontos grossos que aparecem em outras partes do vídeo)."""
    g = a.mean(axis=2)
    fg = (255 - a.astype(np.int16)).max(axis=2) > 10
    if fg.sum() < 2000:
        return False
    return np.abs(g - ndimage.gaussian_filter(g, 1.0))[fg].mean() < 16.5


def silhouette(a):
    d = (255 - a.min(axis=2)).astype(np.float32)                   # 0 = branco do fundo
    m = ndimage.binary_closing(ndimage.gaussian_filter(d, 2.0) > 2.5, structure=np.ones((5, 5)), iterations=2)
    lab, n = ndimage.label(m)
    if n:
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        keep = np.zeros(n + 1, bool)
        keep[1:] = sizes > 0.02 * sizes.max()
        m = keep[lab]
    return ndimage.binary_fill_holes(m), d


def read_poses(video: Path):
    clean, prev = [], None
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), f"{tmp}/f%04d.png"], check=True)
        for i, f in enumerate(sorted(Path(tmp).glob("f*.png"))):
            a = np.asarray(Image.open(f).convert("RGB"))
            g = a.mean(axis=2)
            if prev is not None and np.abs(g - prev).mean() < 0.5:   # quadro repetido
                continue
            prev = g
            if is_clean(a):
                m, d = silhouette(a)
                clean.append((i, m, d.astype(np.uint8)))
    poses = []
    for i, m, d in clean:
        p = poses[-1] if poses else None
        if p and i - p["last"] <= 4 and (p["masks"][-1] ^ m).sum() < 8000:   # mesma pose
            p["masks"].append(m)
            p["dens"].append(d)
            p["last"] = i
        else:
            poses.append({"first": i, "last": i, "masks": [m], "dens": [d]})
    for p in poses:
        p["mask"] = np.mean(p.pop("masks"), axis=0) >= 0.5
        p["dens"] = np.mean(p["dens"], axis=0).astype(np.float32)
    return poses


def best_loop(poses):
    best = (0.0, 0, 0)
    for k in range(len(poses)):
        for p in range(14, 23):
            if k + p >= len(poses) or any(poses[j + 1]["first"] - poses[j]["last"] > 6 for j in range(k, k + p)):
                break
            a, b = poses[k]["mask"], poses[k + p]["mask"]
            s = (a & b).sum() / max(1, (a | b).sum())
            if s > best[0]:
                best = (s, k, p)
    s, k, p = best
    print(f"· passada: {p} poses (quadros {poses[k]['first']}..{poses[k + p - 1]['last']}), fecha o loop com {s:.3f}")
    return poses[k:k + p]


# ======================================================================
#  2. Chão: patas apoiadas, altura e velocidade
# ======================================================================
def feet(m):
    H = m.shape[0]
    has = m.any(axis=0)
    bot = np.where(has, H - 1 - np.argmax(m[::-1], axis=0), -1).astype(float)
    b = ndimage.maximum_filter1d(bot, 3)
    pk, _ = signal.find_peaks(np.where(b < 0, 0, b), prominence=18, distance=12)
    ys = np.where(m.any(axis=1))[0]
    lim = ys.min() + 0.55 * (ys.max() - ys.min())
    return [(int(x), int(b[x])) for x in pk if b[x] > lim]


def ground_track(masks):
    """Correntes de pés que andam para trás (= apoiados). Devolve altura do chão por pose,
    velocidade (px/pose) e os eventos de toque/impulso."""
    n = len(masks)
    fs = [feet(m) for m in masks]
    low = np.percentile([max(y for _, y in f) for f in fs if f], 75)
    fs = [[(x, y) for x, y in f if y >= low - 35] for f in fs]       # pés no alto (ou a cauda) não pisam
    nxt = {}
    for k in range(n):
        for a, (x, y) in enumerate(fs[k]):
            cand = [(abs(x2 - x + 60), b) for b, (x2, y2) in enumerate(fs[(k + 1) % n])
                    if -95 <= x2 - x <= -25 and abs(y2 - y) <= 25]
            if cand:
                nxt[(k, a)] = (min(cand)[1])
    has_prev = {((k + 1) % n, b) for (k, a), b in nxt.items()}
    chains = []
    for k in range(n):
        for a in range(len(fs[k])):
            if (k, a) in has_prev or (k, a) not in nxt:
                continue
            ch, cur = [(k, a)], (k, a)
            while cur in nxt and len(ch) < n:
                cur = ((cur[0] + 1) % n, nxt[cur])
                ch.append(cur)
            if len(ch) >= 3:
                ys = [fs[kk][aa][1] for kk, aa in ch]
                ch = [c for c, y in zip(ch, ys) if y >= np.median(ys) - 12]   # tira a chegada e a saída no ar
                if len(ch) >= 2:
                    chains.append(ch)
    g = np.full(n, np.nan)
    dxs = []
    events = []
    for ch in chains:
        pts = [(k, *fs[k][a]) for k, a in ch]
        for k, x, y in pts:
            g[k] = y if np.isnan(g[k]) else max(g[k], y)
        dxs += [pts[j + 1][1] - pts[j][1] for j in range(len(pts) - 1)]
        events.append(("toque", *pts[0]))
        events.append(("impulso", *pts[-1]))
    ok = ~np.isnan(g)
    idx = np.arange(n)
    g = np.interp(idx, np.concatenate([idx[ok] - n, idx[ok], idx[ok] + n]), np.tile(g[ok], 3))
    g = ndimage.median_filter(g, size=3, mode="wrap")
    g = wrap_smooth(g, 0.7)
    speed = -float(np.median(dxs))
    stance = [[] for _ in range(n)]
    for ch in chains:
        for k, a in ch:
            stance[k].append(fs[k][a][0])
    print(f"· chão: {len(chains)} apoios por passada, {speed:.0f} px por pose; "
          f"o corpo sobe/desce {g.max() - g.min():.0f} px")
    return g, speed, events, stance


def shift_rows(a, dy):
    out = np.zeros_like(a)
    if dy > 0:
        out[dy:] = a[:-dy]
    elif dy < 0:
        out[:dy] = a[-dy:]
    else:
        out[:] = a
    return out


# ======================================================================
#  3. Aparência
# ======================================================================
class Engraving:
    """Tigre de perfil (gravura): mapa de listras (faixas escuras entre os traços claros)."""

    def __init__(self, path: Path):
        rgb = np.asarray(Image.open(path).convert("RGB")).astype(float) / 255
        g = rgb[:, :, 1]
        fg = ndimage.binary_fill_holes(ndimage.binary_closing(ndimage.gaussian_filter(g, 3) > 0.07, iterations=6))
        bp = ndimage.gaussian_filter(g, 2.0) - ndimage.gaussian_filter(g, 10.0)
        t = np.percentile(bp[fg], 30)
        self.stripe = np.clip((t - bp) / 0.02 + 0.5, 0, 1)          # 1 = listra
        self.hind = self.axis_profile(P_HIND)
        self.front = self.axis_profile(P_FRONT)
        tail = self.axis_profile(P_TAIL)
        tail[int(len(tail) * 0.86):] = 1.0                           # ponta da cauda escura
        self.tail = tail

    def axis_profile(self, axis, n=64):
        (x0, y0), (x1, y1) = axis
        ln = math.hypot(x1 - x0, y1 - y0)
        nx, ny = -(y1 - y0) / ln, (x1 - x0) / ln
        out = []
        for t in np.linspace(0, 1, n):
            cx, cy = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            off = np.linspace(-LEG_HALF, LEG_HALF, 9)
            out.append(self.sample(cx + nx * off, cy + ny * off).mean())
        return (np.array(out) > 0.5).astype(float)

    def sample(self, x, y):
        return ndimage.map_coordinates(self.stripe, [np.asarray(y), np.asarray(x)], order=1, mode="nearest")


def curve(pts, u):
    t = np.linspace(0, 1, len(pts))
    return np.interp(u, t, pts[:, 0]), np.interp(u, t, pts[:, 1])


PART_BODY, PART_HIND, PART_FRONT, PART_TAIL = 1, 2, 3, 4


def body_fields(m, shade, ref: Engraving):
    """Listra (0..1), luz do pelo e parte do corpo, na resolução do vídeo."""
    H, W = m.shape
    torso = largest(ndimage.binary_opening(m, structure=disk(25)))
    ys, xs = np.where(torso)
    x_l, x_r = xs.min(), xs.max()
    yy, xx = np.mgrid[0:H, 0:W]
    stripe = np.zeros((H, W), np.float32)
    part = np.zeros((H, W), np.uint8)

    top = np.full(W, np.nan)
    bot = np.full(W, np.nan)
    for x in np.where(torso.any(axis=0))[0]:
        c = np.where(torso[:, x])[0]
        top[x], bot[x] = c.min(), c.max()
    ok = ~np.isnan(top)
    xv = np.arange(W)[ok]
    top_s = np.interp(np.arange(W), xv, ndimage.gaussian_filter1d(top[ok], 8))
    bot_s = np.interp(np.arange(W), xv, ndimage.gaussian_filter1d(bot[ok], 8))

    u = np.clip((xx - x_l) / max(1, x_r - x_l), 0, 1)
    u = TEX_U[0] + u * (TEX_U[1] - TEX_U[0])
    v = np.clip((yy - top_s[xx]) / np.maximum(1, bot_s[xx] - top_s[xx]), 0, 1)
    bx, by = curve(P_BACK, u)
    lx, ly = curve(P_BELLY, u)
    part[torso] = PART_BODY
    stripe[torso] = ref.sample((bx + (lx - bx) * v)[torso], (by + (ly - by) * v)[torso])

    limbs = m & ~torso
    dist = ndimage.distance_transform_edt(~torso)
    ring = ndimage.binary_dilation(torso, iterations=3) & ~torso
    lab, n = ndimage.label(limbs)
    x_mid = (x_l + x_r) / 2
    for i in range(1, n + 1):
        reg = lab == i
        if reg.sum() < 60:
            part[reg] = PART_BODY
            continue
        d = dist[reg]
        t = np.clip(d / max(1.0, d.max()), 0, 1)
        att = reg & ring
        ay, ax = np.array(np.where(att if att.any() else reg)).mean(axis=1)
        axi = int(np.clip(round(ax), 0, W - 1))
        v_att = (ay - top_s[axi]) / max(1.0, bot_s[axi] - top_s[axi])
        if v_att < 0.5 and ax < x_l + 90:                  # cauda: sai do alto do quadril
            part[reg], prof = PART_TAIL, ref.tail
        elif ax > x_mid:
            part[reg], prof = PART_FRONT, ref.front
        else:
            part[reg], prof = PART_HIND, ref.hind
        stripe[reg] = np.interp(t, np.linspace(0, 1, len(prof)), prof)

    # pelo branco: a sombra do render só escurece de verdade a barriga e as patas de trás
    fur = np.where(part == PART_BODY, 1.0 - 0.45 * shade ** 1.6, 1.0 - 0.6 * shade ** 1.2)
    return stripe * m, fur * m, part


def dither_matrix(rows):
    rng = np.random.default_rng(5)
    nz = rng.random((rows, C))
    nz = nz - ndimage.gaussian_filter(nz, 1.0)
    return (nz - nz.mean()) / (nz.std() + 1e-6)


def to_cells(a, box, rows):
    x0, y0 = box
    ph, pw = int(round(rows * PX)), int(round(C * PX))
    src = Image.fromarray(a.astype(np.float32))
    # recorte + reamostragem para múltiplo exato da célula (PX não é inteiro)
    crop = src.crop((x0, y0, x0 + pw, y0 + ph)).resize((C * 6, rows * 6), Image.BILINEAR)
    return np.asarray(crop, np.float32).reshape(rows, 6, C, 6).mean(axis=(1, 3))


def build_cells(m, shade, ref, box, rows, dither, face=None):
    stripe, fur, part = body_fields(m, shade, ref)
    cov = to_cells(m.astype(np.float32), box, rows)
    covn = np.maximum(cov, 1e-6)
    strc = to_cells(stripe, box, rows) / covn
    clear = to_cells(((1 - stripe) * m).astype(np.float32), box, rows)
    lightc = to_cells((fur * (1 - stripe)).astype(np.float32), box, rows) / np.maximum(clear, 1e-6)
    partc = np.zeros((rows, C), np.uint8)
    best = np.zeros((rows, C), np.float32)
    for pid in (PART_BODY, PART_HIND, PART_FRONT, PART_TAIL):
        f = to_cells((part == pid).astype(np.float32), box, rows)
        partc[f > best] = pid
        best = np.maximum(best, f)
    sm = ndimage.gaussian_filter(stripe, 2.5)
    gy, gx = np.gradient(sm)
    gxc, gyc = to_cells(gx, box, rows), to_cells(gy, box, rows)

    limb = (partc == PART_HIND) | (partc == PART_FRONT) | (partc == PART_TAIL)
    inside = (cov > 0.35) | ((cov > 0.2) & limb)          # patas e cauda finas não se partem
    edge = inside & ~ndimage.binary_erosion(inside)
    is_stripe = inside & (strc >= 0.45)
    val = np.where(inside, lightc * np.clip(cov * 1.5, 0, 1), 0) + 0.08 * dither * inside
    lv = np.zeros((rows, C), np.uint8)
    for i, th in enumerate(THRESH):
        lv[(val >= th) & inside] = i + 1
    lv[inside & (lv == 0)] = 1
    fur_lv = lv.copy()                                 # nível do pelo sem as listras
    lv[is_stripe & ~limb & ~edge] = 0                  # listra no corpo: buraco preto
    lv[is_stripe & (limb | edge)] = 1                  # nas patas/cauda/contorno: ponto bem escuro

    asc = np.full((rows, C), -1, np.int8)
    yy, xx = np.mgrid[0:rows, 0:C]
    near = ndimage.binary_dilation(is_stripe, structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]]) & ~is_stripe
    cand = inside & near & (partc == PART_BODY) & ~edge & (strc > 0.18) & (((xx + 2 * yy) % 3) == 0)
    ang = (np.degrees(np.arctan2(gyc, gxc)) + 180) % 180
    ch = np.where((ang < 22.5) | (ang >= 157.5), 0, np.where(ang < 67.5, 3, np.where(ang < 112.5, 1, 2)))
    asc[cand] = ch[cand]

    if face is not None:
        complete_head(lv, asc, inside, fur_lv, m, box, face)
    lv[asc >= 0] = 0
    return lv, asc, inside


def face_template(path: Path):
    """Pixel art -> (dentro, preto, contorno) da parte de cima da cabeça, em pixels da arte."""
    a = np.asarray(Image.open(path).convert("RGB")).astype(float)
    H, W = a.shape[:2]
    size = 1
    for s in range(2, 41):                             # maior bloco em que cada pixel é uma cor só
        if H % s or W % s:
            continue
        blk = a.reshape(H // s, s, W // s, s, 3)
        if np.percentile(blk.std(axis=(1, 3)).max(axis=-1), 99) < 15:
            size = s
    g = np.median(a.reshape(H // size, size, W // size, size, 3).transpose(0, 2, 1, 3, 4)
                  .reshape(H // size, W // size, -1, 3), axis=2) / 255
    bgc = np.median(np.concatenate([g[0], g[-1], g[:, 0], g[:, -1]]), axis=0)
    fg = largest(np.abs(g - bgc).max(axis=-1) > 0.06)    # só o tigre (sem a borboleta)
    black = fg & (g.max(axis=-1) < 0.30)
    rim = fg & ndimage.binary_dilation(~fg)
    x0, y0, x1, y1 = FACE_BOX
    return fg[y0:y1, x0:x1], black[y0:y1, x0:x1], rim[y0:y1, x0:x1]


def complete_head(lv, asc, inside, fur_lv, m, box, face):
    """Completa a cabeça do render com a parte de cima da pixel art (1 pixel = 1 célula).
    Onde a arte tem preto: listra/olho (no contorno, ponto bem escuro). Onde tem pelo: o nível do
    pelo do render (o mesmo brilho do corpo). Acima do topo da cabeça entra a orelha."""
    fg, black, rim = face
    rows = lv.shape[0]
    x0, y0 = FACE_BOX[0], FACE_BOX[1]
    nx, ny = nose_tip(m)
    nc = (nx - box[0]) / PX
    ec = int(round(nc - (FACE_NOSE_COL - FACE_EAR_COL)))
    col = inside[:, max(0, ec - 1):ec + 2].any(axis=1)
    if not col.any():
        return
    ox = int(round(nc)) - FACE_NOSE_COL              # célula = pixel da arte + deslocamento
    oy = int(np.where(col)[0].min()) - FACE_TOP_ROW
    near = ndimage.distance_transform_edt(~inside, return_distances=False, return_indices=True)
    for ry in range(fg.shape[0]):
        for rx in range(fg.shape[1]):
            if not fg[ry, rx]:
                continue
            ay, ax = ry + y0, rx + x0
            y, x = ay + oy, ax + ox
            if not (0 <= y < rows and 0 <= x < C):
                continue
            asc[y, x] = -1
            ear = ay < FACE_TOP_ROW
            src = fur_lv[y, x] if inside[y, x] else fur_lv[near[0][y, x], near[1][y, x]]
            if ear:
                lv[y, x] = 2 if not black[ry, rx] else max(4, src)     # orelha: borda clara, miolo escuro
            elif black[ry, rx]:
                lv[y, x] = 1 if rim[ry, rx] else 0
            else:
                lv[y, x] = max(1, src)
            inside[y, x] = True
    # frente da cara e mandíbula seguem o contorno da arte: o que o render tem além dele (ponta do
    # focinho fino, mandíbula aberta pendurada) sai
    for ry in range(FACE_TOP_ROW - y0, fg.shape[0]):
        xs = np.where(fg[ry])[0]
        y = ry + y0 + oy
        if not len(xs) or not 0 <= y < rows:
            continue
        right = xs.max() + x0 + ox
        for x in range(right + 1, min(C, right + 9)):
            inside[y, x] = False
            lv[y, x] = 0
            asc[y, x] = -1
    for y in range(fg.shape[0] + y0 + oy, min(rows, fg.shape[0] + y0 + oy + FACE_JAW_ROWS)):
        for x in range(max(0, FACE_JAW_COL + ox), min(C, FACE_NOSE_COL + ox + 3)):
            inside[y, x] = False
            lv[y, x] = 0
            asc[y, x] = -1
    # pedacinhos soltos que sobraram na frente da cara
    lab, n = ndimage.label(inside)
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(ys) < 6 and xs.min() >= x0 + ox:
            inside[ys, xs] = False
            lv[ys, xs] = 0
            asc[ys, xs] = -1


def nose_tip(m):
    """Ponta do focinho do render: o ponto mais à frente na faixa da cabeça."""
    core = largest(ndimage.binary_opening(m, structure=disk(27)))
    xr = np.where(core.any(axis=0))[0].max()
    reg = m.copy()
    reg[:, :xr - 130] = False
    top = np.where(reg.any(axis=1))[0].min()
    band = reg[top:top + 75]
    by, bx = np.where(band)
    nx = bx.max()
    return float(nx), float(by[bx >= nx - 2].mean() + top)


# ======================================================================
#  5. Chão e poeira
# ======================================================================
def ground_layers(n, rows, ground_row, speed, events, stance, box):
    """Por quadro: linha do chão, 2ª fileira, marcas que passam, pegadas + poeira."""
    rng = np.random.default_rng(11)
    period = int(round(speed * n))
    speed = period / n                                    # o chão fecha o loop sem corte
    base = np.zeros((n, rows, C), bool)
    base2 = np.zeros((n, rows, C), bool)
    mark = np.zeros((n, rows, C), bool)
    dust = np.zeros((n, rows, C), bool)
    xs = np.arange(C)

    def cell_x(px):
        return (px - box[0]) / PX

    base[:, ground_row, :] = (xs % 2) == 0
    if ground_row + 1 < rows:                             # segunda fileira, mais apagada (dá chão, não só linha)
        base2[:, ground_row + 1, :] = (xs % 2) == 1
    # marcas soltas: traços curtos (parecem riscar quando passam rápido)
    marks = []
    pos = 0
    while pos < period:
        pos += rng.integers(18, 34)
        marks.append((pos % period, rng.integers(2, 4), int(rng.choice([0, 0, 1, 2]))))
    for k in range(n):
        for x0, ln, dy in marks:
            x = (x0 - k * speed) % period
            for j in range(ln):
                xi = int(round(x)) + j
                if 0 <= xi < C and ground_row + dy < rows:
                    mark[k, ground_row + dy, xi] = True
    # pegadas: sob cada pata apoiada e mais 3 quadros depois do impulso, correndo com o chão
    for k in range(n):
        for px in stance[k]:
            x = int(round(cell_x(px)))
            for xi in (x - 1, x, x + 1):
                if 0 <= xi < C:
                    dust[k, ground_row, xi] = True
    for kind, k0, px, _ in [(e[0], e[1], e[2], None) for e in events if e[0] == "impulso"]:
        x = cell_x(px)
        for a in range(1, 4):
            k = (k0 + a) % n
            xi = int(round(x - a * speed))
            for j in (xi - 1, xi):
                if 0 <= j < C and rng.random() < 1 - a / 4:
                    dust[k, ground_row, j] = True
    # poeira: pontinhos que sobem e ficam para trás quando a pata toca e quando empurra
    parts = []
    for kind, k0, px, py in [(e[0], e[1], e[2], e[3]) for e in events]:
        x = cell_x(px)
        many = 16 if kind == "toque" else 22
        for _ in range(many):
            if kind == "toque":
                vx = -speed * rng.uniform(0.15, 0.55) + rng.normal(0, 0.35)
                vy = -rng.uniform(0.15, 0.55)
            else:
                vx = -speed * rng.uniform(0.55, 1.05) + rng.normal(0, 0.4)
                vy = -rng.uniform(0.3, 0.9)
            parts.append((k0, x + rng.normal(0, 1.0), ground_row - 1 - rng.uniform(0, 0.8), vx, vy,
                          int(rng.integers(6, 12)), int(rng.random() < 0.4)))
    for k0, x, y, vx, vy, life, wide in parts:
        for a in range(life):
            k = (k0 + a) % n
            px = x + vx * a
            py = min(ground_row - 1, y + vy * a + 0.09 * a * a)
            cx, cy = int(round(px)), int(round(py))
            if 0 <= cy < rows and rng.random() < 1.0 - 0.75 * a / life:
                for xx in range(cx, cx + 1 + (wide and a < life // 2)):   # grãos maiores no começo
                    if 0 <= xx < C:
                        dust[k, cy, xx] = True
    return base, base2, mark & ~dust, dust


# ======================================================================
#  6. Saída
# ======================================================================
def glyph_paths():
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont

    font = TTFont(FONT)
    gs = font.getGlyphSet()
    cmap = font.getBestCmap()
    upm = font["head"].unitsPerEm
    asc, desc = 820, -230
    s = 0.94 / ((asc - desc) / upm) / upm
    out = {}
    for ch in GLYPHS:
        name = cmap[ord(ch)]
        adv = gs[name].width
        pen = SVGPathPen(gs, ntos=lambda v: f"{v:.3f}")
        gs[name].draw(TransformPen(pen, (s, 0, 0, -s, 0.5 - adv * s / 2, 0.03 + asc * s)))
        out[ch] = pen.getCommands()
    return out


def png_bands(bands):
    img = Image.fromarray(np.vstack(bands).astype(np.uint8) * 255, "L").convert("1")
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def preview(lv, asc, base, mark, dust, cell=7):
    rows = lv.shape[0]
    img = Image.new("RGB", (C * cell, rows * cell), "#000000")
    d = ImageDraw.Draw(img)

    def dot(x, y, size, col):
        r_ = cell * size / 2
        cx, cy = x * cell + cell / 2, y * cell + cell / 2
        d.ellipse((cx - r_, cy - r_, cx + r_, cy + r_), fill=col)

    for y in range(rows):
        for x in range(C):
            if dust[y, x]:
                dot(x, y, GROUND_SIZE[3], GROUND_COL[3])
            elif mark[y, x]:
                dot(x, y, GROUND_SIZE[2], GROUND_COL[2])
            elif base[y, x]:
                dot(x, y, GROUND_SIZE[0], GROUND_COL[0])
            if asc[y, x] >= 0:
                d.text((x * cell + cell / 2, y * cell + cell / 2), GLYPHS[asc[y, x]], fill=ASC_COL, anchor="mm")
            elif lv[y, x]:
                dot(x, y, DOT_SIZE[lv[y, x] - 1], DOT_COL[lv[y, x] - 1])
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corrida", type=Path, required=True, help="vídeo da onça correndo (movimento)")
    ap.add_argument("--tigre", type=Path, required=True, help="imagem do tigre de perfil (listras)")
    ap.add_argument("--pixelart", type=Path, required=True, help="tigre em pixel art de perfil (completa a cabeça)")
    ap.add_argument("--previa", type=Path, help="salva PNGs de prévia nessa pasta")
    args = ap.parse_args()

    stride = best_loop(read_poses(args.corrida))
    n = len(stride)
    masks = [p["mask"] for p in stride]
    g, speed_px, events, stance = ground_track(masks)
    G = int(round(np.median(g)))
    offs = [int(round(G - gk)) for gk in g]
    masks = [shift_rows(m, o) for m, o in zip(masks, offs)]
    dens = [shift_rows(ndimage.gaussian_filter(p["dens"], 3.0), o) for p, o in zip(stride, offs)]
    events = [(kind, k, x, y + offs[k]) for kind, k, x, y in events]
    allv = np.concatenate([d[m] for d, m in zip(dens, masks)])
    lo, hi = np.percentile(allv, [5, 96])
    shades = [np.clip((d - lo) / (hi - lo), 0, 1) for d in dens]

    # caixa: centraliza o animal; o chão fica 1 linha abaixo das patas
    xs_all = np.concatenate([np.where(m.any(axis=0))[0] for m in masks])
    x0 = int(round((xs_all.min() + xs_all.max() + 14 * PX) / 2 - C * PX / 2))
    top_px = min(np.where(m.any(axis=1))[0].min() for m in masks)
    y0 = int(round(top_px - 2 * PX))
    ground_row = int((G - y0) // PX)                       # a pata apoiada pisa nessa linha
    rows = ground_row + 3
    box = (x0, y0)

    ref = Engraving(args.tigre)
    dither = dither_matrix(rows)
    face = face_template(args.pixelart)
    cells = [build_cells(m, s, ref, box, rows, dither, face) for m, s in zip(masks, shades)]
    base, base2, mark, dust = ground_layers(n, rows, ground_row, speed_px / PX, events, stance, box)

    images, seq, seen = [], [], {}
    for k, (lv, asc, inside) in enumerate(cells):
        bands = ([lv == i + 1 for i in range(len(THRESH))]
                 + [asc == gl for gl in range(len(GLYPHS))]
                 + [base[k] & ~inside & ~mark[k] & ~dust[k], base2[k] & ~inside & ~mark[k] & ~dust[k],
                    mark[k] & ~inside, dust[k] & ~inside]
                 + [inside])
        b64 = png_bands(bands)
        if b64 not in seen:
            seen[b64] = len(images)
            images.append(b64)
        seq.append(seen[b64])

    widths = [np.ptp(np.where(c[2].any(axis=0))[0]) for c in cells]
    layers = ([{"tipo": "ponto", "tamanho": s, "cor": c} for s, c in zip(DOT_SIZE, DOT_COL)]
              + [{"tipo": "glifo", "glifo": gl, "cor": ASC_COL} for gl in GLYPHS]
              + [{"tipo": "ponto", "tamanho": s, "cor": c, "nome": nm}
                 for s, c, nm in zip(GROUND_SIZE, GROUND_COL, ("chao", "chao_2", "chao_marcas", "poeira"))])
    data = {
        "fonte": ("movimento: uma passada da onça correndo (render 3D); aparência: tigre de perfil "
                  "(gravura). Gerado por scripts/tiger/make_tiger.py"),
        "colunas": C, "linhas": rows, "fps": FPS, "fade": FADE,
        "camadas": layers,
        "glifos": glyph_paths(),
        "camada_silhueta": True,
        "quadro_parado": int(np.argmax(widths)),
        "imagens": images,
        "sequencia": seq,
        "fundo": {"tipo": "nenhum"},
    }
    OUT.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(f"· {OUT.relative_to(ROOT)}: {C} x {rows} células, {len(seq)} quadros a {FPS} fps, "
          f"{OUT.stat().st_size // 1024} KB")
    if args.previa:
        args.previa.mkdir(parents=True, exist_ok=True)
        for k, (lv, asc, inside) in enumerate(cells):
            preview(lv, asc, (base[k] | base2[k]) & ~inside, mark[k] & ~inside, dust[k] & ~inside).save(
                args.previa / f"t{k:02d}.png")


if __name__ == "__main__":
    main()
