"""
Títulos com fonte própria (Goodly), em versões para tema escuro e claro:
  assets/subtitle-dark.svg / subtitle-light.svg  -> "C++ Developer · Web Development Enthusiast"
  assets/about-dark.svg    / about-light.svg     -> "ABOUT ME"
  assets/tech-dark.svg     / tech-light.svg      -> "TECH STACK"
  assets/stats-dark.svg    / stats-light.svg     -> "GITHUB STATS"

As letras viram desenho vetorial, então o arquivo da fonte não vai para o
repositório: ele fica em fonts-local/ (fora do git). Sem a fonte, o script
mantém os SVGs que já existem. Textos e pesos em perfil.toml ([titulos]).
"""
from __future__ import annotations

import svgkit as K
from svgkit import ROOT, esc

COLORS = {"dark": "#e6edf3", "light": "#1f2328"}


def svg(text: str, font: str, size: float, tracking: float, color: str) -> str:
    from fonttext import outline
    pad = 4
    d, w, h, _ = outline(font, text, size, tracking=tracking, pad_x=pad, pad_y=pad)
    W, H = int(w + 2 * pad + 1), int(h + 2 * pad + 1)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
            f'role="img" aria-label="{esc(text)}"><title>{esc(text)}</title>'
            f'<path d="{d}" fill="{color}"/></svg>\n')


def generate(cfg: dict) -> None:
    tt = cfg.get("titulos", {})
    items = [
        ("subtitle", tt.get("subtitulo", "C++ Developer · Web Development Enthusiast"),
         tt.get("fonte_subtitulo", "fonts-local/goodly-semibold.otf"), 30, 0.01),
        ("about", tt.get("about", "ABOUT ME"),
         tt.get("fonte_about", "fonts-local/goodly-bold.otf"), 34, 0.12),
        ("tech", tt.get("tech", "TECH STACK"),
         tt.get("fonte_about", "fonts-local/goodly-bold.otf"), 34, 0.12),
        ("stats", tt.get("stats", "GITHUB STATS"),
         tt.get("fonte_about", "fonts-local/goodly-bold.otf"), 34, 0.12),
    ]
    for name, text, font_rel, size, tracking in items:
        font = ROOT / font_rel
        if not font.exists():
            print(f"· fonte não encontrada ({font_rel}): mantendo {name}-*.svg")
            continue
        try:
            for theme, color in COLORS.items():
                K.write(f"{name}-{theme}.svg", svg(text, str(font), size, tracking, color))
        except ImportError:
            print("· instale fonttools e uharfbuzz para refazer os títulos")
            return
