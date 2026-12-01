"""
Cards de estatísticas gerados a partir de assets/data.json:
  assets/stats.svg     -> Total de contribuições / sequência atual / maior sequência
  assets/activity.svg  -> Gráfico de contribuições dos últimos 31 dias
"""
from __future__ import annotations

from datetime import date, timedelta

import svgkit as K
from svgkit import BG, PANEL, BORDER, TEXT, MUTED, FAINT, esc, mix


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
def count_up(x: float, y: float, value: int, cls: str, start_ms: int = 250, dur_ms: int = 1300) -> str:
    if value <= 0:
        return f'<text x="{x:.0f}" y="{y:.0f}" class="{cls}">{value}</text>'
    steps = min(value, 22)
    vals, last = [], None
    for k in range(steps + 1):
        t = k / steps
        v = round(value * (1 - (1 - t) ** 3))          # desacelera no fim
        if v != last:
            vals.append((start_ms + int(dur_ms * t), v))
            last = v
    out = [f'<text x="{x:.0f}" y="{y:.0f}" class="{cls}" visibility="visible">0'
           f'<set attributeName="visibility" to="hidden" begin="{vals[0][0]}ms"/></text>']
    for i, (t, v) in enumerate(vals):
        end = f' dur="{vals[i + 1][0] - t}ms"' if i + 1 < len(vals) else ""
        out.append(f'<text x="{x:.0f}" y="{y:.0f}" class="{cls}" visibility="hidden">{v:,}'
                   f'<set attributeName="visibility" to="visible" begin="{t}ms"{end}/></text>')
    return "".join(out)


# ---------------------------------------------------------------------------
#  Cartão de sequências em vidro
# ---------------------------------------------------------------------------
def stats_svg(cfg: dict, data: dict) -> str:
    from glass import BLOOM_FILTER, liquid_rim
    accent = cfg.get("cor_destaque", "#7fd1c7")
    s = streaks(data)
    W, H = 820, 316
    px, py, pw, ph, pr = 40, 42, 740, 212, 22
    col = pw / 3
    cx = [px + col * (i + 0.5) for i in range(3)]
    ring_r, ring_y = 40, py + 84
    if s:
        today = s["last"]
        nums = (s["total"], s["current"], s["longest"])
        ranges = (f'{fmt_date(s["first"])} - Present', fmt_range(s["current_range"], today),
                  fmt_range(s["longest_range"], today))
    else:
        nums, ranges = (0, 0, 0), ("", "", "")
    labels = ("Total Contributions", "Current Streak", "Longest Streak")

    # anel com uma abertura no topo para a chama
    import math
    gap = math.radians(34)
    a0, a1 = -math.pi / 2 + gap / 2, 1.5 * math.pi - gap / 2
    p0 = (cx[1] + ring_r * math.cos(a0), ring_y + ring_r * math.sin(a0))
    p1 = (cx[1] + ring_r * math.cos(a1), ring_y + ring_r * math.sin(a1))
    arc = f"M{p0[0]:.1f} {p0[1]:.1f} A{ring_r} {ring_r} 0 1 1 {p1[0]:.1f} {p1[1]:.1f}"
    fdefs, fbody = flame(cx[1], ring_y - ring_r + 8, 31)
    rim_defs, rim = liquid_rim("st", px, py, pw, ph, pr, lap=12, spot_r=46, iridescent=0.22)

    spheres = """<g id="sph">
<g><animateTransform attributeName="transform" type="translate" values="0 0;6 -5;-4 3;0 0" dur="16s" repeatCount="indefinite"/>
<circle cx="100" cy="238" r="72" fill="url(#ball)"/></g>
<g><animateTransform attributeName="transform" type="translate" values="0 0;-5 4;3 -3;0 0" dur="13s" repeatCount="indefinite"/>
<circle cx="752" cy="70" r="50" fill="url(#ball)"/></g>
<g><animateTransform attributeName="transform" type="translate" values="0 0;4 3;-3 -2;0 0" dur="11s" repeatCount="indefinite"/>
<circle cx="338" cy="36" r="28" fill="url(#ball)"/></g></g>"""
    box = f'x="{px}" y="{py}" width="{pw}" height="{ph}" rx="{pr}"'

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="st">
<title id="st">GitHub streak: {nums[0]} total contributions, current streak {nums[1]}, longest streak {nums[2]}</title>
<defs>
<style>
text{{font-family:{K.SANS_STACK};text-anchor:middle;}}
.n{{font-size:31px;font-weight:700;fill:{TEXT};}}
.l{{font-size:14px;fill:#a9b1bb;animation:fade 1s ease-out .4s both;}}
.r{{font-size:12px;fill:#6e7781;animation:fade 1s ease-out .7s both;}}
@keyframes fade{{from{{opacity:0}}to{{opacity:1}}}}
@keyframes ring{{from{{stroke-dashoffset:100}}to{{stroke-dashoffset:0}}}}
.ring{{stroke-dasharray:100;animation:ring 1.6s cubic-bezier(.2,.7,.2,1) both;}}
@keyframes sweep{{0%,55%{{transform:translateX(-420px)}}100%{{transform:translateX(980px)}}}}
.sweep{{animation:sweep 7s ease-in-out infinite;}}
</style>
{BLOOM_FILTER}
<radialGradient id="ball" cx="0.36" cy="0.3" r="0.75"><stop offset="0" stop-color="#9b918a"/><stop offset="0.22" stop-color="#5d554f"/><stop offset="0.6" stop-color="#26221f"/><stop offset="1" stop-color="#0b0a09"/></radialGradient>
<filter id="frost" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="13"/></filter>
<filter id="pshadow" x="-10%" y="-20%" width="120%" height="150%"><feDropShadow dx="0" dy="10" stdDeviation="12" flood-color="#000" flood-opacity="0.55"/></filter>
<clipPath id="pclip"><rect {box}/></clipPath>
<linearGradient id="tint" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2a2d33" stop-opacity="0.80"/><stop offset="1" stop-color="#0c0d10" stop-opacity="0.88"/></linearGradient>
<linearGradient id="pborder" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.42"/><stop offset="0.4" stop-color="#fff" stop-opacity="0.08"/><stop offset="1" stop-color="#fff" stop-opacity="0.18"/></linearGradient>
<linearGradient id="sheen" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="0.5" stop-color="#fff" stop-opacity="0.07"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
{spheres}
{fdefs}
{rim_defs}
</defs>
<use href="#sph"/>
<rect {box} fill="#0d0e11" fill-opacity="0.55" filter="url(#pshadow)"/>
<g clip-path="url(#pclip)">
<use href="#sph" filter="url(#frost)" opacity="0.75"/>
<rect {box} fill="url(#tint)"/>
<rect x="{px}" y="{py}" width="260" height="{ph}" fill="url(#sheen)" class="sweep" transform="skewX(-18)"/>
</g>
<rect x="{px + 0.6}" y="{py + 0.6}" width="{pw - 1.2}" height="{ph - 1.2}" rx="{pr - 0.6}" fill="none" stroke="url(#pborder)" stroke-width="1.2"/>
{rim}
<line x1="{px + col:.0f}" y1="{py + 40}" x2="{px + col:.0f}" y2="{py + ph - 40}" stroke="#fff" stroke-opacity="0.08"/>
<line x1="{px + 2 * col:.0f}" y1="{py + 40}" x2="{px + 2 * col:.0f}" y2="{py + ph - 40}" stroke="#fff" stroke-opacity="0.08"/>

{count_up(cx[0], ring_y + 11, nums[0], "n")}
<text x="{cx[0]:.0f}" y="{ring_y + 66}" class="l">{labels[0]}</text>
<text x="{cx[0]:.0f}" y="{ring_y + 88}" class="r">{esc(ranges[0])}</text>

<path d="{arc}" fill="none" stroke="{accent}" stroke-opacity="0.18" stroke-width="5" stroke-linecap="round"/>
<path d="{arc}" pathLength="100" fill="none" stroke="{accent}" stroke-width="5" stroke-linecap="round" class="ring"/>
{fbody}
{count_up(cx[1], ring_y + 11, nums[1], "n", 450, 900)}
<text x="{cx[1]:.0f}" y="{ring_y + 66}" class="l" style="fill:{accent};font-weight:700">{labels[1]}</text>
<text x="{cx[1]:.0f}" y="{ring_y + 88}" class="r">{esc(ranges[1])}</text>

{count_up(cx[2], ring_y + 11, nums[2], "n", 600, 900)}
<text x="{cx[2]:.0f}" y="{ring_y + 66}" class="l">{labels[2]}</text>
<text x="{cx[2]:.0f}" y="{ring_y + 88}" class="r">{esc(ranges[2])}</text>
</svg>
"""


def _nice_max(v: int) -> int:
    for step in (4, 8, 12, 20, 40, 60, 100, 200, 400, 1000):
        if v <= step:
            return step
    return ((v // 1000) + 1) * 1000


def _smooth(points) -> str:
    """Curva suave (Catmull-Rom -> Bézier) que não passa abaixo do eixo."""
    if len(points) < 2:
        return ""
    d = f"M{points[0][0]:.1f} {points[0][1]:.1f}"
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1, p2 = points[i], points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        ymax = max(p1[1], p2[1])
        c1 = (c1[0], min(c1[1], ymax))
        c2 = (c2[0], min(c2[1], ymax))
        d += f" C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}"
    return d


def activity_svg(cfg: dict, data: dict) -> str:
    accent = cfg.get("cor_destaque", "#7fd1c7")
    user = cfg.get("usuario", "user")
    W, H = 1000, 340
    L, R, T, B = 74, 30, 64, 56
    days = _days(data)[-31:]
    if not days:
        today = date.today()
        days = [(today - timedelta(days=30 - i), 0) for i in range(31)]
    counts = [c for _, c in days]
    top = _nice_max(max(counts + [1]))
    pw, ph = W - L - R, H - T - B
    xs = [L + pw * i / (len(days) - 1) for i in range(len(days))]
    ys = [T + ph * (1 - c / top) for c in counts]
    pts = list(zip(xs, ys))
    line = _smooth(pts)
    area = f"{line} L{xs[-1]:.1f} {T + ph:.1f} L{xs[0]:.1f} {T + ph:.1f} Z"

    grid, ylabels = [], []
    for k in range(5):
        v = top * k / 4
        y = T + ph * (1 - k / 4)
        grid.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W - R}" y2="{y:.1f}" stroke="{BORDER}" '
                    f'stroke-dasharray="{"0" if k == 0 else "3 5"}"/>')
        ylabels.append(f'<text x="{L - 12}" y="{y + 4:.1f}" class="ax" text-anchor="end">{v:g}</text>')
    xlabels = "".join(f'<text x="{x:.1f}" y="{T + ph + 20}" class="ax" text-anchor="middle">{d.day}</text>'
                      for i, ((d, _), x) in enumerate(zip(days, xs)) if i % 2 == 0 or i == len(days) - 1)
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{3.2 if c else 2}" fill="{accent if c else FAINT}"/>'
                   for (x, y), c in zip(pts, counts))
    period = f"{fmt_date(days[0][0])} - {fmt_date(days[-1][0])}"
    total = sum(counts)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="ag">
<title id="ag">{esc(user)}'s contribution graph: {total} contributions from {esc(period)}</title>
<defs><style>
text{{font-family:{K.SANS_STACK};}}
.ax{{font-size:12px;fill:{MUTED};}}
.ttl{{font-size:16px;font-weight:700;fill:{TEXT};}}
.sub{{font-size:12px;fill:{MUTED};}}
@keyframes draw{{from{{stroke-dashoffset:3000}}to{{stroke-dashoffset:0}}}}
.ln{{stroke-dasharray:3000;animation:draw 2.2s ease-out both;}}
@keyframes fade{{from{{opacity:0}}to{{opacity:1}}}}
.fd{{animation:fade 1.4s ease-out .6s both;}}
</style>
<linearGradient id="ar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{accent}" stop-opacity="0.35"/><stop offset="1" stop-color="{accent}" stop-opacity="0"/></linearGradient>
</defs>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="12" fill="{PANEL}" stroke="{BORDER}"/>
<text x="{W / 2}" y="32" class="ttl" text-anchor="middle">{esc(user)}'s Contribution Graph</text>
<text x="{W / 2}" y="50" class="sub" text-anchor="middle">{esc(period)} · {total} contributions</text>
{"".join(grid)}{"".join(ylabels)}{xlabels}
<text x="{W / 2}" y="{H - 12}" class="ax" text-anchor="middle">Days</text>
<text transform="translate(22 {T + ph / 2:.0f}) rotate(-90)" class="ax" text-anchor="middle">Contributions</text>
<path d="{area}" fill="url(#ar)" class="fd"/>
<path d="{line}" fill="none" stroke="{accent}" stroke-width="2.5" stroke-linejoin="round" class="ln"/>
<g class="fd">{dots}</g>
</svg>
"""


def generate(cfg: dict, data: dict) -> None:
    K.write("stats.svg", stats_svg(cfg, data))
    K.write("activity.svg", activity_svg(cfg, data))
