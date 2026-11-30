"""
Título do topo ("Hey there! I'm Kevin 👋") com fonte própria:
  assets/greeting-dark.svg   (tema escuro do GitHub)
  assets/greeting-light.svg  (tema claro)

As letras viram desenho vetorial (paths), então o SVG não carrega o arquivo
da fonte. A fonte fica só no seu PC, numa pasta ignorada pelo git
(veja [saudacao] em perfil.toml). Sem a fonte, o script mantém os SVGs atuais.

Precisa de: pip install fonttools uharfbuzz
"""
from __future__ import annotations

import svgkit as K
from svgkit import ROOT, esc

FONT_PX = 74          # tamanho da letra
PAD_X, PAD_Y = 8, 10
EMOJI_PX = 50

THEMES = {
    "dark": {"text": "#e6edf3", "name": None},
    "light": {"text": "#1f2328", "name": "#0f766e"},
}


def outline(font_path: str, text: str, features: dict):
    """Desenha o texto com a fonte e devolve (path_d por trecho, largura, topo, base)."""
    import uharfbuzz as hb
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont

    data = open(font_path, "rb").read()
    hb_font = hb.Font(hb.Face(data))
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(hb_font, buf, features)

    tt = TTFont(font_path)
    order = tt.getGlyphOrder()
    gset = tt.getGlyphSet()
    scale = FONT_PX / tt["head"].unitsPerEm

    glyphs, x = [], 0.0
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        name = order[info.codepoint]
        glyphs.append((info.cluster, name, (x + pos.x_offset) * scale, pos.y_offset * scale))
        x += pos.x_advance

    # caixa real do desenho, para recortar o SVG certinho
    bounds = BoundsPen(gset)
    for _, name, gx, gy in glyphs:
        gset[name].draw(TransformPen(bounds, (scale, 0, 0, scale, gx, gy)))
    xmin, ymin, xmax, ymax = bounds.bounds

    def path_for(lo: int, hi: int) -> str:
        pen = SVGPathPen(gset, ntos=lambda v: f"{v:.1f}")
        for cluster, name, gx, gy in glyphs:
            if lo <= cluster < hi:
                # y para baixo no SVG: espelha e desloca pela altura do topo
                gset[name].draw(TransformPen(pen, (scale, 0, 0, -scale, gx - xmin + PAD_X, ymax - gy + PAD_Y)))
        return pen.getCommands()

    return path_for, (xmax - xmin), (ymax - ymin), ymax


def build(cfg: dict, theme: str, font_path: str) -> str:
    sd = cfg.get("saudacao", {})
    before = sd.get("texto", "Hey there! I’m ")
    name = sd.get("destaque", "Kevin")
    emoji = sd.get("emoji", "👋")
    features = {f: True for f in sd.get("recursos_fonte", [])}
    accent = cfg.get("cor_destaque", "#7fd1c7")

    path_for, width, height, top = outline(font_path, before + name, features)
    split = len(before)
    colors = THEMES[theme]
    name_col = colors["name"] or accent

    base_y = top + PAD_Y                      # linha de base do texto
    emoji_x = width + PAD_X + 10
    W = int(emoji_x + EMOJI_PX * 1.25 + PAD_X)
    H = int(height + 2 * PAD_Y)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="g">
<title id="g">{esc(before + name + " " + emoji)}</title>
<style>
.wave{{font-family:'Apple Color Emoji','Segoe UI Emoji','Noto Color Emoji',sans-serif;font-size:{EMOJI_PX}px;
transform-box:fill-box;transform-origin:70% 75%;animation:wave 2.6s ease-in-out infinite;}}
@keyframes wave{{0%,55%,100%{{transform:rotate(0)}}10%,30%{{transform:rotate(14deg)}}20%{{transform:rotate(-8deg)}}40%{{transform:rotate(-4deg)}}48%{{transform:rotate(9deg)}}}}
</style>
<path d="{path_for(0, split)}" fill="{colors['text']}"/>
<path d="{path_for(split, 10_000)}" fill="{name_col}"/>
<text x="{emoji_x:.1f}" y="{base_y - 2:.1f}" class="wave">{emoji}</text>
</svg>
"""


def generate(cfg: dict) -> None:
    sd = cfg.get("saudacao", {})
    font = ROOT / sd.get("fonte", "fonts-local/Heathergreen.otf")
    if not font.exists():
        print(f"· fonte da saudação não encontrada ({font.relative_to(ROOT)}): mantendo greeting-*.svg")
        return
    try:
        for theme in THEMES:
            K.write(f"greeting-{theme}.svg", build(cfg, theme, str(font)))
    except ImportError:
        print("· instale fonttools e uharfbuzz para refazer a saudação: mantendo greeting-*.svg")
