#!/usr/bin/env python3
"""
Converte uma imagem em arte ASCII colorida para o card do terminal.

Gera dois arquivos com o mesmo formato (linha por linha, caractere por caractere):
  assets/ascii-art.txt     -> os caracteres
  assets/ascii-colors.txt  -> a cor de cada caractere
       a b c d e  = tons de verde-água (a = mais escuro, e = mais claro)
       r s t u    = tons de vermelho    (r = mais escuro, u = mais claro)

Rode no seu PC (precisa de Pillow e numpy:  pip install pillow numpy):
  python3 scripts/ascii_from_image.py minha-imagem.png --cols 68
  python3 scripts/ascii_from_image.py minha-imagem.png --crop 170 8 590 358 --cols 68
  python3 scripts/ascii_from_image.py dragao.png --invert --relevo --crop 235 670 915 1377 --cols 60
Depois faça commit dos dois .txt: o Action refaz o card.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASPECT = 1.9                 # altura / largura de cada caractere no card
RAMP = " .:+?%S#@"           # do mais vazio ao mais cheio


def relief(cells, rows: int, cols: int):
    """Para silhuetas chapadas: escolhe o caractere pela distância até a borda.
    Borda com caracteres leves, miolo com os mais cheios (dá volume ao desenho)."""
    import random
    rnd = random.Random(42)
    dens = np.zeros((rows, cols))
    for r, row in enumerate(cells):
        for c, cell in enumerate(row):
            dens[r, c] = cell[0] if cell else 0.0
    ref = np.percentile(dens[dens > 0], 90) if (dens > 0).any() else 1.0
    dens = np.clip(dens / ref, 0, 1)
    empty = np.argwhere(dens < 0.5)
    yy, xx = np.mgrid[0:rows, 0:cols]
    dist = np.full((rows, cols), 99.0)
    if len(empty):
        dy = (yy[..., None] - empty[:, 0]) * ASPECT
        dx = xx[..., None] - empty[:, 1]
        dist = np.sqrt(dx ** 2 + dy ** 2).min(axis=2)

    art, colors = [], []
    for r in range(rows):
        line, cline = "", ""
        for c in range(cols):
            d, k = dens[r, c], dist[r, c]
            if d < 0.16:
                ch, code = " ", " "
            elif d < 0.8:
                ch = ":+?%"[min(3, int((d - 0.16) / 0.64 * 4))]
                code = "b" if d < 0.5 else "c"
            elif k < 2.2:
                ch, code = rnd.choice("%%S"), "c"
            elif k < 3.8:
                ch, code = rnd.choice("S##"), "d"
            else:
                ch, code = rnd.choice("@#@"), "e"
            line += ch
            cline += code
        art.append(line)
        colors.append(cline)
    return art, colors


def convert(img_path: Path, cols: int, crop=None, invert=False, use_relief=False):
    im = Image.open(img_path).convert("RGB")
    if crop:
        im = im.crop(tuple(crop))
    rgb = np.asarray(im).astype(float)
    if invert:
        rgb = 255 - rgb
    lum = rgb.max(axis=2)
    h, w = lum.shape
    cw = w / cols
    ch = cw * ASPECT
    rows = int(h // ch)

    cells = []
    for r in range(rows):
        row = []
        for c in range(cols):
            y0, y1 = int(r * ch), int((r + 1) * ch)
            x0, x1 = int(c * cw), int((c + 1) * cw)
            block, colors = lum[y0:y1, x0:x1], rgb[y0:y1, x0:x1]
            bright = block > 45
            if bright.sum() == 0:
                row.append(None)
                continue
            density = block.mean() / 255
            peak = np.percentile(block[bright], 90) / 255
            mean_rgb = colors[bright].mean(axis=0)
            is_red = mean_rgb[0] > mean_rgb[1] + 28
            row.append((density, peak, is_red))
        cells.append(row)

    if use_relief:
        art, colors = relief(cells, rows, cols)
        first = 0
        while art and not art[0].strip():
            art.pop(0), colors.pop(0)
            first += 1
        while art and not art[-1].strip():
            art.pop(), colors.pop()
        convert.grid = (im, cw, ch, first, len(art), invert)
        return art, colors

    dens = [cell[0] for row in cells for cell in row if cell]
    ref = np.percentile(dens, 97) if dens else 1.0

    art, colors = [], []
    for row in cells:
        line, cline = "", ""
        for cell in row:
            if not cell:
                line += " "
                cline += " "
                continue
            density, peak, is_red = cell
            d = min(1.0, density / ref)
            if d < 0.06:          # ignora sujeirinhas quase invisíveis
                line += " "
                cline += " "
                continue
            idx = 1 + int(d * (len(RAMP) - 2) + 0.5)
            line += RAMP[min(idx, len(RAMP) - 1)]
            light = 0.55 * d + 0.45 * peak   # miolo mais claro, bordas mais escuras
            if is_red:
                cline += "rstu"[min(3, int(light * 4.4))]
            else:
                cline += "abcde"[min(4, int(light * 5.4))]
        art.append(line.rstrip())
        colors.append(cline[:len(line.rstrip())])
    # remove linhas vazias no começo e no fim
    while art and not art[0].strip():
        art.pop(0), colors.pop(0)
    while art and not art[-1].strip():
        art.pop(), colors.pop()
    return art, colors


def write_mask(path: Path, cols: int, scale_px: float = 10.0):
    """Silhueta (branco = desenho) recortada na mesma grade da arte.
    O card usa como máscara: o contorno fica igual ao da imagem original."""
    from PIL import ImageFilter, ImageOps
    im, cw, ch, first, nrows, invert = convert.grid
    g = im.convert("L")
    if invert:
        g = ImageOps.invert(g)
    g = g.crop((0, int(first * ch), int(cols * cw), int((first + nrows) * ch)))
    w = int(cols * scale_px)
    h = int(nrows * scale_px * ASPECT)
    g = g.resize((w, h), Image.LANCZOS)
    g = g.point(lambda v: 0 if v < 70 else (255 if v > 150 else int((v - 70) * 255 / 80)))
    g = g.filter(ImageFilter.MaxFilter(3))   # engorda 1px para não cortar letras da borda
    g.save(path, optimize=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("imagem", type=Path)
    ap.add_argument("--cols", type=int, default=68, help="largura em caracteres (padrão 68)")
    ap.add_argument("--crop", type=int, nargs=4, metavar=("X0", "Y0", "X1", "Y1"),
                    help="recorte da imagem em pixels")
    ap.add_argument("--invert", action="store_true", help="use para imagens com fundo claro")
    ap.add_argument("--relevo", action="store_true",
                    help="para silhuetas chapadas: textura pela distância até a borda")
    args = ap.parse_args()

    art, colors = convert(args.imagem, args.cols, args.crop, args.invert, args.relevo)
    (ROOT / "assets" / "ascii-art.txt").write_text("\n".join(art) + "\n", encoding="utf-8")
    (ROOT / "assets" / "ascii-colors.txt").write_text("\n".join(colors) + "\n", encoding="utf-8")
    mask_path = ROOT / "assets" / "ascii-mask.png"
    if args.relevo:
        write_mask(mask_path, args.cols)
        print("· máscara da silhueta: assets/ascii-mask.png")
    elif mask_path.exists():
        mask_path.unlink()
    print(f"· arte gerada: {args.cols} colunas x {len(art)} linhas")


if __name__ == "__main__":
    main()
