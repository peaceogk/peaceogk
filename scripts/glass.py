"""
Peças de "vidro / liquid metal" compartilhadas pelos SVGs do perfil:
um brilho que percorre a borda de um retângulo arredondado, com franjas
coloridas (efeito iridescente) e um leve "bloom" em volta.
"""
from __future__ import annotations

import math

# franjas do brilho: (cor, atraso em fração da volta, espessura do traço)
SILVER = [("#c77dff", 0.045, 2.0), ("#ff9a5c", 0.025, 2.2), ("#5ad1ff", -0.025, 2.2), ("#ffffff", 0.0, 1.8)]
IRIDESCENT = ["#ff8a8a", "#ffd27a", "#9dffb0", "#7ad7ff", "#b69bff", "#ff8a8a"]
# vidro neutro (branco e prata), sem franjas coloridas
GLASS_SPOTS = [("#7d8086", 0.045, 2.0), ("#b9bcc1", 0.025, 2.2), ("#dfe1e4", -0.025, 2.2), ("#ffffff", 0.0, 1.8)]
GLASS_RING = ["#5c5f64", "#e9eaec", "#7a7d82", "#c4c6ca", "#5c5f64", "#5c5f64"]

BLOOM_FILTER = ('<filter id="bloom" x="-30%" y="-60%" width="160%" height="220%">'
                '<feGaussianBlur stdDeviation="3"/></filter>')


def rim_points(x, y, w, h, r, n=56):
    """Pontos igualmente espaçados no contorno de um retângulo arredondado (sentido horário)."""
    r = min(r, w / 2, h / 2)
    sw, sh, arc = w - 2 * r, h - 2 * r, math.pi * r / 2
    segs = [("line", (x + r, y), (sw, 0)), ("arc", (x + w - r, y + r), -math.pi / 2),
            ("line", (x + w, y + r), (0, sh)), ("arc", (x + w - r, y + h - r), 0.0),
            ("line", (x + w - r, y + h), (-sw, 0)), ("arc", (x + r, y + h - r), math.pi / 2),
            ("line", (x, y + h - r), (0, -sh)), ("arc", (x + r, y + r), math.pi)]
    lengths = [sw, arc, sh, arc, sw, arc, sh, arc]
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


def liquid_rim(pid: str, x, y, w, h, r, lap: float = 9.0, phase: float = 0.0,
               spots=None, spot_r: float = 40, iridescent: float = 0.32, ring=None,
               base: str = "#ffffff", base_opacity: float = 0.14) -> tuple[str, str]:
    """Devolve (defs, desenho) do brilho na borda.
    lap   = segundos por volta (maior = mais lento)
    phase = fração da volta em que começa (para vários itens não andarem juntos)."""
    spots = spots or SILVER
    pts = rim_points(x, y, w, h, r)
    xs = ";".join(f"{a:.1f}" for a, _ in pts)
    ys = ";".join(f"{b:.1f}" for _, b in pts)
    cx, cy = x + w / 2, y + h / 2
    defs, strokes = [], []
    rim = f'x="{x + 0.75:.1f}" y="{y + 0.75:.1f}" width="{w - 1.5:.1f}" height="{h - 1.5:.1f}" rx="{max(r - 0.75, 0):.1f}"'

    # anel iridescente bem suave girando devagar (o "metal líquido" de fundo)
    if iridescent:
        ring = ring or IRIDESCENT
        stops = "".join(f'<stop offset="{i / (len(ring) - 1):.2f}" stop-color="{c}"/>'
                        for i, c in enumerate(ring))
        defs.append(f'<linearGradient id="{pid}ir" gradientUnits="userSpaceOnUse" x1="{x:.1f}" y1="{cy:.1f}" '
                    f'x2="{x + w:.1f}" y2="{cy:.1f}">{stops}<animateTransform attributeName="gradientTransform" '
                    f'type="rotate" from="0 {cx:.1f} {cy:.1f}" to="360 {cx:.1f} {cy:.1f}" dur="{lap * 1.7:.1f}s" '
                    f'begin="{-phase * lap * 1.7:.2f}s" repeatCount="indefinite"/></linearGradient>')
        strokes.append(f'<rect {rim} fill="none" stroke="url(#{pid}ir)" stroke-opacity="{iridescent}" stroke-width="1.4"/>')
    strokes.insert(0, f'<rect {rim} fill="none" stroke="{base}" stroke-opacity="{base_opacity}" stroke-width="1"/>')

    moving = []
    for k, (color, lag, width) in enumerate(spots):
        gid = f"{pid}s{k}"
        begin = -(phase + lag) * lap
        defs.append(f'<radialGradient id="{gid}" gradientUnits="userSpaceOnUse" cx="{pts[0][0]:.1f}" '
                    f'cy="{pts[0][1]:.1f}" r="{spot_r}"><stop offset="0" stop-color="{color}"/>'
                    f'<stop offset="1" stop-color="{color}" stop-opacity="0"/>'
                    f'<animate attributeName="cx" values="{xs}" dur="{lap}s" begin="{begin:.2f}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="cy" values="{ys}" dur="{lap}s" begin="{begin:.2f}s" repeatCount="indefinite"/>'
                    f'</radialGradient>')
        moving.append(f'<rect {rim} fill="none" stroke="url(#{gid})" stroke-width="{width}"/>')
    body = (f'{"".join(strokes)}<g filter="url(#bloom)" opacity="0.85">{"".join(moving)}</g>'
            f'{"".join(moving)}')
    return "".join(defs), body
