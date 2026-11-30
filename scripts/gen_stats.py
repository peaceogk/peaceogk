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
FLAME = ("M0 -9 C2.5 -5.5 6 -3.5 6 1.5 C6 6 3.2 9 0 9 C-3.2 9 -6 6 -6 1.8 "
         "C-6 -1.2 -4.2 -3 -2.6 -4.5 C-2.4 -2 -1.4 -0.6 0 0 C0.4 -3.5 -0.6 -6.5 0 -9 Z")


def stats_svg(cfg: dict, data: dict) -> str:
    accent = cfg.get("cor_destaque", "#7fd1c7")
    second = cfg.get("cor_segunda", "#f47174")
    s = streaks(data)
    W, H = 780, 210
    col = W / 3
    if not s:
        nums = ("—", "—", "—")
        ranges = ("", "", "")
    else:
        today = s["last"]
        nums = (f'{s["total"]:,}', str(s["current"]), str(s["longest"]))
        ranges = (f'{fmt_date(s["first"])} - Present',
                  fmt_range(s["current_range"], today),
                  fmt_range(s["longest_range"], today))
    labels = ("Total Contributions", "Current Streak", "Longest Streak")
    cx = [col * (i + 0.5) for i in range(3)]
    ring_r = 42
    ring_y = 88

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="st">
<title id="st">GitHub streak: {esc(nums[0])} total contributions, current streak {esc(nums[1])}, longest streak {esc(nums[2])}</title>
<defs><style>
text{{font-family:{K.SANS_STACK};text-anchor:middle;}}
.n{{font-size:30px;font-weight:700;fill:{TEXT};}}
.l{{font-size:14px;fill:{MUTED};}}
.r{{font-size:12px;fill:{FAINT};}}
@keyframes ring{{from{{stroke-dashoffset:{2 * 3.1416 * ring_r:.1f}}}to{{stroke-dashoffset:0}}}}
.ring{{stroke-dasharray:{2 * 3.1416 * ring_r:.1f};animation:ring 1.2s ease-out both;}}
</style></defs>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="12" fill="{PANEL}" stroke="{BORDER}"/>
<line x1="{col:.0f}" y1="38" x2="{col:.0f}" y2="{H - 38}" stroke="{BORDER}"/>
<line x1="{2 * col:.0f}" y1="38" x2="{2 * col:.0f}" y2="{H - 38}" stroke="{BORDER}"/>

<g><text x="{cx[0]:.0f}" y="{ring_y + 10}" class="n">{esc(nums[0])}</text>
<text x="{cx[0]:.0f}" y="{ring_y + 62}" class="l">{labels[0]}</text>
<text x="{cx[0]:.0f}" y="{ring_y + 84}" class="r">{esc(ranges[0])}</text></g>

<g>
<circle cx="{cx[1]:.0f}" cy="{ring_y}" r="{ring_r}" fill="none" stroke="{mix(accent, PANEL, 0.75)}" stroke-width="5"/>
<circle cx="{cx[1]:.0f}" cy="{ring_y}" r="{ring_r}" fill="none" stroke="{accent}" stroke-width="5" stroke-linecap="round" class="ring" transform="rotate(-90 {cx[1]:.0f} {ring_y})"/>
<rect x="{cx[1] - 11:.0f}" y="{ring_y - ring_r - 12}" width="22" height="24" fill="{PANEL}"/>
<path d="{FLAME}" fill="{second}" transform="translate({cx[1]:.0f} {ring_y - ring_r})"/>
<text x="{cx[1]:.0f}" y="{ring_y + 10}" class="n">{esc(nums[1])}</text>
<text x="{cx[1]:.0f}" y="{ring_y + 62}" class="l" style="fill:{accent};font-weight:700">{labels[1]}</text>
<text x="{cx[1]:.0f}" y="{ring_y + 84}" class="r">{esc(ranges[1])}</text></g>

<g><text x="{cx[2]:.0f}" y="{ring_y + 10}" class="n">{esc(nums[2])}</text>
<text x="{cx[2]:.0f}" y="{ring_y + 62}" class="l">{labels[2]}</text>
<text x="{cx[2]:.0f}" y="{ring_y + 84}" class="r">{esc(ranges[2])}</text></g>
</svg>
"""


# ---------------------------------------------------------------------------
#  Gráfico de atividade (31 dias)
# ---------------------------------------------------------------------------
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
