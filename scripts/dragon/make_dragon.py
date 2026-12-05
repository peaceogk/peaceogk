#!/usr/bin/env python3
"""
Dragão em matriz de pixels (pixel art / dot matrix) para o card do terminal.

Gera assets/dragon-anim.json: cada quadro guarda, para cada nível de luz,
uma máscara 1-bit (PNG minúsculo) dizendo quais células acendem. O card
(scripts/gen_card.py) desenha cada nível como quadradinhos de um tamanho e
de um tom de azul, e funde os quadros suavemente (sem JavaScript).

O dragão é desenhado por código (vetores), então dá para mexer na pose,
nas asas, na cauda e no tempo de cada fase aqui em cima.

Roda no seu PC:  pip install numpy scipy pillow
                 python3 scripts/dragon/make_dragon.py [--preview pasta]
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "dragon-anim.json"

# ---------------------------------------------------------------- matriz
C, R = 72, 60            # colunas x linhas
SS = 8                   # supersampling (subpixels por célula, por eixo)

# ---------------------------------------------------------------- tempo
FPS = 10                 # quadros-chave por segundo (o navegador interpola entre eles)
T_FORM = 3.4             # formação (bloom)
T_IDLE = 8.0             # respiração / asas (2 batidas)
T_DISS = 2.6             # volta ao estado inicial (transição do loop)
FLAP = 4.0               # período da batida de asa
TOTAL = T_FORM + T_IDLE + T_DISS

# ---------------------------------------------------------------- níveis de luz
# limiar mínimo de cada nível (1..5); abaixo do 1º fica só o pontinho do fundo
THRESH = [0.10, 0.24, 0.42, 0.62, 0.84]


# ======================================================================
#  Geometria
# ======================================================================
def catmull(pts, n=12):
    """Curva suave passando pelos pontos (Catmull-Rom)."""
    pts = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = (np.array(p, float) for p in pts[i - 1:i + 3])
        for s in np.linspace(0, 1, n, endpoint=False):
            s2, s3 = s * s, s * s * s
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * s + (2 * p0 - 5 * p1 + 4 * p2 - p3) * s2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * s3))
    out.append(np.array(pts[-2], float))
    return np.array(out)


def rot(p, c, ang):
    """Gira o ponto p em volta de c (graus)."""
    a = math.radians(ang)
    dx, dy = p[0] - c[0], p[1] - c[1]
    return (c[0] + dx * math.cos(a) - dy * math.sin(a), c[1] + dx * math.sin(a) + dy * math.cos(a))


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def ease_out(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def ease_io(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


class Canvas:
    """Camadas desenhadas em alta resolução (SS subpixels por célula)."""

    def __init__(self):
        self.w, self.h = C * SS, R * SS

    def new(self):
        img = Image.new("L", (self.w, self.h), 0)
        return img, ImageDraw.Draw(img)

    @staticmethod
    def P(p):
        return (p[0] * SS, p[1] * SS)

    def tube(self, draw, pts, radii, n=14):
        """Tubo com espessura variável (pescoço, corpo, cauda, patas)."""
        line = catmull(pts, n)
        rr = np.interp(np.linspace(0, 1, len(line)), np.linspace(0, 1, len(radii)), radii)
        for (x, y), r in zip(line, rr):
            r *= SS
            draw.ellipse((x * SS - r, y * SS - r, x * SS + r, y * SS + r), fill=255)
        return line, rr

    def poly(self, draw, pts):
        draw.polygon([self.P(p) for p in pts], fill=255)

    def line(self, draw, a, b, w):
        draw.line([self.P(a), self.P(b)], fill=255, width=max(1, int(w * SS)))
        r = w * SS / 2
        for p in (a, b):
            x, y = self.P(p)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=255)


def membrane_edge(a, b, toward, depth=0.22, n=10):
    """Borda da membrana entre duas pontas de dedo, curvada para dentro (vieira)."""
    mid = lerp(a, b, 0.5)
    ctrl = lerp(mid, toward, depth)
    pts = []
    for s in np.linspace(0, 1, n):
        q0 = lerp(a, ctrl, s)
        q1 = lerp(ctrl, b, s)
        pts.append(lerp(q0, q1, s))
    return pts


# ======================================================================
#  Pose do dragão no instante t
# ======================================================================
def pose(t: float, unfold: float = 1.0) -> dict:
    """Pontos-chave do corpo. unfold: 0 = asas fechadas, 1 = abertas."""
    ph = 2 * math.pi * t / FLAP
    flap = math.sin(ph)                         # -1..1
    bob = 0.35 * math.sin(ph + math.pi)         # corpo desce quando a asa sobe
    head_bob = 0.45 * math.sin(ph + math.pi - 0.7)

    def B(x, y):
        return (x, y + bob)

    p = {}
    # corpo (quadril -> peito)
    p["spine"] = [B(25.5, 37.6), B(31, 36.6), B(37, 35.4), B(42.5, 33.6)]
    p["spine_r"] = [4.6, 5.8, 6.0, 5.4]
    # pescoço em S até a cabeça
    hb = head_bob
    p["neck"] = [B(43.5, 32.5), (47.6, 27.0 + bob * 0.8 + hb * 0.3), (48.8, 21.4 + hb * 0.6),
                 (50.6, 16.6 + hb * 0.85), (52.6, 13.8 + hb)]
    p["neck_r"] = [4.4, 3.5, 2.9, 2.5, 2.4]
    hx, hy = 54.0, 12.9 + hb
    p["head_c"] = (hx, hy)
    # cauda (ondulando com atraso de fase)
    tail0 = [(24.0, 38.6), (17.5, 41.6), (12.0, 46.2), (9.6, 51.6), (12.6, 55.4), (18.2, 55.0), (21.6, 53.2)]
    tail = []
    for i, (x, y) in enumerate(tail0):
        k = i / (len(tail0) - 1)
        tail.append((x + 0.35 * k * math.sin(ph - 1.1 * i), y + bob * (1 - k) + 0.55 * k * math.sin(ph - 0.9 * i)))
    p["tail"] = tail
    p["tail_r"] = [4.0, 3.0, 2.2, 1.6, 1.15, 0.85, 0.6]
    # patas
    p["hind"] = [B(27.5, 39.5), B(30.6, 45.2), B(28.2, 49.4), B(30.8, 50.6)]
    p["hind_r"] = [3.6, 2.2, 1.35, 1.0]
    p["front"] = [B(41.2, 37.4), B(43.6, 42.0), B(46.6, 43.6)]
    p["front_r"] = [2.5, 1.55, 1.1]
    p["far_hind"] = [B(30.0, 39.0), B(33.4, 44.2), B(32.0, 48.6), B(34.4, 49.6)]
    p["far_front"] = [B(44.0, 36.6), B(46.8, 40.6), B(49.4, 41.6)]

    # asa de perto: ombro, cotovelo, pulso e pontas dos dedos
    S = B(37.5, 30.6)
    open_pts = {
        "E": (32.4, 20.6), "W": (36.4, 7.6),
        "F": [(26.0, 3.6), (16.8, 8.6), (11.0, 18.8), (13.6, 29.0)],
    }
    fold_pts = {   # asa recolhida junto ao corpo (início do bloom)
        "E": (33.6, 27.0), "W": (35.8, 22.0),
        "F": [(31.6, 21.6), (28.2, 24.2), (26.4, 28.2), (26.8, 32.0)],
    }
    u = ease_out(unfold)
    ang = -7.5 * flap * u                      # batida suave
    spread = 1 + 0.05 * flap * u

    def wingpt(a, b):
        q = lerp(a, b, u)
        q = (q[0], q[1] + bob)
        q = lerp(S, q, spread) if spread != 1 else q
        return rot(q, S, ang)

    p["S"] = S
    p["E"] = wingpt(fold_pts["E"], open_pts["E"])
    p["W"] = wingpt(fold_pts["W"], open_pts["W"])
    p["F"] = [wingpt(a, b) for a, b in zip(fold_pts["F"], open_pts["F"])]
    p["wing_back"] = B(26.0, 34.8)              # onde a membrana prende no corpo

    # asa de longe (atrás, só as pontas aparecem por cima)
    S2 = B(41.0, 29.6)
    far_open = {"W": (43.6, 6.2), "F": [(35.4, 1.6), (29.6, 4.8)]}
    far_fold = {"W": (41.4, 23.0), "F": [(38.8, 22.4), (37.4, 25.0)]}
    ang2 = -6.0 * math.sin(ph - 0.25) * u

    def farpt(a, b):
        q = lerp(a, b, u)
        return rot((q[0], q[1] + bob), S2, ang2)

    p["S2"] = S2
    p["W2"] = farpt(far_fold["W"], far_open["W"])
    p["F2"] = [farpt(a, b) for a, b in zip(far_fold["F"], far_open["F"])]
    p["unfold"] = u
    return p


# ======================================================================
#  Desenho e luz
# ======================================================================
def render(p: dict, blink: float = 0.0) -> np.ndarray:
    """Intensidade 0..1 por célula (C x R) para uma pose."""
    cv = Canvas()
    layers = []   # (máscara 0..1, tom 0..1 ou mapa, nome)

    # ---- asa de longe (mais escura, atrás do pescoço)
    m, d = cv.new()
    edge = [p["S2"], p["W2"]]
    tips = [p["W2"]] + p["F2"]
    for a, b in zip(tips, tips[1:]):
        edge += membrane_edge(a, b, p["S2"], 0.18)
    edge += [p["S2"]]
    cv.poly(d, edge)
    far = np.asarray(m, float) / 255
    m, d = cv.new()
    cv.line(d, p["S2"], p["W2"], 0.9)
    for f in p["F2"]:
        cv.line(d, p["W2"], f, 0.45)
    far_b = np.asarray(m, float) / 255
    far_rim = (far > 0.5) & ~ndimage.binary_erosion(far > 0.5, iterations=int(SS * 0.8))
    layers.append((np.maximum(far, far_b), 0.13 + 0.10 * far_rim + 0.18 * far_b, "far"))

    # ---- patas de longe
    m, d = cv.new()
    cv.tube(d, p["far_hind"], [2.6, 1.7, 1.1, 0.8])
    cv.tube(d, p["far_front"], [1.9, 1.2, 0.9])
    layers.append((np.asarray(m, float) / 255, 0.30, "farlegs"))

    # ---- corpo inteiro (cauda, tronco, pescoço, cabeça, patas de perto)
    m, d = cv.new()
    cv.tube(d, p["tail"], p["tail_r"])
    cv.tube(d, p["spine"], p["spine_r"])
    cv.tube(d, p["neck"], p["neck_r"])
    hx, hy = p["head_c"]
    d.ellipse(((hx - 3.9) * SS, (hy - 3.0) * SS, (hx + 3.0) * SS, (hy + 2.6) * SS), fill=255)
    # focinho (afinando até o nariz) e testa
    cv.poly(d, [(hx + 0.2, hy - 2.7), (hx + 3.4, hy - 1.9), (hx + 7.6, hy - 0.4), (hx + 8.7, hy + 0.9),
                (hx + 8.2, hy + 2.0), (hx + 1.0, hy + 2.9), (hx - 0.8, hy + 1.8)])
    # mandíbula
    cv.poly(d, [(hx - 2.0, hy + 1.3), (hx + 6.6, hy + 2.1), (hx + 5.7, hy + 3.4), (hx - 1.0, hy + 3.7)])
    cv.tube(d, p["hind"], p["hind_r"])
    cv.tube(d, p["front"], p["front_r"])
    # ponta da cauda (lança)
    t1, t2 = p["tail"][-2], p["tail"][-1]
    dirx, diry = t2[0] - t1[0], t2[1] - t1[1]
    L = math.hypot(dirx, diry) or 1
    dirx, diry = dirx / L, diry / L
    nx, ny = -diry, dirx
    tip = (t2[0] + dirx * 3.2, t2[1] + diry * 3.2)
    cv.poly(d, [(t2[0] + nx * 1.7, t2[1] + ny * 1.7), tip, (t2[0] - nx * 1.7, t2[1] - ny * 1.7),
                (t2[0] - dirx * 0.8, t2[1] - diry * 0.8)])
    body = np.asarray(m, float) / 255

    # volume: o corpo vira um "relevo" (mais alto no meio) e recebe luz de cima/esquerda
    h = ndimage.gaussian_filter(ndimage.distance_transform_edt(body > 0.5) / SS, 1.2 * SS)
    gy, gx = np.gradient(h)
    k = 0.22                                     # quanto maior, mais "achatado"
    nz = np.full_like(h, k)
    nl = np.sqrt(gx * gx + gy * gy + nz * nz)
    lx, ly, lz = -0.55, -0.70, 0.45
    ll = math.sqrt(lx * lx + ly * ly + lz * lz)
    lam = (-gx * lx - gy * ly + nz * lz) / (nl * ll)
    shade = 0.34 + 0.58 * np.clip(lam, 0, 1) ** 1.1
    # brilho especular discreto no alto das curvas
    shade += 0.20 * np.clip(lam - 0.86, 0, 1) / 0.14
    layers.append((body, shade, "body"))

    # ---- chifres e espinhos das costas
    m, d = cv.new()
    cv.poly(d, [(hx - 2.2, hy - 2.6), (hx - 8.8, hy - 7.6), (hx - 7.6, hy - 5.0), (hx - 1.0, hy - 0.6)])
    cv.poly(d, [(hx - 0.8, hy - 2.9), (hx - 4.8, hy - 9.4), (hx - 3.2, hy - 6.2), (hx + 0.8, hy - 1.6)])
    # garras das patas
    for leg in ("hind", "front"):
        fx, fy = p[leg][-1]
        for j in range(3):
            ox = fx + 0.4 + j * 0.9
            cv.poly(d, [(ox - 0.5, fy + 0.2), (ox + 0.9, fy + 1.6), (ox + 0.5, fy - 0.2)])
    spine_line = catmull(p["neck"][::-1] + p["spine"][::-1][1:] + p["tail"][1:4], 10)
    radii_line = np.interp(np.linspace(0, 1, len(spine_line)), [0, 0.25, 0.5, 0.75, 1],
                           [2.4, 3.6, 5.8, 4.6, 2.4])
    for i in range(6, len(spine_line) - 6, 9):
        (x0, y0), (x1, y1) = spine_line[i - 1], spine_line[i + 1]
        tx, ty = x1 - x0, y1 - y0
        tl = math.hypot(tx, ty) or 1
        tx, ty = tx / tl, ty / tl
        nx, ny = ty, -tx                         # para cima/fora
        if ny > 0:
            nx, ny = -nx, -ny
        bx, by = spine_line[i]
        r = radii_line[i]
        base = (bx + nx * (r - 0.6), by + ny * (r - 0.6))
        cv.poly(d, [(base[0] - tx * 1.3, base[1] - ty * 1.3), (base[0] + nx * 2.6 - tx * 1.2, base[1] + ny * 2.6 - ty * 1.2),
                    (base[0] + tx * 1.3, base[1] + ty * 1.3)])
    layers.append((np.asarray(m, float) / 255, 0.62, "spikes"))

    # ---- asa de perto: ossos primeiro (a membrana fica mais clara perto deles)
    S, E, Wr, F = p["S"], p["E"], p["W"], p["F"]
    m, d = cv.new()
    cv.line(d, S, E, 1.7)
    cv.line(d, E, Wr, 1.3)
    for i, f in enumerate(F):
        cv.line(d, Wr, f, 1.05 if i < 2 else 0.95)
    cv.poly(d, [Wr, (Wr[0] + 1.8, Wr[1] - 1.6), (Wr[0] + 0.5, Wr[1] + 0.7)])   # garra do polegar
    bones = np.asarray(m, float) / 255

    m, d = cv.new()
    edge = [S, E, Wr]
    tips = [Wr] + F
    for a, b in zip(tips, tips[1:]):
        edge += membrane_edge(a, b, Wr, 0.24)
    edge += membrane_edge(F[-1], p["wing_back"], Wr, 0.10)
    edge += [S]
    cv.poly(d, edge)
    memb = np.asarray(m, float) / 255
    near_bone = np.exp(-ndimage.distance_transform_edt(bones < 0.5) / (SS * 1.6))
    yy, xx = np.mgrid[0:cv.h, 0:cv.w] / SS
    dw = np.hypot(xx - Wr[0], yy - Wr[1])
    rim_band = (memb > 0.5) & ~ndimage.binary_erosion(memb > 0.5, iterations=int(SS * 0.9))
    memb_tone = 0.20 + 0.15 * near_bone - 0.05 * np.clip(dw / 22, 0, 1) + 0.17 * rim_band
    layers.append((memb, memb_tone, "wing"))
    bone_tone = 0.74 + 0.22 * np.clip((ndimage.gaussian_filter(bones, SS * 0.5) - 0.3), 0, 1)
    layers.append((bones, bone_tone, "bones"))

    # ---- composição (pintor: de trás para a frente)
    inten = np.zeros((cv.h, cv.w))
    alpha = np.zeros((cv.h, cv.w))
    for mask, tone, _ in layers:
        inten = inten * (1 - mask) + (tone * mask)
        alpha = np.maximum(alpha, mask)

    # olho (pontinho mais claro do desenho) e narina
    cell = inten.reshape(R, SS, C, SS).mean(axis=(1, 3))
    ex, ey = int(round(hx + 1.2)), int(round(hy - 0.9))
    if 0 <= ex < C and 0 <= ey < R:
        cell[ey, ex] = max(cell[ey, ex], 1.0 - 0.75 * blink)
    return np.clip(cell, 0, 1)


# ======================================================================
#  Linha do tempo: bloom -> idle -> volta
# ======================================================================
def reveal_field(union: np.ndarray, seed: tuple[int, int]) -> np.ndarray:
    """Distância 'por dentro do dragão' a partir do peito (0..1)."""
    from collections import deque
    dist = np.full(union.shape, np.inf)
    sy, sx = seed
    dist[sy, sx] = 0
    q = deque([(sy, sx)])
    nb = [(-1, 0, 1), (1, 0, 1), (0, -1, 1), (0, 1, 1), (-1, -1, 1.41), (-1, 1, 1.41), (1, -1, 1.41), (1, 1, 1.41)]
    while q:
        y, x = q.popleft()
        for dy, dx, w in nb:
            ny, nx = y + dy, x + dx
            if 0 <= ny < R and 0 <= nx < C and union[ny, nx] and dist[ny, nx] > dist[y, x] + w:
                dist[ny, nx] = dist[y, x] + w
                q.append((ny, nx))
    yy, xx = np.mgrid[0:R, 0:C]
    eu = np.hypot(yy - sy, xx - sx)
    dist[~np.isfinite(dist)] = eu[~np.isfinite(dist)] * 1.3
    rng = np.random.default_rng(11)
    noise = ndimage.gaussian_filter(rng.random((R, C)), 1.2)
    noise = (noise - noise.mean()) / (noise.std() + 1e-6)
    f = dist / np.percentile(dist[union], 99)
    return np.clip(f + 0.035 * noise, 0, 1.2)


# poucos pixels acesos antes da formação: coração, peito, ombro, pescoço, cauda e olho
SEEDS = [(35, 36), (33, 41), (30, 37), (27, 47), (38, 27), (12, 55)]   # (linha, coluna)


def build_frames():
    n = int(round(TOTAL * FPS))
    # silhueta máxima (todas as poses) para o campo de revelação
    union = np.zeros((R, C), bool)
    for k in range(0, int(FLAP * FPS)):
        union |= render(pose(k / FPS)) > 0.05
    for u in (0.0, 0.3, 0.6):
        union |= render(pose(0, u)) > 0.05
    union = ndimage.binary_closing(union, iterations=1)
    field = reveal_field(union, (33, 37))
    soft = 0.20

    frames = []
    for k in range(n):
        t = k / FPS
        blink = 0.0
        if T_FORM + 5.0 <= t <= T_FORM + 5.35:          # uma piscada no meio do idle
            blink = math.sin(math.pi * (t - T_FORM - 5.0) / 0.35)
        if t < T_FORM:
            tau = t / T_FORM
            unfold = ease_out((tau - 0.22) / 0.70)
            grow = 1 - (1 - min(1.0, tau / 0.92)) ** 2.2     # começa logo e desacelera, como a flor
            front = grow * (1 + 2 * soft) - soft
        elif t < T_FORM + T_IDLE:
            unfold, front = 1.0, 1 + soft
        else:
            q = (t - T_FORM - T_IDLE) / T_DISS
            unfold = 1 - ease_io((q - 0.05) / 0.80)
            front = (1 - ease_io(q / 0.9)) * (1 + 2 * soft) - soft
        val = render(pose(t, unfold), blink)
        x = front - field
        reveal = np.clip(x / soft, 0, 1)
        reveal = reveal * reveal * (3 - 2 * reveal)
        glow = np.exp(-((x - soft * 0.35) / (soft * 0.35)) ** 2) * (front < 1 + soft * 0.9)
        out = val * reveal + 0.22 * glow * (val > 0.05)
        # sementes: poucos pixels acesos no começo/fim do loop
        seed_amt = 0.0
        if t < T_FORM:
            seed_amt = 1 - ease_io(t / (T_FORM * 0.45))
        elif t >= T_FORM + T_IDLE:
            seed_amt = ease_io((t - T_FORM - T_IDLE) / T_DISS * 1.15)
        for (sy, sx) in SEEDS:
            out[sy, sx] = max(out[sy, sx], 0.55 * seed_amt + 0.0)
        frames.append(np.clip(out, 0, 1))
    return frames


def levels(cell: np.ndarray) -> np.ndarray:
    lv = np.zeros(cell.shape, np.uint8)
    for i, th in enumerate(THRESH):
        lv[cell >= th] = i + 1
    return lv


def png_levels(lv: np.ndarray) -> str:
    """Os 5 níveis empilhados na vertical numa só imagem 1-bit (C x 5R)."""
    stack = np.vstack([(lv == i + 1) for i in range(len(THRESH))]).astype(np.uint8) * 255
    img = Image.fromarray(stack, "L").convert("1")
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


# ---------------------------------------------------------------- prévia local
PALETTE = ["#16202c", "#1f5585", "#2a78b5", "#3aa8dc", "#86cdee", "#e0f4ff"]
SIZES = [1, 2, 3, 4, 5, 5]


def preview(lv: np.ndarray, cell=6) -> Image.Image:
    img = Image.new("RGB", (C * cell, R * cell), "#0d1117")
    d = ImageDraw.Draw(img)
    for y in range(R):
        for x in range(C):
            k = lv[y, x]
            s = SIZES[k]
            o = (cell - s) / 2
            d.rectangle((x * cell + o, y * cell + o, x * cell + o + s - 1, y * cell + o + s - 1), fill=PALETTE[k])
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", type=Path, help="salva PNGs de prévia nessa pasta")
    args = ap.parse_args()
    frames = build_frames()
    lvls = [levels(f) for f in frames]
    images, seq, seen = [], [], {}
    for lv in lvls:
        b64 = png_levels(lv)
        if b64 not in seen:                     # quadros repetidos (asas em loop) são reaproveitados
            seen[b64] = len(images)
            images.append(b64)
        seq.append(seen[b64])
    data = {
        "fonte": "dragão desenhado por código (scripts/dragon/make_dragon.py)",
        "colunas": C, "linhas": R, "fps": FPS, "niveis": len(THRESH),
        "fases_s": {"formacao": T_FORM, "idle": T_IDLE, "volta": T_DISS},
        "imagens": images,        # cada uma: níveis 1..5 empilhados (altura = 5 x linhas)
        "sequencia": seq,         # qual imagem mostrar em cada passo de 1/fps
    }
    OUT.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print(f"· {OUT.relative_to(ROOT)}: {len(seq)} passos, {len(images)} imagens únicas, "
          f"{OUT.stat().st_size // 1024} KB")
    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        for i, lv in enumerate(lvls):
            preview(lv).save(args.preview / f"f{i:03d}.png")


if __name__ == "__main__":
    main()
