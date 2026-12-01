"""Linha de código que digita sozinha, abaixo do "Hi" (assets/typing.svg)."""
from __future__ import annotations

import re

import svgkit as K
from svgkit import PANEL, BORDER, TEXT, MUTED, esc

FS = 19
KEYWORDS = {"while", "for", "if", "else", "return", "int", "auto", "void", "const",
            "std", "git", "commit", "include", "true", "false"}
TOKEN = re.compile(r'"[^"]*"|-{1,2}\w+|[A-Za-z_]\w*|::|<<|>>|\s+|.')


def highlight(code: str, accent: str, string_col: str) -> str:
    out = []
    tokens = TOKEN.findall(code)
    for i, tok in enumerate(tokens):
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if tok.startswith('"'):
            col = string_col
        elif tok in KEYWORDS:
            col = accent
        elif re.match(r"[A-Za-z_]\w*$", tok) and nxt == "(":
            col = "#d2a8ff"
        elif re.match(r"[A-Za-z_]\w*$", tok):
            col = TEXT
        elif tok.strip() == "":
            out.append(esc(tok))
            continue
        else:
            col = MUTED
        out.append(f'<tspan fill="{col}">{esc(tok)}</tspan>')
    return "".join(out)


def rim_points(x, y, w, h, r, n=48):
    """Pontos igualmente espaçados no contorno de um retângulo arredondado (sentido horário)."""
    import math
    straight_w, straight_h = w - 2 * r, h - 2 * r
    arc = math.pi * r / 2
    segs = [("line", (x + r, y), (straight_w, 0)), ("arc", (x + w - r, y + r), -math.pi / 2),
            ("line", (x + w, y + r), (0, straight_h)), ("arc", (x + w - r, y + h - r), 0.0),
            ("line", (x + w - r, y + h), (-straight_w, 0)), ("arc", (x + r, y + h - r), math.pi / 2),
            ("line", (x, y + h - r), (0, -straight_h)), ("arc", (x + r, y + r), math.pi)]
    lengths = [straight_w, arc, straight_h, arc, straight_w, arc, straight_h, arc]
    total = sum(lengths)
    pts = []
    for k in range(n):
        d = total * k / n
        for (kind, p0, extra), ln in zip(segs, lengths):
            if d <= ln:
                t = d / ln if ln else 0
                if kind == "line":
                    pts.append((p0[0] + extra[0] * t, p0[1] + extra[1] * t))
                else:
                    a = extra + t * math.pi / 2
                    pts.append((p0[0] + r * math.cos(a), p0[1] + r * math.sin(a)))
                break
            d -= ln
    pts.append(pts[0])
    return pts


def build(cfg: dict) -> str:
    accent = cfg.get("cor_destaque", "#7fd1c7")
    string_col = cfg.get("cor_segunda", "#f47174")
    lines = cfg.get("cabecalho", {}).get("codigo") or ['std::cout << "Hello, World!";']
    cw = FS * K.CHAR

    # caixa justa: do tamanho da frase mais longa
    M = 16                      # margem para o brilho do vidro não ser cortado
    PADX, INSET = 22, 9
    text_w = max(len(s) for s in lines) * cw
    IW, IH = text_w + 2 * PADX + cw, 50
    OW, OH = IW + 2 * INSET, IH + 2 * INSET
    W, H = int(OW + 2 * M), int(OH + 2 * M)
    ox, oy, ix, iy = M, M, M + INSET, M + INSET
    R_OUT, R_IN = 21, 13
    start = ix + PADX
    base_y = iy + IH / 2 + FS * 0.36

    per_phrase, _, total = K.typing_timeline([len(s) for s in lines], cw, type_ms=75, hold_ms=2200)
    cursor = [(0, start)]
    for frames in per_phrase:
        cursor += [(t, start + w) for t, w in frames[1:]]

    clips, texts = [], []
    for i, (code, frames) in enumerate(zip(lines, per_phrase)):
        clips.append(f'<clipPath id="k{i}"><rect x="{start:.1f}" y="{iy}" width="0" height="{IH}">'
                     f'{K.animate("width", frames, total)}</rect></clipPath>')
        texts.append(f'<text x="{start:.1f}" y="{base_y:.1f}" clip-path="url(#k{i})" xml:space="preserve">'
                     f'{highlight(code, accent, string_col)}</text>')

    # brilho de vidro que percorre a borda (branco com franjas coloridas)
    pts = rim_points(ox, oy, OW, OH, R_OUT)
    xs = ";".join(f"{x:.1f}" for x, _ in pts)
    ys = ";".join(f"{y:.1f}" for _, y in pts)
    lap = 5.5
    spots = []
    for gid, color, lag in (("gO", "#ff8a4c", 0.16), ("gB", "#5ad1ff", -0.16), ("gM", "#c77dff", 0.32), ("gW", "#ffffff", 0.0)):
        spots.append(
            f'<radialGradient id="{gid}" gradientUnits="userSpaceOnUse" cx="{pts[0][0]:.1f}" cy="{pts[0][1]:.1f}" r="46">'
            f'<stop offset="0" stop-color="{color}"/><stop offset="1" stop-color="{color}" stop-opacity="0"/>'
            f'<animate attributeName="cx" values="{xs}" dur="{lap}s" begin="{-lag:.2f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="cy" values="{ys}" dur="{lap}s" begin="{-lag:.2f}s" repeatCount="indefinite"/>'
            f'</radialGradient>')
    rim = f'x="{ox + 0.75}" y="{oy + 0.75}" width="{OW - 1.5:.1f}" height="{OH - 1.5}" rx="{R_OUT - 0.75}"'
    rim_strokes = "".join(f'<rect {rim} fill="none" stroke="url(#{g})" stroke-width="{sw}"/>'
                          for g, sw in (("gM", 2.2), ("gO", 2.4), ("gB", 2.4), ("gW", 1.9)))

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="tt">
<title id="tt">{esc(lines[0])}</title>
<defs><style>{K.font_faces((400,))}
text{{font-family:{K.FONT_STACK};font-size:{FS}px;white-space:pre;}}</style>
<linearGradient id="body" x1="0" y1="0" x2="0.35" y2="1"><stop offset="0" stop-color="#3a3b40"/><stop offset="1" stop-color="#1c1d21"/></linearGradient>
<linearGradient id="lip" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.22"/><stop offset="0.5" stop-color="#fff" stop-opacity="0.04"/><stop offset="1" stop-color="#fff" stop-opacity="0.10"/></linearGradient>
<linearGradient id="well" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0f1013"/><stop offset="1" stop-color="#17181c"/></linearGradient>
<linearGradient id="wellEdge" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#000" stop-opacity="0.75"/><stop offset="1" stop-color="#fff" stop-opacity="0.09"/></linearGradient>
<filter id="shadow" x="-20%" y="-40%" width="140%" height="190%"><feDropShadow dx="0" dy="5" stdDeviation="6" flood-color="#000" flood-opacity="0.55"/></filter>
<filter id="bloom" x="-20%" y="-60%" width="140%" height="220%"><feGaussianBlur stdDeviation="3.2"/></filter>
{"".join(spots)}
{"".join(clips)}</defs>
<rect x="{ox}" y="{oy}" width="{OW:.1f}" height="{OH}" rx="{R_OUT}" fill="url(#body)" filter="url(#shadow)"/>
<rect x="{ox + 0.75}" y="{oy + 0.75}" width="{OW - 1.5:.1f}" height="{OH - 1.5}" rx="{R_OUT - 0.75}" fill="none" stroke="url(#lip)" stroke-width="1.5"/>
<rect x="{ix}" y="{iy}" width="{IW:.1f}" height="{IH}" rx="{R_IN}" fill="url(#well)"/>
<rect x="{ix + 0.6}" y="{iy + 0.6}" width="{IW - 1.2:.1f}" height="{IH - 1.2}" rx="{R_IN - 0.6}" fill="none" stroke="url(#wellEdge)" stroke-width="1.2"/>
<g filter="url(#bloom)" opacity="0.9">{rim_strokes}</g>
<g>{rim_strokes}</g>
{"".join(texts)}
<rect x="{start:.1f}" y="{base_y + 3:.1f}" width="{cw:.1f}" height="2.6" rx="1" fill="#c9cbd1">
{K.animate_track("x", cursor, total)}
<animate attributeName="opacity" values="1;0" dur="1s" calcMode="discrete" repeatCount="indefinite"/></rect>
</svg>
"""


def generate(cfg: dict) -> None:
    K.write("typing.svg", build(cfg))
