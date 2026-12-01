"""
Botões das redes sociais (assets/social-<nome>.svg), em pílula com borda de
liquid metal animada, e o trecho do README entre os marcadores
<!-- redes:inicio --> e <!-- redes:fim --> (com os links de perfil.toml).

Os rótulos usam a fonte Goodly convertida em desenho (fonts-local/, fora do git).
Sem a fonte, os SVGs atuais são mantidos; o trecho do README é sempre atualizado.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import svgkit as K
from glass import BLOOM_FILTER, liquid_rim
from svgkit import ROOT, esc

LOGOS = json.loads((Path(__file__).parent / "logos.json").read_text(encoding="utf-8"))["logos"]
H = 42
M = 12
ICON = 18
LABEL_PX = 17

STYLE = {
    "github":    {"fill": "#141518", "icon": "#f2f3f5",
                  "spots": [("#9aa0a8", 0.05, 2.0), ("#ffffff", 0.0, 1.8)], "base": "#ffffff"},
    "x":         {"fill": "#141518", "icon": "#f2f3f5",
                  "spots": [("#9aa0a8", 0.05, 2.0), ("#ffffff", 0.0, 1.8)], "base": "#ffffff"},
    "telegram":  {"fill": "#0b1a2a", "icon": "#2aa8ea",
                  "spots": [("#1d8fd8", 0.05, 2.2), ("#9fe0ff", 0.0, 1.8)], "base": "#4cb8f0"},
    "instagram": {"fill": "#200c1d", "icon": "url(#ig)",
                  "spots": [("#ffb35c", 0.06, 2.0), ("#ff4f9a", 0.03, 2.2), ("#ffe0f0", 0.0, 1.8)], "base": "#ff6aa8"},
    "gmail":     {"fill": "#260c0b", "icon": "#ea4335",
                  "spots": [("#ff4a3a", 0.05, 2.2), ("#ffc2b8", 0.0, 1.8)], "base": "#ff5a48"},
}
IG_GRADIENT = ('<radialGradient id="ig" cx="0.3" cy="1.07" r="1.2"><stop offset="0" stop-color="#fdf497"/>'
               '<stop offset="0.25" stop-color="#fd5949"/><stop offset="0.55" stop-color="#d6249f"/>'
               '<stop offset="0.9" stop-color="#285AEB"/></radialGradient>')


def pill(name: str, label: str, font: str, phase: float, lap: float) -> str:
    from fonttext import outline
    st = STYLE.get(name, STYLE["github"])
    d_label, lw, lh, _ = outline(font, label, LABEL_PX)
    pad, gap = 20, 9
    w = pad + ICON + gap + lw + pad
    W, Hh = int(w + 2 * M), int(H + 2 * M)
    x, y = M, M
    lx = x + pad + ICON + gap
    ly = y + (H - lh) / 2
    ix, iy = x + pad, y + (H - ICON) / 2
    rim_defs, rim = liquid_rim("p", x, y, w, H, H / 2, lap=lap, phase=phase, spots=st["spots"],
                               spot_r=30, iridescent=0.18 if name in ("github", "x") else 0,
                               base=st["base"], base_opacity=0.28)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{Hh}" viewBox="0 0 {W} {Hh}" role="img" aria-label="{esc(label)}">
<title>{esc(label)}</title>
<defs>{BLOOM_FILTER}{IG_GRADIENT if name == "instagram" else ""}
<filter id="ps" x="-20%" y="-50%" width="140%" height="220%"><feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#000" flood-opacity="0.5"/></filter>
<linearGradient id="sheen" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.10"/><stop offset="0.5" stop-color="#fff" stop-opacity="0"/></linearGradient>
{rim_defs}</defs>
<rect x="{x}" y="{y}" width="{w:.1f}" height="{H}" rx="{H / 2}" fill="{st['fill']}" filter="url(#ps)"/>
<rect x="{x + 1}" y="{y + 1}" width="{w - 2:.1f}" height="{H / 2}" rx="{H / 2 - 1}" fill="url(#sheen)"/>
{rim}
<path d="{LOGOS[name]['d']}" transform="translate({ix:.1f} {iy:.1f}) scale({ICON / 24:.4f})" fill="{st['icon']}"/>
<path d="{d_label}" transform="translate({lx:.1f} {ly:.1f})" fill="#f2f3f5"/>
</svg>
"""


def readme_block(redes: list[dict]) -> str:
    items = []
    for r in redes:
        img = (f'<img src="./assets/social-{r["nome"]}.svg" height="{H + 2 * M}" '
               f'alt="{esc(r.get("rotulo", r["nome"]))}" />')
        link = (r.get("link") or "").strip()
        items.append(f'  <a href="{esc(link)}">{img}</a>' if link else f"  {img}")
    return "<p align=\"center\">\n" + "\n".join(items) + "\n</p>"


def update_readme(redes: list[dict]) -> None:
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    pattern = re.compile(r"(<!-- redes:inicio -->).*?(<!-- redes:fim -->)", re.S)
    if not pattern.search(text):
        return
    new = pattern.sub(lambda m: m.group(1) + "\n" + readme_block(redes) + "\n" + m.group(2), text)
    if new != text:
        readme.write_text(new, encoding="utf-8")
        print("· README.md: links das redes atualizados")


def generate(cfg: dict) -> None:
    redes = [r for r in cfg.get("redes", []) if r.get("nome") in LOGOS]
    update_readme(redes)
    font = ROOT / cfg.get("titulos", {}).get("fonte_subtitulo", "fonts-local/goodly-semibold.otf")
    if not font.exists():
        print("· fonte dos botões não encontrada: mantendo social-*.svg")
        return
    lap = cfg.get("stack", {}).get("velocidade_borda", 10)
    try:
        for i, r in enumerate(redes):
            K.write(f"social-{r['nome']}.svg",
                    pill(r["nome"], r.get("rotulo", r["nome"]), str(font), i / max(len(redes), 1), lap * 0.8))
    except ImportError:
        print("· instale fonttools e uharfbuzz para refazer os botões")
