"""Peças compartilhadas pelos geradores de SVG do perfil."""
from __future__ import annotations

import base64
import tomllib
from pathlib import Path
from xml.sax.saxutils import escape as _escape

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONT_DIR = ASSETS / "fonts"
CONFIG_FILE = ROOT / "perfil.toml"

# Tema escuro do GitHub
BG = "#0d1117"
PANEL = "#161b22"
BORDER = "#30363d"
TEXT = "#e6edf3"
MUTED = "#8b949e"
FAINT = "#484f58"
BLUE = "#58a6ff"

CHAR = 0.6  # largura de um caractere da JetBrains Mono, em "em"
FONT_STACK = "'JBM','JetBrains Mono',Consolas,'DejaVu Sans Mono',monospace"
SANS_STACK = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"


def load_config() -> dict:
    return tomllib.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def esc(text) -> str:
    return _escape(str(text), {'"': "&quot;"})


def mix(hex_a: str, hex_b: str, t: float) -> str:
    """Mistura duas cores hex (t=0 -> a, t=1 -> b)."""
    a = [int(hex_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(hex_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def font_faces(weights=(400, 700)) -> str:
    """@font-face com a JetBrains Mono embutida (aparece igual em qualquer PC)."""
    files = {400: "JetBrainsMono-Regular.woff2", 700: "JetBrainsMono-Bold.woff2"}
    css = []
    for weight in weights:
        path = FONT_DIR / files[weight]
        if path.exists():
            b64 = base64.b64encode(path.read_bytes()).decode()
            css.append(
                "@font-face{font-family:'JBM';font-weight:%d;"
                "src:url(data:font/woff2;base64,%s) format('woff2');}" % (weight, b64)
            )
    return "".join(css)


JAKARTA = "'PJS','Plus Jakarta Sans',-apple-system,'Segoe UI',Helvetica,Arial,sans-serif"


def jakarta_faces(weights=(300, 400, 500)) -> str:
    """@font-face com a Plus Jakarta Sans embutida (licença OFL, assets/fonts)."""
    names = {300: "Light", 400: "Regular", 500: "Medium"}
    css = []
    for weight in weights:
        path = FONT_DIR / f"PlusJakartaSans-{names[weight]}.woff2"
        if path.exists():
            b64 = base64.b64encode(path.read_bytes()).decode()
            css.append("@font-face{font-family:'PJS';font-weight:%d;"
                       "src:url(data:font/woff2;base64,%s) format('woff2');}" % (weight, b64))
    return "".join(css)


def write(name: str, svg: str) -> None:
    path = ASSETS / name
    path.write_text(svg, encoding="utf-8")
    print(f"· {path.relative_to(ROOT)} ({len(svg) // 1024} KB)")


# ---------------------------------------------------------------------------
#  Animação de digitação (SMIL, funciona no GitHub)
# ---------------------------------------------------------------------------
def typing_timeline(lengths: list[int], cw: float, type_ms=90, hold_ms=1800,
                    erase_ms=35, gap_ms=500):
    """Quadros (tempo_ms, largura_px) de cada frase + do cursor, e a duração total."""
    per_phrase, cursor, t = [], [(0, 0.0)], 0
    for n in lengths:
        frames = [(0, 0.0)]
        for k in range(1, n + 1):
            t += type_ms
            frames.append((t, k * cw))
        t += hold_ms
        for k in range(1, n + 1):
            t += erase_ms
            frames.append((t, (n - k) * cw))
        t += gap_ms
        per_phrase.append(frames)
        cursor.extend(frames[1:])
    return per_phrase, cursor, t


def animate(attr: str, frames, total: int, base: float = 0.0) -> str:
    frames = sorted(frames)
    key_times = ";".join(f"{ms / total:.6f}" for ms, _ in frames)
    values = ";".join(f"{base + v:.1f}" for _, v in frames)
    return (f'<animate attributeName="{attr}" dur="{total}ms" repeatCount="indefinite" '
            f'calcMode="discrete" keyTimes="{key_times}" values="{values}"/>')


def animate_track(attr: str, frames, total: int) -> str:
    """Igual ao animate(), mas com um valor base diferente por quadro (x do cursor)."""
    frames = sorted(frames)
    key_times = ";".join(f"{ms / total:.6f}" for ms, _ in frames)
    values = ";".join(f"{v:.1f}" for _, v in frames)
    return (f'<animate attributeName="{attr}" dur="{total}ms" repeatCount="indefinite" '
            f'calcMode="discrete" keyTimes="{key_times}" values="{values}"/>')
