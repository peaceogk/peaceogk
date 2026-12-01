"""
Card estilo terminal (assets/terminal-card.svg):
arte ASCII à esquerda (sobre um fundo de pontinhos animado) + prompt digitando,
e o painel de infos à direita. Os destaques usam um degradê animado.

Conteúdo e cores em perfil.toml; arte em assets/ascii-art.txt + assets/ascii-colors.txt.
"""
from __future__ import annotations

import random

import svgkit as K
from svgkit import ASSETS, BG, PANEL, BORDER, TEXT, MUTED, esc

SWATCHES = ["#484f58", "#ff7b72", "#3fb950", "#d29922",
            "#58a6ff", "#bc8cff", "#39c5cf", "#f0f6fc"]

W = 1000
BAR_H = 40
FS, LH = 16, 25
TITLE_FS = 21
PROMPT_FS = 15
LEFT_X, LEFT_W = 36, 414
RIGHT_X = 482
MAX_COLS = int((W - RIGHT_X - 30) / (FS * K.CHAR))
# brilho de cada caractere da arte (ascii-colors.txt: a = mais apagado, e = mais forte)
LEVELS = {"a": 0.42, "b": 0.58, "c": 0.74, "d": 0.88, "e": 1.0}


def fmt(n) -> str:
    return "—" if n is None else f"{n:,}"


# ---------------------------------------------------------------------------
#  Degradê animado (vermelho → azul → roxo → vermelho, deslizando sem emenda)
# ---------------------------------------------------------------------------
def flow_gradient(colors: list[str], seconds: float, period: float = 520) -> str:
    cycle = colors + [colors[0]]
    stops = "".join(f'<stop offset="{i / (len(cycle) - 1):.3f}" stop-color="{c}"/>'
                    for i, c in enumerate(cycle))
    return (f'<linearGradient id="flow" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{period}" y2="0" '
            f'spreadMethod="repeat" gradientTransform="rotate(18)">{stops}'
            f'<animateTransform attributeName="gradientTransform" type="translate" from="0 0" to="{period} 0" '
            f'dur="{seconds}s" additive="sum" repeatCount="indefinite"/></linearGradient>')


# ---------------------------------------------------------------------------
#  Fundo de pontinhos (halftone) com manchas escuras e claras passando devagar
# ---------------------------------------------------------------------------
def halftone(x: float, y: float, w: float, h: float) -> tuple[str, str]:
    rnd = random.Random(11)

    def drift(n, color):
        out = []
        for _ in range(n):
            r = rnd.uniform(0.22, 0.38) * max(w, h)
            x0, y0 = rnd.uniform(x, x + w), rnd.uniform(y, y + h)
            x1, y1 = rnd.uniform(x, x + w), rnd.uniform(y, y + h)
            dur = rnd.uniform(14, 24)
            out.append(
                f'<circle cx="{x0:.0f}" cy="{y0:.0f}" r="{r:.0f}" fill="url(#{color})">'
                f'<animate attributeName="cx" values="{x0:.0f};{x1:.0f};{x0:.0f}" dur="{dur:.1f}s" repeatCount="indefinite"/>'
                f'<animate attributeName="cy" values="{y0:.0f};{y1:.0f};{y0:.0f}" dur="{dur * 1.3:.1f}s" repeatCount="indefinite"/>'
                f'</circle>')
        return "".join(out)

    defs = f"""<pattern id="dots" width="7" height="7" patternUnits="userSpaceOnUse">
<rect x="2.3" y="2.3" width="2.4" height="2.4" fill="{TEXT}"/></pattern>
<radialGradient id="vign" cx=".5" cy=".5" r=".5">
<stop offset="0.35" stop-color="#fff"/><stop offset="1" stop-color="#000"/></radialGradient>
<radialGradient id="blobDark"><stop offset="0" stop-color="#000" stop-opacity="0.95"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
<radialGradient id="blobLight"><stop offset="0" stop-color="#fff" stop-opacity="0.9"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<mask id="mBase" maskUnits="userSpaceOnUse" x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}">
<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" fill="url(#vign)"/>{drift(4, "blobDark")}</mask>
<mask id="mHi" maskUnits="userSpaceOnUse" x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}">
{drift(3, "blobLight")}</mask>"""
    layers = (f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" fill="url(#dots)" opacity="0.16" mask="url(#mBase)"/>'
              f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" fill="url(#dots)" opacity="0.22" mask="url(#mHi)"/>')
    return defs, layers


# ---------------------------------------------------------------------------
#  Arte ASCII
# ---------------------------------------------------------------------------
def art_lines(art: list[str], levels: list[str], x: float, top: float, fs: float, lh: float) -> str:
    cw = fs * K.CHAR
    out = []
    for i, line in enumerate(art):
        if not line.strip():
            continue
        codes = (levels[i] if i < len(levels) else "").ljust(len(line), "c")
        spans, run_lvl, run = [], None, ""

        def flush():
            if not run:
                return
            if run_lvl is None:
                spans.append(esc(run))
            else:
                bold = ' font-weight="700"' if run_lvl >= 0.88 else ""
                spans.append(f'<tspan fill-opacity="{run_lvl}"{bold}>{esc(run)}</tspan>')

        for ch, code in zip(line, codes):
            lvl = LEVELS.get(code, 0.74) if ch != " " else None
            if ch != " " and lvl != run_lvl:
                flush()
                run_lvl, run = lvl, ""
            run += ch
        flush()
        y = top + (i + 1) * lh - 3
        out.append(f'<text x="{x:.1f}" y="{y:.1f}" textLength="{len(line) * cw:.1f}" '
                   f'lengthAdjust="spacing">{"".join(spans)}</text>')
    return "".join(out)


# ---------------------------------------------------------------------------
#  Card
# ---------------------------------------------------------------------------
def build(cfg: dict, data: dict, art: list[str], levels: list[str]) -> str:
    user = cfg.get("usuario", "user")
    host = cfg.get("host", "github")
    card = cfg.get("card", {})
    phrases = card.get("frases") or ["hello, world"]
    info = [list(row) for row in card.get("info", [])]
    grad = card.get("degrade", ["#f38ba8", "#89b4fa", "#cba6f7"])
    grad_s = card.get("velocidade_degrade", 9)
    art_cfg = cfg.get("arte", {})
    art_fs = art_cfg.get("tamanho_fonte", 11)
    art_lh = art_fs * K.CHAR * 1.9
    FLOW = "url(#flow)"

    st = cfg.get("estatisticas", {})
    if st.get("mostrar", True):
        info.append(["", ""])
        info += [
            [st.get("repositorios", "Repositories"), fmt(data.get("repos"))],
            [st.get("stars", "Stars"), fmt(data.get("stars"))],
            [st.get("seguidores", "Followers"), fmt(data.get("followers"))],
            [st.get("contribuicoes", "Contributions"),
             f'{fmt(data.get("contributions_last_year"))} {st.get("ultimo_ano", "")}'.strip()],
        ]
    for key, val in info:
        if len(key) + 2 + len(val) > MAX_COLS:
            print(f"! linha longa (máx. {MAX_COLS} caracteres): {key}: {val}")

    # ----- coluna direita -----
    top = BAR_H + 40
    title = f"{user}@{host}"
    title_y = top + TITLE_FS
    y = title_y + 40
    rows = []
    for key, val in info:
        if not key and not val:
            y += LH * 0.55
            continue
        rows.append(f'<text x="{RIGHT_X}" y="{y:.1f}" class="t"><tspan class="k">{esc(key)}</tspan>'
                    f'<tspan class="m">: </tspan><tspan class="v">{esc(val)}</tspan></text>')
        y += LH
    pal_y = y + 4
    swatches = "".join(f'<rect x="{RIGHT_X + i * 30}" y="{pal_y:.1f}" width="22" height="22" '
                       f'rx="4" fill="{c}"/>' for i, c in enumerate(SWATCHES))
    right_bottom = pal_y + 22

    # ----- coluna esquerda: arte + prompt -----
    acw = art_fs * K.CHAR
    cols = max((len(line) for line in art), default=1)
    art_w, art_h = cols * acw, len(art) * art_lh
    gap, prompt_h = 52, 30 + PROMPT_FS
    group_h = art_h + gap + prompt_h
    art_top = top + max(0, (right_bottom - top - group_h) / 2)
    art_x = LEFT_X + (LEFT_W - art_w) / 2
    ht_defs, ht_layers = halftone(LEFT_X - 10, art_top - 26, LEFT_W + 20, art_h + 52)

    px = LEFT_X + 8
    p1 = art_top + art_h + gap
    p2 = p1 + 30
    pcw = PROMPT_FS * K.CHAR
    text_x = px + 20 + 2 * pcw
    per_phrase, cursor, total = K.typing_timeline([len(p) for p in phrases], pcw)
    clips = "".join(
        f'<clipPath id="c{i}"><rect x="{text_x:.1f}" y="{p2 - PROMPT_FS:.1f}" width="0" '
        f'height="{PROMPT_FS * 1.5:.1f}">{K.animate("width", fr, total)}</rect></clipPath>'
        for i, fr in enumerate(per_phrase))
    typed = "".join(f'<text x="{text_x:.1f}" y="{p2:.1f}" class="typed" clip-path="url(#c{i})">'
                    f'{esc(p)}</text>' for i, p in enumerate(phrases))

    height = int(max(right_bottom, p2 + 10) + 42)
    title_w = len(title) * TITLE_FS * K.CHAR
    desc = "; ".join(f"{k}: {v}" for k, v in info if k)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" viewBox="0 0 {W} {height}" role="img" aria-labelledby="title desc">
<title id="title">{esc(title)}</title>
<desc id="desc">{esc(desc)}</desc>
<defs>
<style>{K.font_faces()}
text{{font-family:{K.FONT_STACK};}}
.t{{font-size:{FS}px;}} .k{{fill:{TEXT};font-weight:700;}} .m,.v{{fill:{MUTED};}}
.art text{{font-size:{art_fs}px;white-space:pre;}}
.p{{font-size:{PROMPT_FS}px;}} .typed{{font-size:{PROMPT_FS}px;fill:{TEXT};}}
</style>
{flow_gradient(grad, grad_s)}
<clipPath id="win"><rect x="1" y="1" width="{W - 2}" height="{height - 2}" rx="12"/></clipPath>
{ht_defs}
{clips}
</defs>
<g clip-path="url(#win)">
<rect width="{W}" height="{height}" fill="{BG}"/>
<rect width="{W}" height="{BAR_H}" fill="{PANEL}"/>
<line x1="0" y1="{BAR_H}" x2="{W}" y2="{BAR_H}" stroke="{BORDER}"/>
<circle cx="24" cy="{BAR_H / 2}" r="6" fill="#ff5f57"/><circle cx="44" cy="{BAR_H / 2}" r="6" fill="#febc2e"/><circle cx="64" cy="{BAR_H / 2}" r="6" fill="#28c840"/>
<text x="{W / 2}" y="{BAR_H / 2 + 4.5}" text-anchor="middle" style="font-size:13px;fill:{MUTED}">{esc(title)}: ~</text>

{ht_layers}
<g class="art" fill="{FLOW}">{art_lines(art, levels, art_x, art_top, art_fs, art_lh)}</g>

<g class="p">
<path d="M{px + 20} {p1 - 5.5:.1f} H{px} V{p2 - 5.5:.1f} h14" stroke="{FLOW}" stroke-opacity="0.85" stroke-width="1.6" fill="none"/>
<text x="{px + 26}" y="{p1:.1f}" fill="{FLOW}">({esc(title)})-[~]</text>
<text x="{px + 20}" y="{p2:.1f}" fill="{FLOW}" font-weight="700">$</text>
</g>
{typed}
<rect x="{text_x:.1f}" y="{p2 - PROMPT_FS * 0.82:.1f}" width="{pcw:.1f}" height="{PROMPT_FS * 1.05:.1f}" fill="{FLOW}">
{K.animate("x", cursor, total, base=text_x)}
<animate attributeName="opacity" values="1;0" dur="1s" calcMode="discrete" repeatCount="indefinite"/></rect>

<text x="{RIGHT_X}" y="{title_y:.1f}" style="font-size:{TITLE_FS}px;font-weight:700"><tspan fill="{FLOW}">{esc(user)}</tspan><tspan fill="{TEXT}">@</tspan><tspan fill="{FLOW}">{esc(host)}</tspan></text>
<line x1="{RIGHT_X}" y1="{title_y + 12:.1f}" x2="{RIGHT_X + title_w:.1f}" y2="{title_y + 12:.1f}" stroke="{FLOW}" stroke-width="2" stroke-linecap="round"/>
{"".join(rows)}
{swatches}
</g>
<rect x="1" y="1" width="{W - 2}" height="{height - 2}" rx="12" fill="none" stroke="{BORDER}" stroke-width="1.5"/>
</svg>
"""


def generate(cfg: dict, data: dict) -> None:
    def read(name):
        path = ASSETS / name
        return path.read_text(encoding="utf-8").rstrip("\n").split("\n") if path.exists() else []
    K.write("terminal-card.svg", build(cfg, data, read("ascii-art.txt"), read("ascii-colors.txt")))
