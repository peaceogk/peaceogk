"""
Transforma um texto em desenho vetorial (paths SVG) usando um arquivo de fonte.
Assim o SVG mostra a fonte certinha sem carregar o arquivo da fonte.
Precisa de: pip install fonttools uharfbuzz
"""
from __future__ import annotations


def outline(font_path: str, text: str, size: float, features: dict | None = None,
            tracking: float = 0.0, pad_x: float = 0.0, pad_y: float = 0.0):
    """Devolve (path_d, largura, altura, topo) já posicionado com o canto em (pad_x, pad_y).
    tracking = espaço extra entre letras, em fração do tamanho (ex.: 0.08)."""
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
    hb.shape(hb_font, buf, features or {})

    tt = TTFont(font_path)
    order = tt.getGlyphOrder()
    gset = tt.getGlyphSet()
    upm = tt["head"].unitsPerEm
    scale = size / upm

    glyphs, x = [], 0.0
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        glyphs.append((order[info.codepoint], (x + pos.x_offset) * scale, pos.y_offset * scale))
        x += pos.x_advance + tracking * upm

    bounds = BoundsPen(gset)
    for name, gx, gy in glyphs:
        gset[name].draw(TransformPen(bounds, (scale, 0, 0, scale, gx, gy)))
    xmin, ymin, xmax, ymax = bounds.bounds

    pen = SVGPathPen(gset, ntos=lambda v: f"{v:.1f}")
    for name, gx, gy in glyphs:
        gset[name].draw(TransformPen(pen, (scale, 0, 0, -scale, gx - xmin + pad_x, ymax - gy + pad_y)))
    return pen.getCommands(), xmax - xmin, ymax - ymin, ymax
