"""
Cálculos e peças das estatísticas (sequências, chama animada, números contando).
Os SVGs do dashboard (stats.svg e activity.svg) são montados em gen_dashboard.py.
"""
from __future__ import annotations

from datetime import date, timedelta

import svgkit as K


# ---------------------------------------------------------------------------
#  Cálculos
# ---------------------------------------------------------------------------
def _days(data: dict) -> list[tuple[date, int]]:
    return [(date.fromisoformat(d), c) for d, c in sorted((data.get("days") or {}).items())]


def streaks(data: dict) -> dict:
    days = _days(data)
    if not days:
        return {}
    total = sum(c for _, c in days)
    first = next((d for d, c in days if c > 0), days[0][0])

    best, best_range, run, run_start = 0, None, 0, None
    for d, c in days:
        if c > 0:
            run_start = d if run == 0 else run_start
            run += 1
            if run > best:
                best, best_range = run, (run_start, d)
        else:
            run = 0

    # sequência atual: termina hoje, ou ontem se hoje ainda não teve contribuição
    idx = len(days) - 1
    if days[idx][1] == 0:
        idx -= 1
    cur, cur_end = 0, days[idx][0] if idx >= 0 else days[-1][0]
    while idx >= 0 and days[idx][1] > 0:
        cur += 1
        idx -= 1
    cur_start = cur_end - timedelta(days=max(cur - 1, 0))

    return {"total": total, "first": first, "last": days[-1][0],
            "current": cur, "current_range": (cur_start, cur_end) if cur else None,
            "longest": best, "longest_range": best_range}


def fmt_date(d: date, with_year=True) -> str:
    s = f"{d.strftime('%b')} {d.day}"
    return f"{s}, {d.year}" if with_year else s


def fmt_range(r, today: date) -> str:
    if not r:
        return "—"
    a, b = r
    same_year = a.year == b.year == today.year
    if a == b:
        return fmt_date(a, not same_year)
    return f"{fmt_date(a, not same_year)} - {fmt_date(b, not same_year)}"


# ---------------------------------------------------------------------------
#  Card de sequências
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
#  Chama animada (formas que se transformam umas nas outras, em 3 camadas)
# ---------------------------------------------------------------------------
def _flame_path(h: float, w: float, tip: float, bl: float, br: float) -> str:
    """Gota de fogo com a base em (0,0). Sempre os mesmos comandos, para poder animar."""
    return (f"M0 0 C{-w * 0.62:.2f} 0 {-w * (0.7 + bl):.2f} {-h * 0.32:.2f} {-w * 0.38:.2f} {-h * 0.56:.2f} "
            f"C{-w * 0.2:.2f} {-h * 0.72:.2f} {tip * 0.4:.2f} {-h * 0.8:.2f} {tip:.2f} {-h:.2f} "
            f"C{tip * 0.5 + w * 0.16:.2f} {-h * 0.78:.2f} {w * (0.52 + br):.2f} {-h * 0.6:.2f} {w * 0.42:.2f} {-h * 0.36:.2f} "
            f"C{w * 0.66:.2f} {-h * 0.12:.2f} {w * 0.6:.2f} 0 0 0 Z")


def _flame_layer(h, w, seed, dur, fill) -> str:
    import random
    rnd = random.Random(seed)
    shapes = [_flame_path(h * rnd.uniform(0.9, 1.08), w * rnd.uniform(0.94, 1.06),
                          rnd.uniform(-w * 0.3, w * 0.3), rnd.uniform(-0.08, 0.1), rnd.uniform(-0.08, 0.1))
              for _ in range(5)]
    shapes.append(shapes[0])
    n = len(shapes) - 1
    key_times = ";".join(f"{k / n:.3f}" for k in range(n + 1))
    splines = ";".join(["0.45 0 0.55 1"] * n)
    return (f'<path d="{shapes[0]}" fill="{fill}"><animate attributeName="d" values="{";".join(shapes)}" '
            f'keyTimes="{key_times}" calcMode="spline" keySplines="{splines}" dur="{dur}s" '
            f'repeatCount="indefinite"/></path>')


def flame(x: float, y: float, size: float = 26) -> tuple[str, str]:
    defs = """<linearGradient id="fo" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#ff3b2f"/><stop offset="0.6" stop-color="#ff6a2b"/><stop offset="1" stop-color="#ffa03a" stop-opacity="0.85"/></linearGradient>
<linearGradient id="fm" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#ff8a2a"/><stop offset="1" stop-color="#ffd166"/></linearGradient>
<linearGradient id="fc" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#ffe7a3"/><stop offset="1" stop-color="#fffaf0"/></linearGradient>
<radialGradient id="fg"><stop offset="0" stop-color="#ff7a2f" stop-opacity="0.55"/><stop offset="1" stop-color="#ff7a2f" stop-opacity="0"/></radialGradient>
<filter id="fsoft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="0.6"/></filter>"""
    embers = "".join(
        f'<circle cx="{dx}" cy="{-size * 0.7:.1f}" r="{r}" fill="#ffc067">'
        f'<animate attributeName="cy" values="{-size * 0.7:.1f};{-size * 1.6:.1f}" dur="{d}s" begin="{b}s" repeatCount="indefinite"/>'
        f'<animate attributeName="cx" values="{dx};{dx + dd}" dur="{d}s" begin="{b}s" repeatCount="indefinite"/>'
        f'<animate attributeName="opacity" values="0;1;0" dur="{d}s" begin="{b}s" repeatCount="indefinite"/></circle>'
        for dx, dd, r, d, b in ((-2, -3, 0.9, 1.7, 0), (3, 2, 1.1, 2.1, -0.8), (0, 1, 0.8, 1.5, -1.3)))
    body = f"""<g transform="translate({x:.1f} {y:.1f})">
<ellipse cx="0" cy="{-size * 0.42:.1f}" rx="{size * 0.75:.1f}" ry="{size * 0.85:.1f}" fill="url(#fg)">
<animate attributeName="opacity" values="0.75;1;0.8;0.95;0.75" dur="1.9s" repeatCount="indefinite"/></ellipse>
<g filter="url(#fsoft)">
<g><animateTransform attributeName="transform" type="scale" values="1 1;1.04 0.96;0.97 1.05;1 1" dur="1.3s" repeatCount="indefinite"/>
{_flame_layer(size, size * 0.62, 1, 1.15, "url(#fo)")}
{_flame_layer(size * 0.72, size * 0.46, 2, 0.95, "url(#fm)")}
{_flame_layer(size * 0.42, size * 0.28, 3, 0.75, "url(#fc)")}</g></g>
{embers}
</g>"""
    return defs, body


# ---------------------------------------------------------------------------
#  Números que "sobem" contando (como no vídeo de referência)
# ---------------------------------------------------------------------------
def count_up(x: float, y: float, value: int, cls: str, start_ms: int = 250, dur_ms: int = 1300,
             anchor: str | None = None) -> str:
    anc = f' text-anchor="{anchor}"' if anchor else ""
    if value <= 0:
        return f'<text x="{x:.0f}" y="{y:.0f}" class="{cls}"{anc}>{value}</text>'
    steps = max(1, min(value, round(dur_ms * 60 / 1000)))   # até 60 atualizações por segundo
    vals, last = [], None
    for k in range(steps + 1):
        t = k / steps
        v = round(value * (1 - (1 - t) ** 3))          # desacelera no fim
        if v != last:
            vals.append((start_ms + int(dur_ms * t), v))
            last = v
    out = [f'<text x="{x:.0f}" y="{y:.0f}" class="{cls}"{anc} visibility="visible">0'
           f'<set attributeName="visibility" to="hidden" begin="{vals[0][0]}ms"/></text>']
    for i, (t, v) in enumerate(vals):
        end = f' dur="{vals[i + 1][0] - t}ms"' if i + 1 < len(vals) else ""
        out.append(f'<text x="{x:.0f}" y="{y:.0f}" class="{cls}"{anc} visibility="hidden">{v:,}'
                   f'<set attributeName="visibility" to="visible" begin="{t}ms"{end}/></text>')
    return "".join(out)


def still_version(svg: str) -> str:
    """Versão parada (para quem ativou "reduzir movimento"): sem animações SMIL
    e já mostrando o estado final."""
    import re
    svg = re.sub(r"<(animate|animateTransform|animateMotion|set)\b[^>]*/>", "", svg)
    return svg.replace(".still{display:none}", ".motion{display:none}")


def generate(cfg: dict, data: dict) -> None:
    import gen_dashboard as D
    section = D.section_svg(cfg, data)
    K.write("stats.svg", section)
    K.write("stats-still.svg", still_version(section))
    for old in ("activity.svg", "activity-still.svg"):       # agora fazem parte de stats.svg
        (K.ASSETS / old).unlink(missing_ok=True)
