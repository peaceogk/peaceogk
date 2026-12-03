"""
Cards de "vidro fumê" com bordas de chrome líquido (seção GitHub Stats).

Um único sistema de movimento:
  1. Entrada de cada card: ponto -> linha vertical -> expansão horizontal -> vidro ->
     bordas -> conteúdo.
  2. Depois que TODOS os cards estão formados, começa a luz contínua das bordas: um só fluxo
     de luz percorre o contorno de cada card, puxado por UMA animação (stroke-dashoffset
     herdado), então todos os cards andam no mesmo relógio, com a mesma velocidade relativa,
     o mesmo tamanho de brilho e a mesma intensidade. Os reflexos secundários (o brilho mais
     fraco do lado oposto e a linha interna de refração) são parte do mesmo padrão de traços,
     por isso nunca se movem sozinhos.

Nada de filtros de desfoque: a sombra e os brilhos são feitos com camadas de traço e
gradientes, para o navegador não refazer desfoques a cada quadro.

Os atributos guardam o estado FINAL; as animações partem do estado inicial. Assim, a versão
sem animação (reduzir movimento) já mostra o card pronto, com o brilho parado.
"""
from __future__ import annotations

SPLINE = ".45 0 .25 1"          # ease-in-out suave
SOFT = ".33 0 .2 1"             # saída suave para opacidades

# ---- luz contínua das bordas -------------------------------------------------------------
LOOP = 10.0                     # segundos para a luz dar uma volta completa em cada card
LIGHT_BEGIN = 2.5               # começa depois que o último card terminou de se formar
LIGHT_FADE = 1.8                # a luz aparece aos poucos, já em movimento
UNITS = 1000                    # pathLength: posições normalizadas no contorno de qualquer card
CENTER = 250                    # posição do brilho principal dentro do padrão de traços
MAIN_LEN = 340                  # comprimento do brilho principal (em UNITS)
SEC_LEN = 250                   # brilho secundário, do lado oposto
SEC_SHARE = 0.4                 # intensidade do secundário em relação ao principal


def appear(start: float, dur: float = 0.55, rise: float = 10) -> tuple[str, str]:
    """Abre e fecha um <g> que entra com opacidade e um leve deslocamento para cima."""
    total = start + dur
    a = start / total if total else 0
    return (f'<g><animate attributeName="opacity" values="0;0;1" keyTimes="0;{a:.4f};1" calcMode="spline" '
            f'keySplines="0 0 1 1;{SOFT}" dur="{total:.2f}s" fill="freeze"/>'
            f'<animateTransform attributeName="transform" type="translate" values="0 {rise};0 {rise};0 0" '
            f'keyTimes="0;{a:.4f};1" calcMode="spline" keySplines="0 0 1 1;.2 .7 .2 1" dur="{total:.2f}s" fill="freeze"/>',
            "</g>")


def fade_in(start: float, dur: float = 0.6) -> str:
    total = start + dur
    return (f'<animate attributeName="opacity" values="0;0;1" keyTimes="0;{start / total:.4f};1" calcMode="spline" '
            f'keySplines="0 0 1 1;{SOFT}" dur="{total:.2f}s" fill="freeze"/>')


def rounded_path(x: float, y: float, w: float, h: float, r: float) -> str:
    """Retângulo arredondado como caminho, começando no meio da borda de cima, em sentido horário."""
    return (f"M{x + w / 2:.1f} {y:.1f}H{x + w - r:.1f}A{r:g} {r:g} 0 0 1 {x + w:.1f} {y + r:.1f}"
            f"V{y + h - r:.1f}A{r:g} {r:g} 0 0 1 {x + w - r:.1f} {y + h:.1f}H{x + r:.1f}"
            f"A{r:g} {r:g} 0 0 1 {x:.1f} {y + h - r:.1f}V{y + r:.1f}A{r:g} {r:g} 0 0 1 {x + r:.1f} {y:.1f}Z")


# ---------------------------------------------------------------------------
#  Luz ambiente que o vidro "enxerga" (só aparece dentro dos cards)
# ---------------------------------------------------------------------------
def ambient_defs(W: float, H: float) -> str:
    return f"""<radialGradient id="amb"><stop offset="0" stop-color="#fff" stop-opacity="0.06"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<g id="ambient">
<ellipse cx="{W * 0.16:.0f}" cy="{H * 0.08:.0f}" rx="{W * 0.36:.0f}" ry="{H * 0.4:.0f}" fill="url(#amb)"/>
<ellipse cx="{W * 0.86:.0f}" cy="{H * 0.55:.0f}" rx="{W * 0.32:.0f}" ry="{H * 0.46:.0f}" fill="url(#amb)" opacity="0.8"/>
<ellipse cx="{W * 0.42:.0f}" cy="{H * 1.02:.0f}" rx="{W * 0.4:.0f}" ry="{H * 0.34:.0f}" fill="url(#amb)" opacity="0.6"/>
</g>"""


COMMON_DEFS = """<linearGradient id="lgfill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1b1b1b" stop-opacity="0.94"/><stop offset="0.14" stop-color="#0e0e0e" stop-opacity="0.96"/><stop offset="0.5" stop-color="#070707" stop-opacity="0.97"/><stop offset="0.86" stop-color="#0e0e0e" stop-opacity="0.96"/><stop offset="1" stop-color="#181818" stop-opacity="0.94"/></linearGradient>
<radialGradient id="lgglow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#fff" stop-opacity="0.05"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>"""


# ---------------------------------------------------------------------------
#  Perfil do brilho: várias camadas de traço sobrepostas formam uma rampa suave
# ---------------------------------------------------------------------------
def _smooth_inv(p: float) -> float:
    """Inverso de 3u² - 2u³ (smoothstep) em [0, 1]."""
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if 3 * mid * mid - 2 * mid ** 3 < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _layers(n: int, length: float, peak: float, sec_len: float = 0.0, center: float = CENTER,
            sec_share: float = SEC_SHARE):
    """Camadas (dasharray, opacidade) cuja soma dá um brilho com queda suave (smoothstep) dos dois
    lados, e um segundo brilho mais fraco exatamente do lado oposto do contorno."""
    # comprimentos do maior para o menor; cada camada a mais soma o mesmo degrau de luz
    main = [length * _smooth_inv(1 - (k + 0.5) / n) for k in range(n)]
    m = max(1, round(n * sec_share)) if sec_len else 0
    sec = [sec_len * _smooth_inv(1 - (k + 0.5) / m) for k in range(m)] + [0.0] * (n - m)
    out, prev = [], 0.0
    for j in range(n):
        cur = peak * (j + 1) / n
        alpha = (cur - prev) / (1 - prev)
        prev = cur
        l1, l2 = main[j], sec[j]
        pattern = [0, center - l1 / 2, l1, UNITS / 2 - l1 / 2 - l2 / 2, l2, UNITS / 2 - center - l2 / 2]
        out.append((" ".join(f"{v:.1f}" for v in pattern), alpha))
    return out


TIERS = (  # (largura do traço, camadas, intensidade máxima, escala do comprimento, contorno)
    (14.0, 6, 0.05, 1.30, "o"),   # halo bem largo e fraco
    (6.0, 12, 0.20, 1.15, "o"),    # brilho do vidro
    (2.0, 30, 1.00, 1.00, "o"),   # reflexo principal, fino
    (2.6, 14, 0.85, 0.42, "o"),    # miolo especular (chrome), mais curto e mais branco
    (1.0, 14, 0.45, 0.90, "i"),    # linha interna de refração (espessura do vidro)
)


START_OFFSET = -630            # dashoffset inicial comum: brilho começa perto do canto superior esquerdo


def _center_for(position: float) -> float:
    """Centro do brilho dentro do padrão para que ele comece em 'position' (0..UNITS) no contorno.
    Só cabe uma faixa estreita (pequenas diferenças de sincronia entre cards, nunca efeitos diferentes)."""
    c = position + START_OFFSET
    lo = MAIN_LEN * max(t[3] for t in TIERS) / 2
    hi = UNITS / 2 - SEC_LEN * max(t[3] for t in TIERS) / 2
    if not lo <= c <= hi:
        raise ValueError(f"posição {position} fora da faixa permitida ({lo - START_OFFSET:.0f}–{hi - START_OFFSET:.0f})")
    return c


def light_layer(groups: list[tuple[str, str]]) -> str:
    """Camada única com a luz de todos os cards e UMA animação para todos.
    groups = [(transform, conteúdo_da_luz_do_card), ...]."""
    body = "".join(f'<g transform="{t}">{c}</g>' for t, c in groups)
    total = LIGHT_BEGIN + LIGHT_FADE
    return (f'<g stroke-dashoffset="{START_OFFSET}" fill="none" stroke="#fff">'
            f'<animate attributeName="stroke-dashoffset" from="{START_OFFSET}" to="{START_OFFSET - UNITS}" dur="{LOOP}s" '
            f'begin="{LIGHT_BEGIN}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;0;1" keyTimes="0;{LIGHT_BEGIN / total:.4f};1" calcMode="spline" '
            f'keySplines="0 0 1 1;{SPLINE}" dur="{total:.2f}s" fill="freeze"/>'
            f'{body}</g>')


# ---------------------------------------------------------------------------
#  Card
# ---------------------------------------------------------------------------
def card(pid: str, x: float, y: float, w: float, h: float, r: float, start: float, position: float = 880):
    """Devolve (defs, fundo_do_card, bordas_fixas, luz). O conteúdo vai entre fundo e bordas;
    a luz vai na camada única de light_layer(). 'position' é onde o brilho principal começa
    (0 = meio da borda de cima, sentido horário, UNITS = volta inteira)."""
    cx, cy = x + w / 2, y + h / 2
    d0 = 8                                            # ponto inicial
    t_dot, t_line, t_wide = 0.28, 0.62, 1.42          # fim de cada etapa (relativo ao start)
    total = start + t_wide
    kt = f"0;{start / total:.4f};{(start + t_dot) / total:.4f};{(start + t_line) / total:.4f};1"
    spl = f"0 0 1 1;0 0 1 1;{SPLINE};{SPLINE}"

    def anim(attr, a, b, c, d):
        return (f'<animate attributeName="{attr}" values="{a};{a};{b};{c};{d}" keyTimes="{kt}" calcMode="spline" '
                f'keySplines="{spl}" dur="{total:.2f}s" fill="freeze"/>')

    # superfície que nasce do ponto; o contorno brilha durante a formação e depois assenta
    shape = (f'<rect x="{x}" y="{y}" width="{w:.1f}" height="{h}" rx="{r}" fill="url(#lgfill)" '
             f'stroke="#E3E3E3" stroke-opacity="0.24" stroke-width="1.2">'
             + anim("x", f"{cx - d0 / 2:.1f}", f"{cx - d0 / 2:.1f}", f"{cx - d0 / 2:.1f}", f"{x}")
             + anim("y", f"{cy - d0 / 2:.1f}", f"{cy - d0 / 2:.1f}", f"{y}", f"{y}")
             + anim("width", d0, d0, d0, f"{w:.1f}")
             + anim("height", d0, d0, h, h)
             + f'<animate attributeName="opacity" values="0;0;1" keyTimes="0;{start / (start + t_dot):.4f};1" '
               f'calcMode="spline" keySplines="0 0 1 1;{SOFT}" dur="{start + t_dot:.2f}s" fill="freeze"/>'
             + f'<animate attributeName="stroke-opacity" values="0.8;0.8;0.24" '
               f'keyTimes="0;{(start + t_wide - 0.2) / (start + t_wide + 0.9):.4f};1" calcMode="spline" '
               f'keySplines="0 0 1 1;{SPLINE}" dur="{start + t_wide + 0.9:.2f}s" fill="freeze"/></rect>')

    clip = f"{pid}c"
    box = f'x="{x}" y="{y}" width="{w:.1f}" height="{h}" rx="{r}"'
    glass_at = start + t_wide - 0.35

    # sombra suave sem filtro: retângulos empilhados, cada um um pouco maior e mais fraco
    shadow = "".join(
        f'<rect x="{x - k * 2.2:.1f}" y="{y + 10 - k * 1.4:.1f}" width="{w + k * 4.4:.1f}" height="{h + k * 3.4:.1f}" '
        f'rx="{r + k * 2.2:.1f}" fill="#000" fill-opacity="0.03"/>' for k in range(1, 9))
    back = (f'<g>{fade_in(glass_at, 0.9)}{shadow}</g>'
            + shape
            + f'<g clip-path="url(#{clip})">'
            + f'<g>{fade_in(glass_at, 0.9)}<use href="#ambient"/>'
            + f'<ellipse cx="{cx:.0f}" cy="{y + h * 0.1:.0f}" rx="{w * 0.42:.0f}" ry="{h * 0.16:.0f}" fill="url(#lgglow)"/>'
            + f'<ellipse cx="{cx:.0f}" cy="{y + h * 0.9:.0f}" rx="{w * 0.38:.0f}" ry="{h * 0.14:.0f}" fill="url(#lgglow)"/>'
            + "".join(f'<rect x="{x + i}" y="{y + i}" width="{w - 2 * i:.1f}" height="{h - 2 * i}" rx="{r - i * 0.8:.1f}" '
                      f'fill="none" stroke="#fff" stroke-opacity="0.018" stroke-width="{sw}"/>'
                      for i, sw in ((3, 6), (5, 4), (6, 2)))
            + '</g></g>')

    rims = {"o": rounded_path(x + 0.8, y + 0.8, w - 1.6, h - 1.6, r - 0.8),
            "i": rounded_path(x + 4.2, y + 4.2, w - 8.4, h - 8.4, r - 4)}
    defs = f'<clipPath id="{clip}"><rect {box}/></clipPath>'


    # bordas fixas: chanfro escuro por dentro e a linha interna bem fraca (a luz passa por cima)
    chrome_at = start + t_wide - 0.45
    front = (f'<g>{fade_in(chrome_at, 0.9)}'
             f'<rect x="{x + 2.6}" y="{y + 2.6}" width="{w - 5.2:.1f}" height="{h - 5.2}" rx="{r - 2.4}" fill="none" '
             f'stroke="#000" stroke-opacity="0.75" stroke-width="1.6"/>'
             f'<path d="{rims["i"]}" fill="none" stroke="#fff" stroke-opacity="0.07"/></g>')

    # luz contínua: o dashoffset é herdado da camada única (uma animação para todos os cards).
    # Caminhos diretos (e não <use>): o navegador recalcula o estilo herdado bem mais rápido.
    center = _center_for(position)
    layers = []
    for width, n, peak, scale, which in TIERS:
        for dash, alpha in _layers(n, MAIN_LEN * scale, peak, SEC_LEN * scale, center):
            layers.append(f'<path d="{rims[which]}" pathLength="{UNITS}" stroke-width="{width:g}" stroke-opacity="{alpha:.3f}" '
                          f'stroke-dasharray="{dash}"/>')
    return defs, back, front, "".join(layers)
