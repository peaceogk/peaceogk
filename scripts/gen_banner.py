"""
Banner do topo (assets/banner.svg) feito a partir de assets/banner-source.png.

A imagem é usada como "máscara": o que é claro vira branco e o fundo preto
fica transparente, então o banner se funde com o fundo escuro do GitHub.
Em volta, partículas e caracteres ASCII bem sutis, nas cores da borboleta.
Para trocar a imagem, substitua assets/banner-source.png (fundo escuro + desenho claro).
"""
from __future__ import annotations

import base64
import random
import struct

import svgkit as K
from svgkit import ASSETS, BG, esc

W, H = 1000, 360
# posição da figura: escala e deslocamento da imagem original dentro do banner
SCALE = 1.05
OFFSET_X, OFFSET_Y = 60, -75


def png_size(data: bytes) -> tuple[int, int]:
    return struct.unpack(">II", data[16:24])


def build(cfg: dict) -> str:
    src = ASSETS / "banner-source.png"
    raw = src.read_bytes()
    iw, ih = png_size(raw)
    b64 = base64.b64encode(raw).decode()
    accent = cfg.get("cor_destaque", "#7fd1c7")
    second = cfg.get("cor_segunda", "#f47174")

    rnd = random.Random(7)  # fixo: o banner não muda a cada execução

    # textura ASCII bem apagada (lembra o fundo da arte de referência)
    glyphs = []
    for _ in range(140):
        x, y = rnd.uniform(470, 985), rnd.uniform(18, H - 12)
        ch = rnd.choice(".:+.:.+?%")
        col = second if rnd.random() < 0.35 else K.MUTED
        op = rnd.uniform(0.10, 0.32)
        tw = f' class="tw{rnd.randrange(3)}"' if rnd.random() < 0.3 else ""
        glyphs.append(f'<text x="{x:.0f}" y="{y:.0f}" fill="{col}" opacity="{op:.2f}"{tw}>{esc(ch)}</text>')

    # partículas subindo devagar
    dots = []
    for _ in range(34):
        x = rnd.uniform(40, 980)
        y0 = rnd.uniform(60, H + 10)
        rise = rnd.uniform(60, 160)
        r = rnd.uniform(0.8, 2.1)
        col = rnd.choice([accent, accent, "#e6edf3", second])
        dur = rnd.uniform(7, 14)
        begin = -rnd.uniform(0, dur)
        dots.append(
            f'<circle cx="{x:.1f}" cy="{y0:.1f}" r="{r:.1f}" fill="{col}" opacity="0">'
            f'<animate attributeName="cy" values="{y0:.1f};{y0 - rise:.1f}" dur="{dur:.1f}s" begin="{begin:.1f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;0.8;0" dur="{dur:.1f}s" begin="{begin:.1f}s" repeatCount="indefinite"/>'
            f'</circle>')

    # brilho suave atrás da borboleta (posição na imagem original ~ 290,160)
    gx, gy = OFFSET_X + 290 * SCALE, OFFSET_Y + 160 * SCALE

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="bt">
<title id="bt">Banner: silhouette with a butterfly</title>
<defs>
<style>
text{{font-family:{K.FONT_STACK};font-size:12px;}}
@keyframes tw{{0%,100%{{opacity:.08}}50%{{opacity:.55}}}}
.tw0{{animation:tw 4s ease-in-out infinite;}}
.tw1{{animation:tw 4s ease-in-out -1.3s infinite;}}
.tw2{{animation:tw 4s ease-in-out -2.6s infinite;}}
</style>
<clipPath id="frame"><rect width="{W}" height="{H}" rx="12"/></clipPath>
<filter id="mask" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB">
<feColorMatrix type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0.30 0.59 0.11 0 0"/>
<feComponentTransfer><feFuncA type="linear" slope="1.12" intercept="-0.05"/></feComponentTransfer>
</filter>
<radialGradient id="glow"><stop offset="0" stop-color="{accent}" stop-opacity="0.22"/><stop offset="1" stop-color="{accent}" stop-opacity="0"/></radialGradient>
<linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop offset="0.72" stop-color="{BG}" stop-opacity="0"/><stop offset="1" stop-color="{BG}" stop-opacity="0.85"/></linearGradient>
</defs>
<g clip-path="url(#frame)">
<rect width="{W}" height="{H}" fill="{BG}"/>
<g>{"".join(glyphs)}</g>
<circle cx="{gx:.0f}" cy="{gy:.0f}" r="110" fill="url(#glow)"/>
<image x="{OFFSET_X}" y="{OFFSET_Y}" width="{iw * SCALE:.0f}" height="{ih * SCALE:.0f}" filter="url(#mask)" href="data:image/png;base64,{b64}"/>
<g>{"".join(dots)}</g>
<rect width="{W}" height="{H}" fill="url(#fade)"/>
</g>
</svg>
"""


def generate(cfg: dict) -> None:
    K.write("banner.svg", build(cfg))
