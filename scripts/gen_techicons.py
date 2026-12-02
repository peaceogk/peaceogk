"""
Ícones da Tech Stack (assets/tech-stack.svg): quadrados pretos foscos com chanfro
suave, logos em prata acetinada com relevo e um brilho de "liquid metal"
percorrendo a borda de cada um, devagar e em onda.
Logos: Simple Icons (CC0), em scripts/logos.json. Lista em perfil.toml ([stack]).
"""
from __future__ import annotations

import json
from pathlib import Path

import svgkit as K
from glass import BLOOM_FILTER, GLASS_RING, GLASS_SPOTS, liquid_rim
from svgkit import esc

LOGOS = json.loads((Path(__file__).parent / "logos.json").read_text(encoding="utf-8"))["logos"]

S = 78          # tamanho do quadrado
GAP = 20
M = 18          # margem para sombra e brilho
R = S * 0.24    # raio dos cantos (estilo ícone de app)
LOGO = S * 0.48


def defs_common() -> str:
    return f"""
<filter id="tileShadow" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="0" dy="6" stdDeviation="6" flood-color="#000" flood-opacity="0.65"/></filter>
<filter id="logoShadow" x="-20%" y="-20%" width="140%" height="150%"><feGaussianBlur stdDeviation="1.4"/></filter>
{BLOOM_FILTER}
<linearGradient id="tb" x1="0" y1="0" x2="0.55" y2="1"><stop offset="0" stop-color="#2d2e31"/><stop offset="0.55" stop-color="#141416"/><stop offset="1" stop-color="#09090a"/></linearGradient>
<linearGradient id="tbev" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.24"/><stop offset="0.35" stop-color="#fff" stop-opacity="0.04"/><stop offset="0.8" stop-color="#000" stop-opacity="0.35"/><stop offset="1" stop-color="#9fbaff" stop-opacity="0.22"/></linearGradient>
<linearGradient id="tface" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#202124"/><stop offset="1" stop-color="#0d0d0f"/></linearGradient>
<radialGradient id="tkey" cx="0.5" cy="0" r="0.75"><stop offset="0" stop-color="#fff" stop-opacity="0.13"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<linearGradient id="silver" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="0.22" stop-color="#d3d5d9"/><stop offset="0.44" stop-color="#8c9096"/><stop offset="0.58" stop-color="#eceef0"/><stop offset="0.8" stop-color="#a5a9af"/><stop offset="1" stop-color="#6b6f75"/></linearGradient>
<linearGradient id="edge" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.7"/><stop offset="0.5" stop-color="#fff" stop-opacity="0.08"/><stop offset="1" stop-color="#bcd2ff" stop-opacity="0.25"/></linearGradient>
<pattern id="brush" width="97" height="5" patternUnits="userSpaceOnUse">
<rect y="0.3" width="60" height="0.5" fill="#fff" fill-opacity="0.18"/><rect x="40" y="1.6" width="57" height="0.45" fill="#000" fill-opacity="0.14"/>
<rect x="10" y="2.9" width="70" height="0.4" fill="#fff" fill-opacity="0.12"/><rect x="55" y="4.1" width="42" height="0.5" fill="#000" fill-opacity="0.12"/></pattern>"""


def tile(i: int, slug: str, x: float, y: float, lap: float, total: int) -> tuple[str, str]:
    logo = LOGOS[slug]
    sc = LOGO / 24
    lx, ly = x + (S - LOGO) / 2, y + (S - LOGO) / 2 + 1
    d = logo["d"]

    def at(dx, dy):
        return f'transform="translate({lx + dx:.2f} {ly + dy:.2f}) scale({sc:.4f})"'

    rim_defs, rim = liquid_rim(f"t{i}", x, y, S, S, R, lap=lap, phase=i / total * 0.6, spot_r=34,
                               spots=GLASS_SPOTS, ring=GLASS_RING, base="#d9dbde", base_opacity=0.2)
    body = f"""<g>
<rect x="{x}" y="{y}" width="{S}" height="{S}" rx="{R:.1f}" fill="url(#tb)" filter="url(#tileShadow)"/>
<rect x="{x + 4}" y="{y + 4}" width="{S - 8}" height="{S - 8}" rx="{R - 3:.1f}" fill="url(#tface)"/>
<rect x="{x + 4}" y="{y + 4}" width="{S - 8}" height="{S - 8}" rx="{R - 3:.1f}" fill="url(#tkey)"/>
<rect x="{x + 0.7}" y="{y + 0.7}" width="{S - 1.4}" height="{S - 1.4}" rx="{R - 0.7:.1f}" fill="none" stroke="url(#tbev)" stroke-width="1.4"/>
<path d="{d}" {at(0, 2.6)} fill="#000" fill-opacity="0.8" filter="url(#logoShadow)"/>
<path d="{d}" {at(0, 1.5)} fill="#2e3034"/>
<path d="{d}" {at(0, 0.8)} fill="#5a5d63"/>
<path d="{d}" {at(0, 0)} fill="url(#silver)"/>
<path d="{d}" {at(0, 0)} fill="url(#brush)"/>
<path d="{d}" {at(0, 0)} fill="none" stroke="url(#edge)" stroke-width="{0.7 / sc:.2f}"/>
{rim}
</g>"""
    return rim_defs, body


def build(cfg: dict) -> str:
    slugs = cfg.get("stack", {}).get("icones") or ["cplusplus", "python", "html5", "css",
                                                    "javascript", "arduino", "git", "github"]
    slugs = [s for s in slugs if s in LOGOS]
    lap = cfg.get("stack", {}).get("velocidade_borda", 10)
    n = len(slugs)
    W = int(2 * M + n * S + (n - 1) * GAP)
    H = int(2 * M + S + 8)
    defs, tiles = [], []
    for i, slug in enumerate(slugs):
        rd, body = tile(i, slug, M + i * (S + GAP), M, lap, n)
        defs.append(rd)
        tiles.append(body)
    names = ", ".join(LOGOS[s]["titulo"] for s in slugs)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="ts">
<title id="ts">Tech stack: {esc(names)}</title>
<defs>{defs_common()}{"".join(defs)}</defs>
{"".join(tiles)}
</svg>
"""


def generate(cfg: dict) -> None:
    K.write("tech-stack.svg", build(cfg))
