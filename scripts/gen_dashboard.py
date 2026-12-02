"""
GitHub Stats no estilo dashboard (dados reais de assets/data.json):
  assets/stats.svg     -> 3 cards: total de contribuições, sequência atual, maior sequência
  assets/activity.svg  -> gráfico de área suave dos últimos N dias, com crosshair e tooltip

Uma imagem no README não roda JavaScript, então não existe "passar o mouse".
O crosshair e o tooltip passeiam sozinhos pelos dias reais. Tudo é SVG animado
(SMIL + CSS), e quem usa "reduzir movimento" no sistema vê a versão parada.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

import svgkit as K
from gen_stats import _days, count_up, fmt_date, fmt_range, streaks
from svgkit import esc

# paleta Matte Silver + Matte Black
MATTE = "#242424"
DARK_SILVER = "#555555"
MID_SILVER = "#8B8B8B"
LIGHT_SILVER = "#BDBDBD"
SOFT_WHITE = "#E3E3E3"
TEXT = SOFT_WHITE
LABEL = LIGHT_SILVER
SUB = MID_SILVER
GRID = "#ffffff"
EASE = (0.65, 0.0, 0.35, 1.0)          # cubic-bezier da construção do gráfico

REDUCED = """
.still{display:none}
@media (prefers-reduced-motion: reduce){.motion{display:none}.still{display:inline}*{animation:none!important}}"""


# ---------------------------------------------------------------------------
#  Superfície dos cards: vidro fosco escuro, contorno prata e dobra no canto
# ---------------------------------------------------------------------------
def card_defs(pfx: str = "c") -> str:
    return f"""<linearGradient id="{pfx}fill" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2c2c2c" stop-opacity="0.80"/><stop offset="0.55" stop-color="{MATTE}" stop-opacity="0.84"/><stop offset="1" stop-color="#1b1b1b" stop-opacity="0.88"/></linearGradient>
<linearGradient id="{pfx}band" x1="0" y1="1" x2="1" y2="0"><stop offset="0.30" stop-color="#fff" stop-opacity="0"/><stop offset="0.46" stop-color="#fff" stop-opacity="0.055"/><stop offset="0.52" stop-color="#fff" stop-opacity="0.02"/><stop offset="0.70" stop-color="#fff" stop-opacity="0"/></linearGradient>
<radialGradient id="{pfx}lift" cx="0.18" cy="0" r="0.85"><stop offset="0" stop-color="#fff" stop-opacity="0.07"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<linearGradient id="{pfx}edge" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{SOFT_WHITE}" stop-opacity="0.85"/><stop offset="0.35" stop-color="{LIGHT_SILVER}" stop-opacity="0.32"/><stop offset="0.7" stop-color="{LIGHT_SILVER}" stop-opacity="0.22"/><stop offset="1" stop-color="{SOFT_WHITE}" stop-opacity="0.6"/></linearGradient>
<linearGradient id="{pfx}flap" x1="1" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{DARK_SILVER}" stop-opacity="0.55"/><stop offset="0.55" stop-color="{MID_SILVER}" stop-opacity="0.45"/><stop offset="1" stop-color="{SOFT_WHITE}" stop-opacity="0.8"/></linearGradient>
<linearGradient id="{pfx}curl" x1="1" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.15"/><stop offset="0.6" stop-color="#fff" stop-opacity="0.95"/><stop offset="1" stop-color="#fff" stop-opacity="0.6"/></linearGradient>
<filter id="{pfx}shadow" x="-10%" y="-20%" width="120%" height="150%"><feDropShadow dx="0" dy="10" stdDeviation="12" flood-color="#000" flood-opacity="0.5"/></filter>
<filter id="{pfx}soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.4"/></filter>"""


def card(x, y, w, h, r, pfx: str = "c", fold: float = 30) -> str:
    """Peça de vidro fosco com a ponta superior direita dobrada (como uma película levantada)."""
    import math
    xr, yb = x + w, y + h
    ax, ay = xr - fold - 7, y                 # onde a dobra começa no topo
    bx, by = xr, y + fold + 7                 # onde termina na lateral
    c1, c2 = (xr - fold + 5, y), (xr, y + fold - 5)
    body = (f"M{x + r} {y} H{ax:.1f} C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {bx:.1f} {by:.1f} "
            f"V{yb - r} A{r} {r} 0 0 1 {xr - r} {yb} H{x + r} A{r} {r} 0 0 1 {x} {yb - r} "
            f"V{y + r} A{r} {r} 0 0 1 {x + r} {y} Z")
    # a película dobrada: presa na linha da dobra, com a ponta curvando para dentro
    nx, ny = -1 / math.sqrt(2), 1 / math.sqrt(2)          # para dentro do card
    dx, dy = 1 / math.sqrt(2), 1 / math.sqrt(2)           # ao longo da dobra
    mx, my = (ax + bx) / 2, (ay + by) / 2
    tx, ty = mx + nx * fold * 0.62 + dx * fold * 0.05, my + ny * fold * 0.62 + dy * fold * 0.05
    k = fold * 0.36
    flap = (f"M{ax:.1f} {ay:.1f} C{ax + nx * k * 0.6:.1f} {ay + ny * k * 0.9 + 2:.1f} "
            f"{tx - dx * k:.1f} {ty - dy * k:.1f} {tx:.1f} {ty:.1f} "
            f"C{tx + dx * k * 0.8:.1f} {ty + dy * k * 0.8:.1f} {bx + nx * k * 0.9 - 2:.1f} {by + ny * k * 0.6:.1f} {bx:.1f} {by:.1f} "
            f"C{c2[0]:.1f} {c2[1]:.1f} {c1[0]:.1f} {c1[1]:.1f} {ax:.1f} {ay:.1f} Z")
    curl = (f"M{ax + 1:.1f} {ay + 0.5:.1f} C{ax + nx * k * 0.6:.1f} {ay + ny * k * 0.9 + 2:.1f} "
            f"{tx - dx * k:.1f} {ty - dy * k:.1f} {tx:.1f} {ty:.1f} "
            f"C{tx + dx * k * 0.8:.1f} {ty + dy * k * 0.8:.1f} {bx + nx * k * 0.9 - 2:.1f} {by + ny * k * 0.6:.1f} {bx - 0.5:.1f} {by - 1:.1f}")
    clip_id = f"{pfx}clip{int(x)}_{int(y)}"
    return (f'<clipPath id="{clip_id}"><path d="{body}"/></clipPath>'
            f'<path d="{body}" fill="url(#{pfx}fill)" filter="url(#{pfx}shadow)"/>'
            f'<g clip-path="url(#{clip_id})"><rect x="{x}" y="{y}" width="{w:.1f}" height="{h}" fill="url(#{pfx}lift)"/>'
            f'<rect x="{x}" y="{y}" width="{w:.1f}" height="{h}" fill="url(#{pfx}band)"/>'
            f'<path d="{flap}" transform="translate(-2.5 3.5)" fill="#000" fill-opacity="0.55" filter="url(#{pfx}soft)"/></g>'
            f'<path d="{body}" fill="none" stroke="url(#{pfx}edge)" stroke-width="1.2"/>'
            f'<path d="{flap}" fill="url(#{pfx}flap)"/>'
            f'<path d="{curl}" fill="none" stroke="url(#{pfx}curl)" stroke-width="1.1" stroke-linecap="round"/>')


def running_total(x, y, events, ramp: float = 0.3, step: float = 0.04) -> str:
    """Total que soma as contribuições reais na hora em que a linha passa por cada dia.
    events = [(segundo, contribuições do dia), ...]. Cada dia entra somando em 'ramp' segundos;
    dias seguidos podem se sobrepor, então o valor é calculado numa linha do tempo única,
    que só anda para frente (um número visível por vez)."""
    if not events:
        return f'<text x="{x:.0f}" y="{y:.0f}" class="v">0</text>'

    def value(t):
        return round(sum(c * min(max((t - te) / ramp, 0.0), 1.0) for te, c in events))

    t_end = max(te for te, _ in events) + ramp
    marks, t, last = [(0.0, 0)], min(te for te, _ in events), 0
    while t <= t_end + step:
        v = value(t)
        if v != last:
            marks.append((round(t, 3), v))
            last = v
        t += step
    total = sum(c for _, c in events)
    if marks[-1][1] != total:
        marks.append((round(t_end + step, 3), total))

    out = []
    for i, (t, v) in enumerate(marks):
        nxt = marks[i + 1][0] if i + 1 < len(marks) else None
        if i == 0:
            hide = f'<set attributeName="visibility" to="hidden" begin="{nxt * 1000:.0f}ms"/>' if nxt else ""
            out.append(f'<text x="{x:.0f}" y="{y:.0f}" class="v" visibility="visible">{v:,}{hide}</text>')
            continue
        dur = f' dur="{(nxt - t) * 1000:.0f}ms"' if nxt is not None else ""
        out.append(f'<text x="{x:.0f}" y="{y:.0f}" class="v" visibility="hidden">{v:,}'
                   f'<set attributeName="visibility" to="visible" begin="{t * 1000:.0f}ms"{dur}/></text>')
    return "".join(out)


def still_value(x, y, value, cls) -> str:
    return f'<text x="{x:.0f}" y="{y:.0f}" class="{cls}">{value:,}</text>'


# ---------------------------------------------------------------------------
#  Cards de indicadores
# ---------------------------------------------------------------------------
def kpi_svg(cfg: dict, data: dict) -> str:
    s = streaks(data)
    W, H = 1000, 156
    gap, x0, y0, ch, r = 18, 10, 8, 128, 26
    cw = (W - 2 * x0 - 2 * gap) / 3
    if s:
        today = s["last"]
        items = [
            ("Total Contributions", s["total"], "", f'since {fmt_date(s["first"])}', "all time"),
            ("Current Streak", s["current"], "days" if s["current"] != 1 else "day",
             fmt_range(s["current_range"], today), "current"),
            ("Longest Streak", s["longest"], "days" if s["longest"] != 1 else "day",
             fmt_range(s["longest_range"], today), "best run"),
        ]
    else:
        items = [("Total Contributions", 0, "", "", "all time"), ("Current Streak", 0, "days", "", "current"),
                 ("Longest Streak", 0, "days", "", "best run")]

    parts = []
    for i, (label, value, unit, sub, badge) in enumerate(items):
        x = x0 + i * (cw + gap)
        tx, vy = x + 26, y0 + 86
        parts.append(card(x, y0, cw, ch, r, fold=30))
        parts.append(f'<text x="{tx:.0f}" y="{y0 + 38}" class="lb">{label}</text>')
        if badge:
            parts.append(f'<text x="{x + cw - 26:.0f}" y="{y0 + 112}" class="bd">{badge}</text>')
        start = 300 + i * 150
        parts.append(f'<g class="motion">{count_up(tx, vy, value, "v", start, 1200, anchor="start")}</g>')
        parts.append(f'<g class="still">{still_value(tx, vy, value, "v")}</g>')
        if unit:
            uw = len(f"{value:,}") * 34 * 0.6
            parts.append(f'<text x="{tx + uw + 8:.0f}" y="{vy}" class="un">{unit}</text>')
        parts.append(f'<text x="{tx:.0f}" y="{y0 + 112}" class="sb">{esc(sub)}</text>')

    title = "; ".join(f"{a}: {b} {c}".strip() for a, b, c, _, _ in items)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="kt">
<title id="kt">{esc(title)}</title>
<defs><style>{K.jakarta_faces()}
text{{font-family:{K.JAKARTA};}}
.lb{{font-size:15px;font-weight:300;fill:{LABEL};letter-spacing:0.1px;}}
.bd{{font-size:12.5px;font-weight:300;fill:{SUB};text-anchor:end;}}
.v{{font-size:34px;font-weight:500;fill:{TEXT};letter-spacing:-0.6px;}}
.un{{font-size:15px;font-weight:300;fill:{LABEL};}}
.sb{{font-size:13px;font-weight:400;fill:{SUB};}}{REDUCED}
</style>
{card_defs()}
</defs>
{"".join(parts)}
</svg>
"""


# ---------------------------------------------------------------------------
#  Curva monotônica (suave, sem "barriga" abaixo de zero ou acima dos picos)
# ---------------------------------------------------------------------------
def monotone_path(pts) -> tuple[str, list]:
    """Fritsch-Carlson: devolve o 'd' e a lista de segmentos Bézier (para medir)."""
    n = len(pts)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
    m = [d[0]] + [0.0] * (n - 2) + [d[-1]]
    for i in range(1, n - 1):
        m[i] = 0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0.0
        else:
            a, b = m[i] / d[i], m[i + 1] / d[i]
            s = a * a + b * b
            if s > 9:
                t = 3 / math.sqrt(s)
                m[i], m[i + 1] = t * a * d[i], t * b * d[i]
    segs, out = [], f"M{xs[0]:.1f} {ys[0]:.1f}"
    for i in range(n - 1):
        h = xs[i + 1] - xs[i]
        c1 = (xs[i] + h / 3, ys[i] + m[i] * h / 3)
        c2 = (xs[i + 1] - h / 3, ys[i + 1] - m[i + 1] * h / 3)
        segs.append(((xs[i], ys[i]), c1, c2, (xs[i + 1], ys[i + 1])))
        out += f" C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {xs[i + 1]:.1f} {ys[i + 1]:.1f}"
    return out, segs


def _bez(p0, p1, p2, p3, t):
    u = 1 - t
    return (u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
            u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1])


def sample_curve(segs, per_seg=24):
    """Pontos ao longo da curva com o comprimento acumulado (0..1)."""
    pts = [segs[0][0]]
    for s in segs:
        for k in range(1, per_seg + 1):
            pts.append(_bez(*s, k / per_seg))
    acc = [0.0]
    for a, b in zip(pts, pts[1:]):
        acc.append(acc[-1] + math.dist(a, b))
    total = acc[-1] or 1
    return pts, [v / total for v in acc]


def ease_time(progress: float) -> float:
    """Instante (0..1) em que a animação cubic-bezier EASE chega a 'progress'."""
    x1, y1, x2, y2 = EASE

    def bez(u, a, b):
        return 3 * (1 - u) ** 2 * u * a + 3 * (1 - u) * u * u * b + u ** 3

    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if bez(mid, y1, y2) < progress:
            lo = mid
        else:
            hi = mid
    return bez((lo + hi) / 2, x1, x2)


# ---------------------------------------------------------------------------
#  Gráfico de contribuições
# ---------------------------------------------------------------------------
def nice_axis(v: int) -> tuple[int, int]:
    for top, step in ((4, 1), (8, 2), (12, 3), (16, 4), (20, 5), (40, 10), (60, 15), (80, 20),
                      (100, 25), (200, 50), (400, 100), (1000, 250)):
        if v <= top:
            return top, step
    top = ((v // 500) + 1) * 500
    return top, top // 4


def chart_svg(cfg: dict, data: dict) -> str:
    accent = cfg.get("cor_destaque", "#7fd1c7")
    user = cfg.get("usuario", "user")
    ndays = int(cfg.get("grafico", {}).get("dias", 31))
    alldays = _days(data)
    if not alldays:
        today = date.today()
        alldays = [(today - timedelta(days=ndays - 1 - i), 0) for i in range(ndays)]
    days = alldays[-ndays:]
    prev = alldays[-2 * ndays:-ndays]
    counts = [c for _, c in days]
    total, prev_total = sum(counts), sum(c for _, c in prev)

    W, H = 1000, 456
    cx0, cy0, cw, chh, cr = 10, 8, 980, 436, 30
    L, R, T, B = 92, 950, 166, 370          # área do gráfico
    top, step = nice_axis(max(counts + [1]))
    n = len(days)
    xs = [L + (R - L) * i / (n - 1) for i in range(n)]
    ys = [B - (B - T) * c / top for c in counts]
    line, segs = monotone_path(list(zip(xs, ys)))
    area = f"{line} L{R:.1f} {B} L{L:.1f} {B} Z"
    curve_pts, curve_acc = sample_curve(segs)

    # --- construção: a ponta da linha ao longo do tempo (para sincronizar área e pontos)
    t0, dur = 0.35, 2.4
    samples = 48
    times, tip_x = [], []
    for k in range(samples + 1):
        prog = k / samples
        t = ease_time(prog)
        j = next(i for i, a in enumerate(curve_acc) if a >= prog - 1e-9)
        times.append(t)
        tip_x.append(curve_pts[j][0])
    kt = ";".join(f"{t:.4f}" for t in times)
    clip_w = ";".join(f"{x - L + 2:.1f}" for x in tip_x)
    motion_pts = ";".join(f"{k / samples:.4f}" for k in range(samples + 1))

    def arrive(x):                      # segundo em que a linha chega na coordenada x
        j = next(i for i, p in enumerate(curve_pts) if p[0] >= x - 0.01)
        return t0 + dur * ease_time(curve_acc[j])

    # --- grade, eixos e rótulos
    grid, ylab = [], []
    for v in range(0, top + 1, step):
        y = B - (B - T) * v / top
        grid.append(f'<line x1="{L}" y1="{y:.1f}" x2="{R}" y2="{y:.1f}" stroke="{GRID}" '
                    f'stroke-opacity="{0.10 if v == 0 else 0.045}" stroke-dasharray="{"0" if v == 0 else "3 6"}"/>')
        ylab.append(f'<text x="{L - 16}" y="{y + 4:.1f}" class="ax" text-anchor="end">{v}</text>')
    label_every = max(1, round(n / 7))
    xlab = "".join(f'<text x="{x:.1f}" y="{B + 30}" class="ax" text-anchor="middle">{fmt_date(d, False)}</text>'
                   for i, ((d, _), x) in enumerate(zip(days, xs)) if i % label_every == 0 or i == n - 1)

    # --- pontos dos dias com contribuição (aparecem quando a linha passa)
    peak_i = max(range(n), key=lambda i: (counts[i], i))
    dots, dots_still = [], []
    for i, c in enumerate(counts):
        if c <= 0:
            continue
        delay = arrive(xs[i])
        dots.append(f'<circle cx="{xs[i]:.1f}" cy="{ys[i]:.1f}" r="0" fill="{TEXT}">'
                    f'<animate attributeName="r" values="0;4.4;3.4" keyTimes="0;0.6;1" dur="0.5s" begin="{delay:.2f}s" fill="freeze"/></circle>')
        dots_still.append(f'<circle cx="{xs[i]:.1f}" cy="{ys[i]:.1f}" r="3.4" fill="{TEXT}"/>')
    peak_glow = ""
    if counts[peak_i] > 0:
        peak_glow = (f'<circle cx="{xs[peak_i]:.1f}" cy="{ys[peak_i]:.1f}" r="16" fill="url(#pk)" opacity="0">'
                     f'<animate attributeName="opacity" values="0;1;0.75" keyTimes="0;0.4;1" dur="1.2s" '
                     f'begin="{arrive(xs[peak_i]):.2f}s" fill="freeze"/></circle>')

    # --- crosshair automático: para nos dias com mais contribuições e em alguns dias espaçados
    nonzero = sorted((i for i in range(n) if counts[i] > 0), key=lambda i: -counts[i])[:3]
    spaced = [round(n * f) for f in (0.12, 0.38, 0.62)]
    stops = sorted(set(nonzero + [i for i in spaced if 0 <= i < n]))
    DWELL, GLIDE = 2.2, 0.9
    cyc = len(stops) * (DWELL + GLIDE)
    begin = t0 + dur + 0.4
    pos_t, pos_x, pos_y, splines = [], [], [], []
    t = 0.0
    for k, i in enumerate(stops):
        pos_t += [t, t + DWELL]
        pos_x += [xs[i], xs[i]]
        pos_y += [ys[i], ys[i]]
        splines += ["0 0 1 1", ".45 0 .25 1"]
        t += DWELL + GLIDE
    pos_t.append(cyc)
    pos_x.append(xs[stops[0]])
    pos_y.append(ys[stops[0]])
    kts = ";".join(f"{v / cyc:.4f}" for v in pos_t)
    spl = ";".join(splines)

    def tooltip(i):
        d, c = days[i]
        tw, th = 196, 60
        right = xs[i] + 16 + tw < R + 30
        bx = xs[i] + 16 if right else xs[i] - 16 - tw
        by = max(T - 34, min(ys[i] - th - 14, B - th - 8))
        word = "contribution" if c == 1 else "contributions"
        return (f'<g><rect x="{bx:.1f}" y="{by:.1f}" width="{tw}" height="{th}" rx="12" fill="{MATTE}" '
                f'fill-opacity="0.96" stroke="{LIGHT_SILVER}" stroke-opacity="0.35" filter="url(#tip)"/>'
                f'<text x="{bx + 14:.1f}" y="{by + 23:.1f}" class="tt1">{d.strftime("%a")}, {fmt_date(d, False)}</text>'
                f'<circle cx="{bx + 18:.1f}" cy="{by + 42:.1f}" r="4" fill="{TEXT}"/>'
                f'<text x="{bx + 30:.1f}" y="{by + 46.5:.1f}" class="tt2">{c:,} {word}</text></g>')

    def date_pill(i):
        d = days[i][0]
        label = fmt_date(d, False)
        pw = len(label) * 7.6 + 26
        return (f'<g><rect x="{xs[i] - pw / 2:.1f}" y="{B + 12}" width="{pw:.1f}" height="27" rx="13.5" '
                f'fill="{SOFT_WHITE}"/><text x="{xs[i]:.1f}" y="{B + 30}" class="pill" text-anchor="middle">{label}</text></g>')

    tips, pills = [], []
    for k, i in enumerate(stops):
        a = k * (DWELL + GLIDE) + 0.15
        b = a + DWELL - 0.3
        f = 0.22
        vals = "0;0;1;1;0;0"
        ktk = ";".join(f"{v / cyc:.4f}" for v in (0, a, a + f, b - f, b, cyc))
        tips.append(f'<g opacity="0"><animate attributeName="opacity" values="{vals}" keyTimes="{ktk}" '
                    f'dur="{cyc:.2f}s" begin="{begin:.2f}s" repeatCount="indefinite"/>{tooltip(i)}</g>')
        pills.append(f'<g opacity="0"><animate attributeName="opacity" values="{vals}" keyTimes="{ktk}" '
                     f'dur="{cyc:.2f}s" begin="{begin:.2f}s" repeatCount="indefinite"/>{date_pill(i)}</g>')

    xvals = ";".join(f"{v:.1f}" for v in pos_x)
    yvals = ";".join(f"{v:.1f}" for v in pos_y)
    xtrans = ";".join(f"{v:.1f} 0" for v in pos_x)
    cross = f"""<g opacity="0"><animate attributeName="opacity" from="0" to="1" begin="{begin:.2f}s" dur="0.5s" fill="freeze"/>
<line x1="0" y1="{T - 18}" x2="0" y2="{B + 10}" stroke="#fff" stroke-opacity="0.5" stroke-width="1.2">
<animateTransform attributeName="transform" type="translate" values="{xtrans}" keyTimes="{kts}" calcMode="spline" keySplines="{spl}" dur="{cyc:.2f}s" begin="{begin:.2f}s" repeatCount="indefinite"/></line>
<circle r="11" fill="url(#halo)" cx="{xs[stops[0]]:.1f}" cy="{ys[stops[0]]:.1f}">
<animate attributeName="cx" values="{xvals}" keyTimes="{kts}" calcMode="spline" keySplines="{spl}" dur="{cyc:.2f}s" begin="{begin:.2f}s" repeatCount="indefinite"/>
<animate attributeName="cy" values="{yvals}" keyTimes="{kts}" calcMode="spline" keySplines="{spl}" dur="{cyc:.2f}s" begin="{begin:.2f}s" repeatCount="indefinite"/></circle>
<circle r="5" fill="#f4f4f5" stroke="#111214" stroke-width="2.5" cx="{xs[stops[0]]:.1f}" cy="{ys[stops[0]]:.1f}">
<animate attributeName="cx" values="{xvals}" keyTimes="{kts}" calcMode="spline" keySplines="{spl}" dur="{cyc:.2f}s" begin="{begin:.2f}s" repeatCount="indefinite"/>
<animate attributeName="cy" values="{yvals}" keyTimes="{kts}" calcMode="spline" keySplines="{spl}" dur="{cyc:.2f}s" begin="{begin:.2f}s" repeatCount="indefinite"/></circle>
{"".join(pills)}{"".join(tips)}</g>"""

    sel = peak_i if counts[peak_i] > 0 else n - 1
    cross_still = (f'<line x1="{xs[sel]:.1f}" y1="{T - 18}" x2="{xs[sel]:.1f}" y2="{B + 10}" stroke="#fff" stroke-opacity="0.5"/>'
                   f'<circle r="5" cx="{xs[sel]:.1f}" cy="{ys[sel]:.1f}" fill="#f4f4f5" stroke="#111214" stroke-width="2.5"/>'
                   f'{date_pill(sel)}{tooltip(sel)}')

    ease_spline = " ".join(str(v) for v in EASE)
    draw_anim = (f'<animate attributeName="stroke-dashoffset" values="100;0" keyTimes="0;1" calcMode="spline" '
                 f'keySplines="{ease_spline}" dur="{dur}s" begin="{t0}s" fill="freeze"/>')

    # --- cabeçalho
    period = f"{fmt_date(days[0][0], days[0][0].year != days[-1][0].year)} – {fmt_date(days[-1][0])}"
    diff = total - prev_total
    sign = "+" if diff >= 0 else "−"
    badge_col = SOFT_WHITE if diff >= 0 else MID_SILVER
    badge = f"{sign}{abs(diff):,} vs previous {ndays} days"
    head_total_y = cy0 + 98

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="ct">
<title id="ct">{esc(user)}: {total} contributions from {esc(period)}</title>
<defs><style>{K.jakarta_faces()}
text{{font-family:{K.JAKARTA};}}
.lb{{font-size:15px;font-weight:300;fill:{LABEL};letter-spacing:0.1px;}}
.v{{font-size:34px;font-weight:500;fill:{TEXT};letter-spacing:-0.6px;}}
.sb{{font-size:13px;font-weight:300;fill:{SUB};}}
.ax{{font-size:12.5px;font-weight:400;fill:{SUB};}}
.tt1{{font-size:12.5px;font-weight:300;fill:{LABEL};}}
.tt2{{font-size:14.5px;font-weight:500;fill:{TEXT};}}
.pill{{font-size:12.5px;font-weight:500;fill:{MATTE};}}
{REDUCED}
</style>
{card_defs()}
<linearGradient id="ar" x1="0" y1="{T}" x2="0" y2="{B}" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#fff" stop-opacity="0.20"/><stop offset="0.6" stop-color="#fff" stop-opacity="0.05"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<linearGradient id="arfade" x1="{L}" y1="0" x2="{R}" y2="0" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#fff" stop-opacity="0.55"/><stop offset="0.06" stop-color="#fff"/><stop offset="0.94" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0.7"/></linearGradient>
<mask id="armask" maskUnits="userSpaceOnUse" x="{L}" y="{T - 40}" width="{R - L}" height="{B - T + 40}"><rect x="{L}" y="{T - 40}" width="{R - L}" height="{B - T + 40}" fill="url(#arfade)"/></mask>
<radialGradient id="pk"><stop offset="0" stop-color="#fff" stop-opacity="0.35"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<radialGradient id="halo"><stop offset="0" stop-color="#fff" stop-opacity="0.28"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<filter id="glow" x="-5%" y="-30%" width="110%" height="160%"><feGaussianBlur stdDeviation="3.5"/></filter>
<filter id="tip" x="-20%" y="-30%" width="140%" height="180%"><feDropShadow dx="0" dy="6" stdDeviation="8" flood-color="#000" flood-opacity="0.5"/></filter>
<clipPath id="reveal"><rect x="{L - 2}" y="{T - 60}" width="0" height="{B - T + 64}">
<animate attributeName="width" values="{clip_w}" keyTimes="{kt}" dur="{dur}s" begin="{t0}s" fill="freeze"/></rect></clipPath>
</defs>
{card(cx0, cy0, cw, chh, cr, fold=46)}
<text x="{cx0 + 32}" y="{cy0 + 46}" class="lb">Contributions over time <tspan fill="{SUB}">· @{esc(user)}</tspan></text>
<g class="motion">{running_total(cx0 + 32, head_total_y, [(arrive(xs[i]), c) for i, c in enumerate(counts) if c > 0])}</g>
<g class="still">{still_value(cx0 + 32, head_total_y, total, "v")}</g>
<text x="{cx0 + 32}" y="{head_total_y + 22}" class="sb">{esc(period)}</text>
<g class="bdgs"><animate attributeName="opacity" values="0;0;1" keyTimes="0;{(t0 + dur * 0.7) / (t0 + dur * 0.7 + 0.8):.3f};1" begin="0s" dur="{t0 + dur * 0.7 + 0.8:.2f}s" fill="freeze"/><circle cx="{cx0 + cw - 84 - len(badge) * 5.9 - 12:.0f}" cy="{cy0 + 42}" r="4" fill="{badge_col}"/>
<text x="{cx0 + cw - 84}" y="{cy0 + 46}" text-anchor="end" style="font-size:13px;font-weight:300;fill:{LABEL}"><tspan style="font-weight:500" fill="{badge_col}">{sign}{abs(diff):,}</tspan> vs previous {ndays} days</text></g>
{"".join(grid)}{"".join(ylab)}{xlab}

<g class="motion">
<g clip-path="url(#reveal)" mask="url(#armask)"><path d="{area}" fill="url(#ar)"/></g>
<path d="{line}" pathLength="100" fill="none" stroke="#fff" stroke-opacity="0.35" stroke-width="4" filter="url(#glow)" stroke-dasharray="100" stroke-dashoffset="100">{draw_anim}</path>
<path d="{line}" pathLength="100" fill="none" stroke="{SOFT_WHITE}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="100" stroke-dashoffset="100">{draw_anim}</path>
<circle r="4" fill="#fff" opacity="0"><animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.05;0.9;1" dur="{dur}s" begin="{t0}s" fill="freeze"/>
<animateMotion path="{line}" keyPoints="{motion_pts}" keyTimes="{kt}" calcMode="linear" dur="{dur}s" begin="{t0}s" fill="freeze"/></circle>
{peak_glow}{"".join(dots)}
{cross}
</g>
<g class="still">
<g mask="url(#armask)"><path d="{area}" fill="url(#ar)"/></g>
<path d="{line}" fill="none" stroke="{SOFT_WHITE}" stroke-width="2" stroke-linejoin="round"/>
{"".join(dots_still)}
{cross_still}
</g>
</svg>
"""
