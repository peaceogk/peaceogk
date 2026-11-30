"""
Card estilo terminal (assets/terminal-card.svg):
arte ASCII colorida à esquerda + prompt digitando, e o painel de infos à direita.
Conteúdo em perfil.toml; arte em assets/ascii-art.txt + assets/ascii-colors.txt.
"""
from __future__ import annotations

import svgkit as K
from svgkit import ASSETS, BG, PANEL, BORDER, TEXT, MUTED, BLUE, esc, mix

SWATCHES = ["#484f58", "#ff7b72", "#3fb950", "#d29922",
            "#58a6ff", "#bc8cff", "#39c5cf", "#f0f6fc"]

W = 1000
BAR_H = 40
FS, LH = 16, 25
TITLE_FS = 21
ART_FS, ART_LH = 14, 16
PROMPT_FS = 15
LEFT_X, LEFT_W = 36, 414
RIGHT_X = 482
MAX_COLS = int((W - RIGHT_X - 30) / (FS * K.CHAR))


def fmt(n) -> str:
    return "—" if n is None else f"{n:,}"


def art_palette(cfg: dict) -> dict:
    teal = cfg.get("arte", {}).get("cor_principal", "#d4efeb")
    red = cfg.get("arte", {}).get("cor_secundaria", cfg.get("cor_segunda", "#f47174"))
    pal = {code: mix(BG, teal, t) for code, t in zip("abcde", (0.42, 0.58, 0.74, 0.88, 1.0))}
    pal.update({code: mix(BG, red, t) for code, t in zip("rstu", (0.45, 0.65, 0.82, 1.0))})
    return pal


def art_lines(art: list[str], colors: list[str], pal: dict, x: float, top: float) -> str:
    cw = ART_FS * K.CHAR
    out, twinkle = [], 0
    for i, line in enumerate(art):
        if not line.strip():
            continue
        codes = colors[i] if i < len(colors) else ""
        codes = codes.ljust(len(line), "c")
        spans, run_code, run = [], None, ""

        def flush():
            nonlocal twinkle
            if not run:
                return
            if run_code is None or run.strip() == "":
                spans.append(esc(run))
            else:
                cls = ""
                if run_code in "rstu":
                    twinkle += 1
                    cls = f' class="tw{twinkle % 3}"'
                if run_code in "de":
                    cls = cls[:-1] + ' b"' if cls else ' class="b"'
                spans.append(f'<tspan fill="{pal.get(run_code, pal["c"])}"{cls}>{esc(run)}</tspan>')

        for ch, code in zip(line, codes):
            if ch != " " and code != run_code:
                flush()
                run_code, run = code, ""
            run += ch
        flush()
        y = top + (i + 1) * ART_LH - 3
        out.append(f'<text x="{x:.1f}" y="{y:.1f}" textLength="{len(line) * cw:.1f}" '
                   f'lengthAdjust="spacing">{"".join(spans)}</text>')
    return "".join(out)


def build(cfg: dict, data: dict, art: list[str], colors: list[str]) -> str:
    user = cfg.get("usuario", "user")
    host = cfg.get("host", "github")
    accent = cfg.get("cor_destaque", "#7fd1c7")
    card = cfg.get("card", {})
    phrases = card.get("frases") or ["hello, world"]
    info = [list(row) for row in card.get("info", [])]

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
    acw = ART_FS * K.CHAR
    cols = max((len(line) for line in art), default=1)
    art_w, art_h = cols * acw, len(art) * ART_LH
    gap, prompt_h = 44, 30 + PROMPT_FS
    group_h = art_h + gap + prompt_h
    art_top = top + max(0, (right_bottom - top - group_h) / 2)
    art_x = LEFT_X + (LEFT_W - art_w) / 2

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
    line_col = mix(accent, BG, 0.15)
    desc = "; ".join(f"{k}: {v}" for k, v in info if k)
    pal = art_palette(cfg)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" viewBox="0 0 {W} {height}" role="img" aria-labelledby="title desc">
<title id="title">{esc(title)}</title>
<desc id="desc">{esc(desc)}</desc>
<defs>
<style>{K.font_faces()}
text{{font-family:{K.FONT_STACK};}}
.t{{font-size:{FS}px;}} .k{{fill:{TEXT};font-weight:700;}} .m,.v{{fill:{MUTED};}}
.art text{{font-size:{ART_FS}px;white-space:pre;}} .b{{font-weight:700;}}
.p{{font-size:{PROMPT_FS}px;}} .typed{{font-size:{PROMPT_FS}px;fill:{TEXT};}}
@keyframes tw{{0%,100%{{opacity:1}}50%{{opacity:.2}}}}
.tw0{{animation:tw 3.2s ease-in-out infinite;}}
.tw1{{animation:tw 3.2s ease-in-out -1.1s infinite;}}
.tw2{{animation:tw 3.2s ease-in-out -2.2s infinite;}}
</style>
<clipPath id="win"><rect x="1" y="1" width="{W - 2}" height="{height - 2}" rx="12"/></clipPath>
<clipPath id="artclip"><rect x="{art_x - 8:.1f}" y="{art_top:.1f}" width="{art_w + 16:.1f}" height="{art_h:.1f}"/></clipPath>
<linearGradient id="scan" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="{accent}" stop-opacity="0"/><stop offset="0.5" stop-color="{accent}" stop-opacity="0.16"/><stop offset="1" stop-color="{accent}" stop-opacity="0"/></linearGradient>
{clips}
</defs>
<g clip-path="url(#win)">
<rect width="{W}" height="{height}" fill="{BG}"/>
<rect width="{W}" height="{BAR_H}" fill="{PANEL}"/>
<line x1="0" y1="{BAR_H}" x2="{W}" y2="{BAR_H}" stroke="{BORDER}"/>
<circle cx="24" cy="{BAR_H / 2}" r="6" fill="#ff5f57"/><circle cx="44" cy="{BAR_H / 2}" r="6" fill="#febc2e"/><circle cx="64" cy="{BAR_H / 2}" r="6" fill="#28c840"/>
<text x="{W / 2}" y="{BAR_H / 2 + 4.5}" text-anchor="middle" style="font-size:13px;fill:{MUTED}">{esc(title)}: ~</text>

<g class="art">{art_lines(art, colors, pal, art_x, art_top)}</g>
<g clip-path="url(#artclip)"><rect x="{art_x - 8:.1f}" y="{art_top - 70:.1f}" width="{art_w + 16:.1f}" height="70" fill="url(#scan)">
<animate attributeName="y" values="{art_top - 70:.1f};{art_top + art_h:.1f};{art_top + art_h:.1f}" keyTimes="0;0.55;1" dur="6s" repeatCount="indefinite"/></rect></g>

<g class="p">
<path d="M{px + 20} {p1 - 5.5:.1f} H{px} V{p2 - 5.5:.1f} h14" stroke="{line_col}" stroke-width="1.6" fill="none"/>
<text x="{px + 26}" y="{p1:.1f}" fill="{accent}">({esc(title)})-[~]</text>
<text x="{px + 20}" y="{p2:.1f}" fill="{BLUE}" font-weight="700">$</text>
</g>
{typed}
<rect x="{text_x:.1f}" y="{p2 - PROMPT_FS * 0.82:.1f}" width="{pcw:.1f}" height="{PROMPT_FS * 1.05:.1f}" fill="{accent}">
{K.animate("x", cursor, total, base=text_x)}
<animate attributeName="opacity" values="1;0" dur="1s" calcMode="discrete" repeatCount="indefinite"/></rect>

<text x="{RIGHT_X}" y="{title_y:.1f}" style="font-size:{TITLE_FS}px;font-weight:700"><tspan fill="{accent}">{esc(user)}</tspan><tspan fill="{TEXT}">@</tspan><tspan fill="{accent}">{esc(host)}</tspan></text>
<line x1="{RIGHT_X}" y1="{title_y + 12:.1f}" x2="{RIGHT_X + title_w:.1f}" y2="{title_y + 12:.1f}" stroke="{accent}" stroke-width="2" stroke-linecap="round"/>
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
