"""Linha de código que digita sozinha, abaixo do "Hi" (assets/typing.svg)."""
from __future__ import annotations

import re

import svgkit as K
from svgkit import PANEL, BORDER, TEXT, MUTED, esc

W, H = 640, 58
FS = 20
KEYWORDS = {"while", "for", "if", "else", "return", "int", "auto", "void", "const",
            "std", "git", "commit", "include", "true", "false"}
TOKEN = re.compile(r'"[^"]*"|-{1,2}\w+|[A-Za-z_]\w*|::|<<|>>|\s+|.')


def highlight(code: str, accent: str, string_col: str) -> str:
    out = []
    tokens = TOKEN.findall(code)
    for i, tok in enumerate(tokens):
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if tok.startswith('"'):
            col = string_col
        elif tok in KEYWORDS:
            col = accent
        elif re.match(r"[A-Za-z_]\w*$", tok) and nxt == "(":
            col = "#d2a8ff"
        elif re.match(r"[A-Za-z_]\w*$", tok):
            col = TEXT
        elif tok.strip() == "":
            out.append(esc(tok))
            continue
        else:
            col = MUTED
        out.append(f'<tspan fill="{col}">{esc(tok)}</tspan>')
    return "".join(out)


def build(cfg: dict) -> str:
    accent = cfg.get("cor_destaque", "#7fd1c7")
    string_col = cfg.get("cor_segunda", "#f47174")
    lines = cfg.get("cabecalho", {}).get("codigo") or ['std::cout << "Hello, World!";']
    cw = FS * K.CHAR
    base_y = H / 2 + FS * 0.36

    per_phrase, _, total = K.typing_timeline([len(s) for s in lines], cw, type_ms=75, hold_ms=2200)
    starts = [(W - len(s) * cw) / 2 for s in lines]

    # cursor: acompanha o texto e pula para o início da próxima frase quando ela começa
    cursor = []
    for i, frames in enumerate(per_phrase):
        nxt = starts[(i + 1) % len(lines)]
        for j, (t, w) in enumerate(frames):
            if i > 0 and j == 0:
                continue
            last = j == len(frames) - 1
            cursor.append((t, nxt if last else starts[i] + w))

    clips, texts = [], []
    for i, (code, frames) in enumerate(zip(lines, per_phrase)):
        clips.append(f'<clipPath id="k{i}"><rect x="{starts[i]:.1f}" y="0" width="0" height="{H}">'
                     f'{K.animate("width", frames, total)}</rect></clipPath>')
        texts.append(f'<text x="{starts[i]:.1f}" y="{base_y:.1f}" clip-path="url(#k{i})" xml:space="preserve">'
                     f'{highlight(code, accent, string_col)}</text>')

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="tt">
<title id="tt">{esc(lines[0])}</title>
<defs><style>{K.font_faces((400,))}
text{{font-family:{K.FONT_STACK};font-size:{FS}px;white-space:pre;}}</style>
{"".join(clips)}</defs>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="12" fill="{PANEL}" stroke="{BORDER}"/>
{"".join(texts)}
<rect x="{starts[0]:.1f}" y="{base_y - FS * 0.8:.1f}" width="2.5" height="{FS * 1.05:.1f}" fill="{accent}">
{K.animate_track("x", cursor, total)}
<animate attributeName="opacity" values="1;0" dur="1s" calcMode="discrete" repeatCount="indefinite"/></rect>
</svg>
"""


def generate(cfg: dict) -> None:
    K.write("typing.svg", build(cfg))
