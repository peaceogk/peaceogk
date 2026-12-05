#!/usr/bin/env python3
"""
Converte o GIF ORIGINAL do dragão (ASCII verde com fundo de 'M') na matriz de
pixels azul do card do terminal. Nada é redesenhado: silhueta, poses, ordem e
tempo dos 81 quadros vêm do GIF.

Como funciona:
  1. Cada quadro do GIF é uma grade de caracteres 8x16 px (80 colunas x 31 linhas).
  2. A célula igual ao desenho exato da letra 'M' é fundo -> some (fundo escuro).
     Buracos fechados dentro do dragão continuam sendo dragão.
  3. Nas demais células, a "tinta" do caractere = luz original daquele ponto.
  4. Cada caractere (1:2) vira 2 pixels quadrados empilhados; a linha do meio é
     interpolada entre as linhas vizinhas (contorno mais liso, sem inventar detalhe).
  5. A luz vira 5 níveis: cada nível = um tamanho e um tom de azul no card.
  6. Uma 6ª faixa guarda a silhueta inteira: no card ela esconde o fundo animado
     atrás do dragão, para ele ficar na frente.

Saída: assets/dragon-anim.json (mesmo formato que o gen_card.py lê).
Roda no seu PC:  pip install numpy scipy pillow
                 python3 scripts/dragon/from_gif.py caminho/do/dragao.gif [--preview pasta]
"""
from __future__ import annotations

import argparse
import base64
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageSequence
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "dragon-anim.json"

GW, GH = 8, 16            # tamanho de cada caractere no GIF (px)
MARGIN = 1                # células de folga em volta do dragão
# limiar mínimo de cada nível de luz (1..5), sobre a luz 0..1 da célula
THRESH = [0.06, 0.30, 0.48, 0.66, 0.84]
SMOOTH = 0.6              # suavização da luz (em células)
EDGE = 0.68               # luz mínima do contorno (nível 4)


def read_gif(path: Path):
    im = Image.open(path)
    frames, durs = [], []
    for fr in ImageSequence.Iterator(im):
        frames.append(np.asarray(fr.convert("RGB"))[:, :, 1] > 100)   # tinta verde
        durs.append(fr.info.get("duration", 40) or 40)
    return frames, durs


def char_grid(ink: np.ndarray, m_pat: np.ndarray):
    """Por célula: é fundo ('M' exato)? e quanta tinta tem."""
    rows, cols = ink.shape[0] // GH, ink.shape[1] // GW
    cells = ink[:rows * GH, :cols * GW].reshape(rows, GH, cols, GW).transpose(0, 2, 1, 3)
    is_m = (cells == m_pat).all(axis=(2, 3))
    density = cells.mean(axis=(2, 3))
    return is_m, density


def to_square(values: np.ndarray) -> np.ndarray:
    """Linha de caractere (1:2) -> 2 linhas quadradas; interpola entre os centros."""
    rows = values.shape[0]
    y = (np.arange(rows * 2) + 0.5) / 2 - 0.5        # posição em "linhas de caractere"
    y0 = np.clip(np.floor(y).astype(int), 0, rows - 1)
    y1 = np.clip(y0 + 1, 0, rows - 1)
    t = (y - np.floor(y))[:, None]
    return values[y0] * (1 - t) + values[y1] * t


def convert(gif: Path):
    frames, durs = read_gif(gif)
    # padrão exato da letra M = o desenho de célula mais comum no GIF
    rows, cols = frames[0].shape[0] // GH, frames[0].shape[1] // GW
    sample = frames[0][:rows * GH, :cols * GW].reshape(rows, GH, cols, GW).transpose(0, 2, 1, 3).reshape(-1, GH, GW)
    uniq, counts = np.unique(sample.reshape(len(sample), -1), axis=0, return_counts=True)
    m_pat = uniq[np.argmax(counts)].reshape(GH, GW)
    m_ink = m_pat.mean()

    grids = []
    for ink in frames:
        is_m, dens = char_grid(ink, m_pat)
        body = ndimage.binary_fill_holes(~is_m)           # buraco fechado = ainda é dragão
        light = np.where(body, np.clip(dens / m_ink, 0, 1), 0.0)
        grids.append((body.astype(float), light))

    # recorte: caixa que contém o dragão em todos os quadros
    union = np.any([b > 0 for b, _ in grids], axis=0)
    ys, xs = np.where(union)
    r0, r1 = max(ys.min() - MARGIN, 0), min(ys.max() + MARGIN + 1, rows)
    c0, c1 = max(xs.min() - MARGIN, 0), min(xs.max() + MARGIN + 1, cols)

    # 1ª passada: luz original (suavizada) de cada quadro, no grid quadrado
    lights, masks = [], []
    for body, light in grids:
        b = to_square(body[r0:r1, c0:c1])
        l = to_square(light[r0:r1, c0:c1])
        inside = b >= 0.5
        # tira o "chiado" das letras sem apagar as regiões claras e escuras do desenho
        l = np.clip(l / np.maximum(b, 1e-6), 0, 1) * inside
        w = ndimage.gaussian_filter(inside.astype(float), SMOOTH)
        l = ndimage.gaussian_filter(l, SMOOTH) / np.maximum(w, 1e-6)
        lights.append(l)
        masks.append(inside)

    # 2ª passada: a mesma escala de luz para TODOS os quadros (sem piscar entre eles).
    # Ordem preservada: o que era mais claro no GIF continua mais claro aqui.
    interior = np.concatenate([l[m & ndimage.binary_erosion(m)] for l, m in zip(lights, masks)])
    src = np.percentile(interior, [2, 20, 50, 80, 98])
    dst = [0.32, 0.44, 0.58, 0.74, 0.92]

    out = []
    for l, inside in zip(lights, masks):
        val = np.where(inside, np.interp(l, src, dst), 0.0)
        # contorno: no GIF a borda tinha letras densas soltas (pontos brancos aleatórios);
        # aqui vira um traço contínuo e uniforme
        edge = inside & ~ndimage.binary_erosion(inside)
        val = np.where(edge, np.clip(val, EDGE, EDGE + 0.1), val)
        out.append(val)
    return out, durs, (r0, r1, c0, c1)


def levels(cell: np.ndarray) -> np.ndarray:
    lv = np.zeros(cell.shape, np.uint8)
    for i, th in enumerate(THRESH):
        lv[cell >= th] = i + 1
    return lv


def png_levels(lv: np.ndarray, n: int) -> str:
    """Níveis 1..n empilhados na vertical + no fim a silhueta inteira (para o dragão
    ficar na frente do fundo animado)."""
    stack = np.vstack([(lv == i + 1) for i in range(n)] + [lv > 0]).astype(np.uint8) * 255
    img = Image.fromarray(stack, "L").convert("1")
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


PALETTE = ["#0d1117", "#1f5585", "#2a78b5", "#3aa8dc", "#86cdee", "#e2f5ff"]
SIZES = [0, 2, 3, 4, 5, 5]


def preview(lv: np.ndarray, cell=6) -> Image.Image:
    R, C = lv.shape
    img = Image.new("RGB", (C * cell, R * cell), "#0d1117")
    d = ImageDraw.Draw(img)
    for y in range(R):
        for x in range(C):
            k = lv[y, x]
            if k:
                s = SIZES[k]
                o = (cell - s) / 2
                d.rectangle((x * cell + o, y * cell + o, x * cell + o + s - 1, y * cell + o + s - 1), fill=PALETTE[k])
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gif", type=Path)
    ap.add_argument("--preview", type=Path)
    args = ap.parse_args()

    vals, durs, crop = convert(args.gif)
    lvls = [levels(v) for v in vals]
    base = min(durs)
    images, seq, seen = [], [], {}
    for lv, d in zip(lvls, durs):
        b64 = png_levels(lv, len(THRESH))
        if b64 not in seen:
            seen[b64] = len(images)
            images.append(b64)
        seq += [seen[b64]] * max(1, round(d / base))     # quadro de 80 ms = 2 passos
    R, C = lvls[0].shape
    data = {
        "fonte": f"GIF original do dragão ({len(vals)} quadros), convertido por scripts/dragon/from_gif.py",
        "recorte_caracteres": {"linhas": [int(crop[0]), int(crop[1])], "colunas": [int(crop[2]), int(crop[3])]},
        "colunas": C, "linhas": R, "fps": round(1000 / base), "niveis": len(THRESH),
        "camada_silhueta": True,   # última faixa de cada imagem = silhueta (fundo atrás do dragão)
        "quadro_parado": 0,
        "imagens": images,
        "sequencia": seq,
    }
    OUT.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print(f"· {OUT.relative_to(ROOT)}: {C}x{R} células, {len(seq)} passos a {data['fps']} fps, "
          f"{len(images)} imagens, {OUT.stat().st_size // 1024} KB")
    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        for i, lv in enumerate(lvls):
            preview(lv).save(args.preview / f"f{i:03d}.png")


if __name__ == "__main__":
    main()
