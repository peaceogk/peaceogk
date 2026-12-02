"""
Cards de "vidro fumê" com bordas de chrome líquido, e o fundo da seção GitHub Stats.

Entrada de cada card (como no vídeo de referência), tudo em SMIL num relógio só:
  ponto -> linha vertical -> expansão horizontal -> vidro desfoca e ganha reflexos -> conteúdo
Os atributos guardam o estado FINAL; as animações partem do estado inicial. Assim, a versão
sem animação (reduzir movimento) já mostra o card pronto.
"""
from __future__ import annotations

import random

from glass import liquid_rim

SPLINE = ".45 0 .25 1"          # ease-in-out suave


def appear(start: float, dur: float = 0.55, rise: float = 10) -> tuple[str, str]:
    """Abre e fecha um <g> que entra com opacidade e um leve deslocamento para cima."""
    total = start + dur
    a = start / total if total else 0
    return (f'<g><animate attributeName="opacity" values="0;0;1" keyTimes="0;{a:.4f};1" dur="{total:.2f}s" fill="freeze"/>'
            f'<animateTransform attributeName="transform" type="translate" values="0 {rise};0 {rise};0 0" '
            f'keyTimes="0;{a:.4f};1" calcMode="spline" keySplines="0 0 1 1;.2 .7 .2 1" dur="{total:.2f}s" fill="freeze"/>',
            "</g>")


def fade_in(start: float, dur: float = 0.6) -> str:
    total = start + dur
    return (f'<animate attributeName="opacity" values="0;0;1" keyTimes="0;{start / total:.4f};1" '
            f'dur="{total:.2f}s" fill="freeze"/>')


# ---------------------------------------------------------------------------
#  Fundo da seção: vidro fumê escuro, luz ambiente difusa
# ---------------------------------------------------------------------------
def background_defs(W: float, H: float) -> str:
    return f"""<linearGradient id="bgfill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#111111"/><stop offset="0.5" stop-color="#0b0b0b"/><stop offset="1" stop-color="#0e0e0e"/></linearGradient>
<radialGradient id="amb"><stop offset="0" stop-color="#fff" stop-opacity="0.075"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<linearGradient id="bgedge" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.10"/><stop offset="0.5" stop-color="#fff" stop-opacity="0.03"/><stop offset="1" stop-color="#fff" stop-opacity="0.06"/></linearGradient>
<g id="ambient">
<ellipse cx="{W * 0.16:.0f}" cy="{H * 0.08:.0f}" rx="{W * 0.32:.0f}" ry="{H * 0.36:.0f}" fill="url(#amb)"/>
<ellipse cx="{W * 0.86:.0f}" cy="{H * 0.55:.0f}" rx="{W * 0.28:.0f}" ry="{H * 0.42:.0f}" fill="url(#amb)" opacity="0.8"/>
<ellipse cx="{W * 0.42:.0f}" cy="{H * 1.02:.0f}" rx="{W * 0.36:.0f}" ry="{H * 0.3:.0f}" fill="url(#amb)" opacity="0.6"/>
</g>"""


def background(W: float, H: float, r: float = 34) -> str:
    box = f'x="1" y="1" width="{W - 2}" height="{H - 2}" rx="{r}"'
    return (f'<g>{fade_in(0.0, 0.5)}'
            f'<rect {box} fill="url(#bgfill)"/>'
            f'<clipPath id="bgclip"><rect {box}/></clipPath>'
            f'<g clip-path="url(#bgclip)"><use href="#ambient"/></g>'
            f'<rect {box} fill="none" stroke="url(#bgedge)"/></g>')


# ---------------------------------------------------------------------------
#  Card
# ---------------------------------------------------------------------------
COMMON_DEFS = """<linearGradient id="lgfill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1b1b1b" stop-opacity="0.93"/><stop offset="0.14" stop-color="#0e0e0e" stop-opacity="0.95"/><stop offset="0.5" stop-color="#070707" stop-opacity="0.96"/><stop offset="0.86" stop-color="#0e0e0e" stop-opacity="0.95"/><stop offset="1" stop-color="#181818" stop-opacity="0.93"/></linearGradient>
<radialGradient id="lgglow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#fff" stop-opacity="0.05"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<linearGradient id="lgchrome" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="0.16" stop-color="#E3E3E3"/><stop offset="0.5" stop-color="#8B8B8B"/><stop offset="0.84" stop-color="#E3E3E3"/><stop offset="1" stop-color="#ffffff"/></linearGradient>
<radialGradient id="lgblob"><stop offset="0" stop-color="#fff"/><stop offset="0.55" stop-color="#fff" stop-opacity="0.55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<filter id="lgsoft" x="-10%" y="-10%" width="120%" height="120%"><feGaussianBlur stdDeviation="0.6"/></filter>
<filter id="lgbloom" x="-10%" y="-30%" width="120%" height="160%"><feGaussianBlur stdDeviation="3.5"/></filter>
<filter id="lgshadow" x="-10%" y="-20%" width="120%" height="160%"><feDropShadow dx="0" dy="12" stdDeviation="14" flood-color="#000" flood-opacity="0.6"/></filter>"""


def card(pid: str, x: float, y: float, w: float, h: float, r: float, start: float, seed: int = 1):
    """Devolve (defs, fundo_do_card, bordas). O conteúdo vai entre os dois."""
    rnd = random.Random(seed)
    cx, cy = x + w / 2, y + h / 2
    d0 = 8                                            # ponto inicial
    t_dot, t_line, t_wide = 0.28, 0.62, 1.42          # fim de cada etapa (relativo ao start)
    total = start + t_wide
    kt = f"0;{start / total:.4f};{(start + t_dot) / total:.4f};{(start + t_line) / total:.4f};1"
    spl = f"0 0 1 1;0 0 1 1;{SPLINE};{SPLINE}"

    def anim(attr, a, b, c, d):
        return (f'<animate attributeName="{attr}" values="{a};{a};{b};{c};{d}" keyTimes="{kt}" calcMode="spline" '
                f'keySplines="{spl}" dur="{total:.2f}s" fill="freeze"/>')

    shape = (f'<rect x="{x}" y="{y}" width="{w:.1f}" height="{h}" rx="{r}" fill="url(#lgfill)" '
             f'stroke="#E3E3E3" stroke-opacity="0.3" stroke-width="1.2" filter="url(#lgshadow)">'
             + f'<animate attributeName="stroke-opacity" values="0.8;0.8;0.3" keyTimes="0;{(start + t_wide - 0.2) / (start + t_wide + 0.7):.4f};1" '
               f'calcMode="spline" keySplines="0 0 1 1;{SPLINE}" dur="{start + t_wide + 0.7:.2f}s" fill="freeze"/>'
             + anim("x", f"{cx - d0 / 2:.1f}", f"{cx - d0 / 2:.1f}", f"{cx - d0 / 2:.1f}", f"{x}")
             + anim("y", f"{cy - d0 / 2:.1f}", f"{cy - d0 / 2:.1f}", f"{y}", f"{y}")
             + anim("width", d0, d0, d0, f"{w:.1f}")
             + anim("height", d0, d0, h, h)
             + f'<animate attributeName="opacity" values="0;0;1" keyTimes="0;{start / (start + t_dot):.4f};1" '
             f'dur="{start + t_dot:.2f}s" fill="freeze"/></rect>')

    clip = f"{pid}c"
    box = f'x="{x}" y="{y}" width="{w:.1f}" height="{h}" rx="{r}"'
    glass_at = start + t_wide - 0.35
    # vidro: o fundo da seção visto através do card, desfocando aos poucos
    frost = (f'<filter id="{pid}f" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="16">'
             f'<animate attributeName="stdDeviation" values="0;0;16" keyTimes="0;{glass_at / (glass_at + 0.7):.4f};1" '
             f'dur="{glass_at + 0.7:.2f}s" fill="freeze"/></feGaussianBlur></filter>')
    back = (shape
            + f'<g clip-path="url(#{clip})">'
            + f'<g>{fade_in(glass_at, 0.7)}<use href="#ambient" filter="url(#{pid}f)" opacity="0.9"/></g>'
            + f'<g>{fade_in(glass_at + 0.15, 0.8)}'
            + f'<ellipse cx="{cx:.0f}" cy="{y + h * 0.1:.0f}" rx="{w * 0.42:.0f}" ry="{h * 0.16:.0f}" fill="url(#lgglow)"/>'
            + f'<ellipse cx="{cx:.0f}" cy="{y + h * 0.9:.0f}" rx="{w * 0.38:.0f}" ry="{h * 0.14:.0f}" fill="url(#lgglow)"/>'
            + f'<rect x="{x + 5}" y="{y + 5}" width="{w - 10:.1f}" height="{h - 10}" rx="{r - 4}" fill="none" '
              f'stroke="#fff" stroke-opacity="0.05" stroke-width="7" filter="url(#lgbloom)"/></g></g>')

    # bordas de chrome líquido: brilho concentrado em pontos (assimétrico) e espessura variável
    blobs = []
    spots = [("top", rnd.uniform(0.08, 0.3), 1.0), ("top", rnd.uniform(0.62, 0.9), 0.75),
             ("bottom", rnd.uniform(0.45, 0.8), 1.0), ("bottom", rnd.uniform(0.05, 0.2), 0.6),
             ("left", rnd.uniform(0.3, 0.6), 0.45), ("right", rnd.uniform(0.25, 0.55), 0.4)]
    corners = [(x + r * 0.3, y + r * 0.3), (x + w - r * 0.3, y + h - r * 0.3)] if rnd.random() < 0.5 else \
              [(x + w - r * 0.3, y + r * 0.3), (x + r * 0.3, y + h - r * 0.3)]
    for side, f, k in spots:
        if side in ("top", "bottom"):
            ex, ey = x + w * f, y if side == "top" else y + h
            rx, ry = w * 0.2 * k + 30, 26
        else:
            ex, ey = x if side == "left" else x + w, y + h * f
            rx, ry = 22, h * 0.24 * k + 18
        blobs.append((ex, ey, rx, ry, k))
    for (ex, ey), k in zip(corners, (0.9, 0.7)):
        blobs.append((ex, ey, r * 1.3, r * 1.3, k))
    pad = 12
    mbox = f'x="{x - pad}" y="{y - pad}" width="{w + 2 * pad:.1f}" height="{h + 2 * pad}"'
    m1 = "".join(f'<ellipse cx="{ex:.1f}" cy="{ey:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="url(#lgblob)" opacity="{k:.2f}"/>'
                 for ex, ey, rx, ry, k in blobs)
    m2 = "".join(f'<ellipse cx="{ex:.1f}" cy="{ey:.1f}" rx="{rx * 0.55:.1f}" ry="{ry * 0.6:.1f}" fill="url(#lgblob)"/>'
                 for ex, ey, rx, ry, k in blobs if k >= 0.75)
    rim = f'x="{x + 0.8}" y="{y + 0.8}" width="{w - 1.6:.1f}" height="{h - 1.6}" rx="{r - 0.8}"'
    defs = (f'<clipPath id="{clip}"><rect {box}/></clipPath>{frost}'
            f'<mask id="{pid}m1" maskUnits="userSpaceOnUse" {mbox}><rect {mbox} fill="#000"/>{m1}</mask>'
            f'<mask id="{pid}m2" maskUnits="userSpaceOnUse" {mbox}><rect {mbox} fill="#000"/>{m2}</mask>')
    chrome_at = start + t_wide - 0.45
    light_defs, light = liquid_rim(f"{pid}L", x, y, w, h, r, lap=15, phase=rnd.random(),
                                   spots=[("#ffffff", 0.0, 1.3)], spot_r=64, iridescent=0, base_opacity=0)
    defs += light_defs
    front = (f'<g>{fade_in(chrome_at, 0.9)}'
             f'<rect {rim} fill="none" stroke="#BDBDBD" stroke-opacity="0.16"/>'
             f'<rect x="{x + 2.6}" y="{y + 2.6}" width="{w - 5.2:.1f}" height="{h - 5.2}" rx="{r - 2.4}" fill="none" '
             f'stroke="#000" stroke-opacity="0.75" stroke-width="1.6"/>'
             f'<rect x="{x + 4.2}" y="{y + 4.2}" width="{w - 8.4:.1f}" height="{h - 8.4}" rx="{r - 4}" fill="none" '
             f'stroke="#fff" stroke-opacity="0.22" stroke-width="0.9" mask="url(#{pid}m1)"/>'
             f'<rect {rim} fill="none" stroke="url(#lgchrome)" stroke-width="2.2" mask="url(#{pid}m1)"/>'
             f'<rect {rim} fill="none" stroke="#fff" stroke-opacity="0.6" stroke-width="6" mask="url(#{pid}m2)" filter="url(#lgbloom)"/>'
             f'<rect {rim} fill="none" stroke="#fff" stroke-opacity="0.95" stroke-width="3.2" mask="url(#{pid}m2)" filter="url(#lgsoft)"/>'
             f'</g>'
             f'<g opacity="0.55">{fade_in(start + t_wide + 0.5, 1.2)}{light}</g>')
    return defs, back, front
