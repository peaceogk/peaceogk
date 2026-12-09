"""
Card estilo terminal (assets/terminal-card.svg):
arte ASCII à esquerda (com fundo de pontinhos animado) + prompt digitando,
e o painel de infos à direita.

Conteúdo em perfil.toml. Arte: assets/dragon-anim.json (o dragão do GIF original
convertido em matriz de pixels por scripts/dragon/from_gif.py) ou, se arte_animada = false, a arte parada de assets/ascii-art.txt + ascii-colors.txt
(+ assets/ascii-mask.png, se existir: contorno exato do desenho).
Com [card].cores_animadas, tudo que é "cor de destaque" no card (título,
sublinhado, prompt, cursor e a arte) vira um gradiente animado entre essas cores.
"""
from __future__ import annotations

import base64
import json

import svgkit as K
from svgkit import ASSETS, BG, PANEL, BORDER, TEXT, MUTED, esc, mix

SWATCHES = ["#1a2635", "#1f5585", "#2a78b5", "#3aa8dc",
            "#5ec8ef", "#86cdee", "#bfe6f7", "#e2f5ff"]      # rampa azul do dragão

W = 1000
BAR_H = 40
FS, LH = 15, 24
TITLE_FS = 20
ART_FS = 11.5
ART_LH = round(ART_FS * K.CHAR * 1.9, 2)   # mantém a proporção usada na conversão
PROMPT_FS = 15
LEFT_X, LEFT_W = 28, 474
RIGHT_X = 532
MAX_COLS = int((W - RIGHT_X - 30) / (FS * K.CHAR))

# opacidade de cada tom da arte quando ela usa o gradiente (a = mais apagado)
LEVEL_OPACITY = {"a": 0.45, "b": 0.62, "c": 0.82, "d": 0.93, "e": 1.0}
FLOW = "url(#flow)"


def fmt(n) -> str:
    return "—" if n is None else f"{n:,}"


# ---------------------------------------------------------------------------
#  Gradiente animado e fundo de pontinhos
# ---------------------------------------------------------------------------
def flow_gradient(colors: list[str], seconds: float, period: float = 560) -> str:
    """Gradiente que se repete e desliza na diagonal: o loop fica contínuo."""
    cols = colors + [colors[0]]
    stops = "".join(f'<stop offset="{i / (len(cols) - 1):.3f}" stop-color="{c}"/>'
                    for i, c in enumerate(cols))
    dx, dy = period, period * 0.5
    anim = ""
    if len(set(colors)) > 1:
        anim = (f'<animateTransform attributeName="gradientTransform" type="translate" '
                f'from="0 0" to="{dx:.0f} {dy:.0f}" dur="{seconds}s" repeatCount="indefinite"/>')
    return (f'<linearGradient id="flow" gradientUnits="userSpaceOnUse" x1="0" y1="0" '
            f'x2="{dx:.0f}" y2="{dy:.0f}" spreadMethod="repeat">{stops}{anim}</linearGradient>')


def halftone(x: float, y: float, w: float, h: float) -> tuple[str, str]:
    """Grade de quadradinhos com manchas claras/escuras passeando por cima.
    Devolve (defs, desenho)."""
    cx, cy = x + w / 2, y + h / 2

    def blob(grad, r, px, py, path, dur):
        vals = ";".join(f"{a:.0f} {b:.0f}" for a, b in path)
        return (f'<circle cx="{px:.0f}" cy="{py:.0f}" r="{r}" fill="url(#{grad})">'
                f'<animateTransform attributeName="transform" type="translate" values="{vals}" '
                f'dur="{dur}s" repeatCount="indefinite"/></circle>')

    dark = [
        blob("hd", 150, x + w * 0.25, y + h * 0.3, [(0, 0), (120, 90), (60, 220), (-40, 120), (0, 0)], 19),
        blob("hd", 120, x + w * 0.8, y + h * 0.7, [(0, 0), (-150, -60), (-90, -220), (20, -120), (0, 0)], 23),
        blob("hd", 100, x + w * 0.6, y + h * 0.1, [(0, 0), (-60, 140), (90, 260), (40, 90), (0, 0)], 17),
    ]
    light = [
        blob("hl", 140, x + w * 0.7, y + h * 0.25, [(0, 0), (-130, 110), (-200, 30), (-80, -40), (0, 0)], 21),
        blob("hl", 120, x + w * 0.2, y + h * 0.8, [(0, 0), (110, -140), (220, -60), (100, 40), (0, 0)], 25),
    ]
    region = f'x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}"'
    defs = f"""
<pattern id="dots" width="8" height="8" patternUnits="userSpaceOnUse"><rect x="2.5" y="2.5" width="3" height="3" fill="{TEXT}"/></pattern>
<pattern id="dotsBig" width="8" height="8" patternUnits="userSpaceOnUse"><rect x="1.5" y="1.5" width="5" height="5" fill="{TEXT}"/></pattern>
<radialGradient id="hd"><stop offset="0" stop-color="#000"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
<radialGradient id="hl"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<radialGradient id="vg" cx="0.5" cy="0.5" r="0.72"><stop offset="0.5" stop-color="#fff"/><stop offset="1" stop-color="#000"/></radialGradient>
<mask id="mSmall" maskUnits="userSpaceOnUse" {region}><rect {region} fill="#8a8a8a"/>{"".join(dark)}{"".join(light)}</mask>
<mask id="mBig" maskUnits="userSpaceOnUse" {region}><rect {region} fill="#000"/>{"".join(light)}</mask>
<mask id="mVig" maskUnits="userSpaceOnUse" {region}><rect {region} fill="url(#vg)"/></mask>"""
    body = (f'<g mask="url(#mVig)">'
            f'<rect {region} fill="url(#dots)" mask="url(#mSmall)" opacity="0.11"/>'
            f'<rect {region} fill="url(#dotsBig)" mask="url(#mBig)" opacity="0.09"/></g>')
    return defs, body


# ---------------------------------------------------------------------------
#  Arte ASCII
# ---------------------------------------------------------------------------
def art_palette(cfg: dict) -> dict:
    main = cfg.get("arte", {}).get("cor_principal", "#d4efeb")
    red = cfg.get("arte", {}).get("cor_secundaria", cfg.get("cor_segunda", "#f47174"))
    pal = {code: mix(BG, main, t) for code, t in zip("abcde", (0.42, 0.58, 0.74, 0.88, 1.0))}
    pal.update({code: mix(BG, red, t) for code, t in zip("rstu", (0.45, 0.65, 0.82, 1.0))})
    return pal


def art_lines(art, colors, pal, x, top, use_flow: bool) -> str:
    cw = ART_FS * K.CHAR
    out, twinkle = [], 0
    for i, line in enumerate(art):
        if not line.strip():
            continue
        codes = (colors[i] if i < len(colors) else "").ljust(len(line), "c")
        spans, run_code, run = [], None, ""

        def flush():
            nonlocal twinkle
            if not run:
                return
            if run_code is None or run.strip() == "":
                spans.append(esc(run))
                return
            classes = []
            if run_code in "rstu":
                twinkle += 1
                classes.append(f"tw{twinkle % 3}")
                paint = f'fill="{pal.get(run_code)}"'
            elif use_flow:
                paint = f'fill="{FLOW}" fill-opacity="{LEVEL_OPACITY.get(run_code, 0.7)}"'
            else:
                paint = f'fill="{pal.get(run_code, pal["c"])}"'
            if run_code in "de":
                classes.append("b")
            cls = f' class="{" ".join(classes)}"' if classes else ""
            spans.append(f'<tspan {paint}{cls}>{esc(run)}</tspan>')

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


# ---------------------------------------------------------------------------
#  Dragão em matriz de pixels (assets/dragon-anim.json, feito por scripts/dragon/)
# ---------------------------------------------------------------------------
DRAGON_COLORS = ["#1a2635", "#1f5585", "#2a78b5", "#3aa8dc", "#86cdee", "#e2f5ff"]
DRAGON_SIZES = [0.0, 0.34, 0.40, 0.56, 0.70, 0.74]      # lado do quadradinho / célula (0 = não desenha)


def dragon_cell(anim: dict) -> float:
    """Célula quadrada que faz o dragão ocupar a largura da coluna (como o GIF antes)."""
    return min(LEFT_W / anim["colunas"], 8.0)


def dragon_size(anim: dict, cell: float) -> tuple[float, float]:
    return anim["colunas"] * cell, anim["linhas"] * cell


def anim_layers(anim: dict, cfg: dict) -> list[dict]:
    """Camadas de cada quadro (uma máscara 1-bit por camada), com cor/tamanho/forma.

    Tigre: o JSON traz as camadas (pontos redondos em cinza, laranja e caracteres ASCII);
    [tigre] em perfil.toml pode trocar cores e tamanhos. Dragão: 5 níveis de quadradinhos
    azuis, configurados em [dragao]."""
    if "camadas" in anim:
        tcfg = cfg.get("tigre", {})
        cores = tcfg.get("cores_pontos")
        tams = tcfg.get("tamanhos_pontos")
        out, k = [], 0
        for lay in anim["camadas"]:
            lay = dict(lay)
            if lay["tipo"] == "ponto" and lay.get("nome") == "laranja":
                lay["cor"] = tcfg.get("cor_laranja", lay["cor"])
            elif lay["tipo"] == "ponto":
                if cores and k < len(cores):
                    lay["cor"] = cores[k]
                if tams and k < len(tams):
                    lay["tamanho"] = tams[k]
                k += 1
            elif lay["tipo"] == "glifo":
                lay["cor"] = tcfg.get("cor_ascii", lay["cor"])
            lay.setdefault("forma", "circulo")
            out.append(lay)
        return out
    dcfg = cfg.get("dragao", {})
    colors = dcfg.get("cores", DRAGON_COLORS)
    sizes = dcfg.get("tamanhos", DRAGON_SIZES)
    return [{"tipo": "ponto", "forma": "quadrado", "tamanho": sz, "cor": col}
            for col, sz in list(zip(colors, sizes))[1:anim["niveis"] + 1]]


def cell_pattern(pid: str, lay: dict, cell: float, glyphs: dict) -> str:
    head = f'<pattern id="{pid}" width="{cell:g}" height="{cell:g}" patternUnits="userSpaceOnUse">'
    if lay["tipo"] == "glifo":
        return (head + f'<path d="{glyphs[lay["glifo"]]}" transform="scale({cell:g})" '
                f'fill="{lay["cor"]}"/></pattern>')
    side = cell * lay["tamanho"]
    if lay.get("forma") == "quadrado":
        o = (cell - side) / 2
        return (head + f'<rect x="{o:.2f}" y="{o:.2f}" width="{side:.2f}" height="{side:.2f}" '
                f'fill="{lay["cor"]}"/></pattern>')
    return head + f'<circle cx="{cell / 2:g}" cy="{cell / 2:g}" r="{side / 2:.2f}" fill="{lay["cor"]}"/></pattern>'


def dragon_art(anim: dict, x: float, top: float, cell: float, cfg: dict) -> tuple[str, str, str]:
    """Animal do terminal (tigre ou dragão) em matriz de pontos.

    Cada imagem do JSON tem as camadas empilhadas na vertical (máscaras 1-bit) e, no
    fim, a silhueta. Cada camada vira pontos de um tamanho e cor (ou um caractere).
    Na linha do tempo, um quadro aparece por cima do anterior com fade linear numa
    fração do passo ('fade'); o navegador interpola na taxa da tela, sem JavaScript.
    Devolve (css, defs, desenho)."""
    layers = anim_layers(anim, cfg)
    nl = len(layers)
    cols, rows = anim["colunas"], anim["linhas"]
    w, h = cols * cell, rows * cell
    seq = list(anim["sequencia"]) + [anim["sequencia"][0]]   # repete o 1º no topo: loop sem corte
    n = len(seq)
    step = 1 / anim["fps"]
    total = (n - 1) * step
    f = float(anim.get("fade", 1.0))

    defs = [cell_pattern(f"d{k + 1}", lay, cell, anim.get("glifos", {})) for k, lay in enumerate(layers)]
    sil = anim.get("camada_silhueta", False)
    bands = nl + (1 if sil else 0)
    for i in sorted(set(seq)):
        defs.append(f'<image id="di{i}" class="px" width="{w:g}" height="{h * bands:g}" '
                    f'preserveAspectRatio="none" href="data:image/png;base64,{anim["imagens"][i]}"/>')
        if sil:
            defs.append(f'<mask id="dm{i}_s"><use href="#di{i}" y="{-h * nl:g}"/></mask>')
            rects = [f'<rect width="{w:g}" height="{h:g}" fill="{BG}" mask="url(#dm{i}_s)"/>']
        else:
            rects = [f'<rect width="{w:g}" height="{h:g}" fill="{BG}"/>']
        for k in range(nl):
            defs.append(f'<mask id="dm{i}_{k + 1}"><use href="#di{i}" y="{-h * k:g}"/></mask>')
            rects.append(f'<rect width="{w:g}" height="{h:g}" fill="url(#d{k + 1})" mask="url(#dm{i}_{k + 1})"/>')
        defs.append(f'<g id="dq{i}">{"".join(rects)}</g>')

    # linha do tempo: o passo j começa a entrar em (j - f) passos, fica inteiro de j até
    # j + 1 (quando o seguinte já está inteiro por cima) e some. Um só @keyframes com
    # atraso negativo por passo; o 1º e os 2 últimos têm o seu, para o loop não ter corte.
    a, b = 100 * f * step / total, 100 * (1 + f) * step / total
    css = [f"@keyframes kf{{0%{{opacity:0}}{a:.4f}%,{b:.4f}%{{opacity:1}}{b + 0.01:.4f}%,100%{{opacity:0}}}}",
           f"@keyframes k0{{0%,{100 * step / total:.4f}%{{opacity:1}}{100 * step / total + 0.01:.4f}%,100%{{opacity:0}}}}",
           f"@keyframes kz{{0%,{100 * (n - 2 - f) * step / total:.4f}%{{opacity:0}}"
           f"{100 * (n - 2) * step / total:.4f}%,100%{{opacity:1}}}}",
           f"@keyframes ky{{0%,{100 - a:.4f}%{{opacity:0}}100%{{opacity:1}}}}",
           f".q{{opacity:0;animation:kf {total:.3f}s linear infinite;}}",
           f".q0{{animation-name:k0;}}.qz{{animation-name:kz;}}.qy{{animation-name:ky;}}"]
    uses = []
    for j, i in enumerate(seq):
        if j == 0:
            cls, style = "q q0", ""
        elif j == n - 1:
            cls, style = "q qy", ""
        elif j == n - 2:
            cls, style = "q qz", ""
        else:
            cls, style = "q", f' style="animation-delay:{(j - f) * step - total:.3f}s"'
        uses.append(f'<use href="#dq{i}" class="{cls}"{style}/>')

    # quadro parado para quem pede menos movimento no sistema
    still = seq[anim.get("quadro_parado", 0)]
    uses.append(f'<use href="#dq{still}" class="still"/>')
    css.append(".still{opacity:0;}@media (prefers-reduced-motion:reduce){.q{animation:none;opacity:0}.still{opacity:1}}")
    css.append(".px{image-rendering:-webkit-optimize-contrast;image-rendering:crisp-edges;image-rendering:pixelated;}")
    fundo = anim.get("fundo", {})
    if not sil:
        bg_css, bg_defs, bg_body = "", "", ""
    elif fundo.get("tipo") == "pontos":
        bg_css, bg_defs, bg_body = dot_field(cols, rows, cell, cfg, fundo)
    else:
        bg_css, bg_defs, bg_body = pixel_field(cols, rows, cell, cfg)
    body = f'<g transform="translate({x:.1f} {top:.1f})">{bg_body}{"".join(uses)}</g>'
    return "".join(css) + bg_css, "".join(defs) + bg_defs, body


def dot_field(cols: int, rows: int, cell: float, cfg: dict, fundo: dict) -> tuple[str, str, str]:
    """Fundo do tigre: dot matrix escuro que se mexe sozinho.
    - grade de pontinhos bem apagados;
    - 'nuvens' de pontos cinza que atravessam devagar para a esquerda (o tigre corre
      para a direita) e vão sumindo aos poucos;
    - pontos claros soltos que acendem e apagam;
    - uma linha de chão pontilhada com traços correndo para trás.
    Tudo some suavemente nas bordas."""
    import random

    fc = cfg.get("fundo_tigre", {})
    if not fc.get("ligado", True):
        return "", "", ""
    rnd = random.Random(fc.get("semente", 3))
    w, h = cols * cell, rows * cell
    grid_col = fc.get("cor_grade", "#272727")
    cloud_col = fc.get("cor_nuvem", "#7c7c7c")
    spark_col = fc.get("cor_brilho", "#c4c4c4")
    ground_col = fc.get("cor_chao", "#c2c2c2")
    cloud_s = float(fc.get("segundos_nuvem", 28))
    ground_s = float(fc.get("segundos_chao", 0.42))

    def dot(pid, d, col):
        return (f'<pattern id="{pid}" width="{cell:g}" height="{cell:g}" patternUnits="userSpaceOnUse">'
                f'<circle cx="{cell / 2:g}" cy="{cell / 2:g}" r="{cell * d / 2:.2f}" fill="{col}"/></pattern>')

    defs = [dot("tg", 0.18, grid_col), dot("tc", 0.30, cloud_col), dot("tl", 0.32, ground_col),
            f'<radialGradient id="tvg" cx="0.5" cy="0.55" r="0.70"><stop offset="0.45" stop-color="#fff"/>'
            f'<stop offset="1" stop-color="#000"/></radialGradient>'
            f'<mask id="tv"><rect width="{w:g}" height="{h:g}" fill="url(#tvg)"/></mask>']
    body_static = [f'<rect width="{w:g}" height="{h:g}" fill="url(#tg)"/>']
    moving = []

    # nuvens: duas cópias do ruído (que se repete na horizontal) deslizando juntas
    if fundo.get("nuvem"):
        img = f'href="data:image/png;base64,{fundo["nuvem"]}" height="{h:g}" width="{w:g}" preserveAspectRatio="none"'
        defs.append(f'<mask id="tcm" maskUnits="userSpaceOnUse" x="0" y="0" width="{w:g}" height="{h:g}"><g>'
                    f'<animateTransform attributeName="transform" type="translate" from="0 0" to="{-w:g} 0" '
                    f'dur="{cloud_s:g}s" repeatCount="indefinite"/>'
                    f'<image {img}/><image x="{w:g}" {img}/></g></mask>')
        moving.append(f'<rect width="{w:g}" height="{h:g}" fill="url(#tc)" mask="url(#tcm)"/>')

    # pontos que acendem e somem devagar (4 grupos defasados)
    css = ["@keyframes tw{0%,100%{opacity:0}45%{opacity:.9}60%{opacity:.9}}"]
    r_ = cell * 0.15
    for g in range(4):
        pts = [(rnd.randrange(cols), rnd.randrange(int(rows * 0.82))) for _ in range(24)]
        d = "".join(f"M{(cx + 0.5) * cell - r_:.1f} {(cy + 0.5) * cell:.1f}a{r_:.2f} {r_:.2f} 0 1 0 {2 * r_:.2f} 0"
                    f"a{r_:.2f} {r_:.2f} 0 1 0 {-2 * r_:.2f} 0z" for cx, cy in pts)
        moving.append(f'<path d="{d}" fill="{spark_col}" style="opacity:0;animation:tw {3.6 + g * 0.8:.1f}s '
                      f'ease-in-out {-g * 1.4:.1f}s infinite"/>')

    # chão: fileira de pontos + traços que correm para a esquerda
    gy = fundo.get("linha_chao")
    if gy is not None and 0 <= gy < rows:
        y0 = gy * cell
        period = 9 * cell
        defs.append(f'<linearGradient id="tdg" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff"/>'
                    f'<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
                    f'<pattern id="tdash" width="{period:g}" height="{cell:g}" patternUnits="userSpaceOnUse" y="{y0:g}">'
                    f'<rect width="{4 * cell:g}" height="{cell:g}" fill="url(#tdg)"/>'
                    f'<animateTransform attributeName="patternTransform" type="translate" from="0 0" '
                    f'to="{-period:g} 0" dur="{ground_s:g}s" repeatCount="indefinite"/></pattern>'
                    f'<mask id="tgm" maskUnits="userSpaceOnUse" x="0" y="{y0:g}" width="{w:g}" height="{cell:g}">'
                    f'<rect y="{y0:g}" width="{w:g}" height="{cell:g}" fill="url(#tdash)"/></mask>')
        body_static.append(f'<rect y="{y0:g}" width="{w:g}" height="{cell:g}" fill="url(#tc)" opacity="0.8"/>')
        moving.append(f'<rect y="{y0:g}" width="{w:g}" height="{cell:g}" fill="url(#tl)" mask="url(#tgm)"/>')

    css.append("@media (prefers-reduced-motion:reduce){.tz{display:none}}")
    return ("".join(css), "".join(defs),
            f'<g mask="url(#tv)">{"".join(body_static)}<g class="tz">{"".join(moving)}</g></g>')


def pixel_field(cols: int, rows: int, cell: float, cfg: dict) -> tuple[str, str, str]:
    """Fundo do dragão feito dos mesmos pixels quadrados, só que apagado e em movimento:
    grade escura, colunas de 'chuva' que descem e se apagam aos poucos (o antigo fundo
    Matrix, sem letras) e pixels que acendem e apagam devagar. Some nas bordas."""
    import random

    fcfg = cfg.get("fundo_dragao", {})
    if not fcfg.get("ligado", True):
        return "", "", ""
    rnd = random.Random(fcfg.get("semente", 7))      # fixo: o SVG não muda a cada dia
    grid_col = fcfg.get("cor_grade", "#172a3d")
    rain_col = fcfg.get("cor_chuva", "#2a6fa8")
    head_col = fcfg.get("cor_cabeca", "#3aa8dc")
    n_cols = int(fcfg.get("colunas_chuva", 36))
    w, h = cols * cell, rows * cell

    def pat(pid, size, col):
        side = cell * size
        o = (cell - side) / 2
        return (f'<pattern id="{pid}" width="{cell:g}" height="{cell:g}" patternUnits="userSpaceOnUse">'
                f'<rect x="{o:.2f}" y="{o:.2f}" width="{side:.2f}" height="{side:.2f}" fill="{col}"/></pattern>')

    defs = [pat("fg", 0.20, grid_col), pat("fr", 0.30, rain_col), pat("fh", 0.34, head_col),
            '<linearGradient id="frg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
            '<stop offset="0.7" stop-color="#fff" stop-opacity="0.45"/><stop offset="0.94" stop-color="#fff" stop-opacity="0.9"/>'
            '<stop offset="1" stop-color="#fff" stop-opacity="1"/></linearGradient>',
            '<linearGradient id="fhg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
            '<stop offset="1" stop-color="#fff" stop-opacity="1"/></linearGradient>',
            f'<radialGradient id="fvg" cx="0.5" cy="0.5" r="0.66"><stop offset="0.5" stop-color="#fff"/>'
            f'<stop offset="1" stop-color="#000"/></radialGradient>'
            f'<mask id="fv"><rect width="{w:g}" height="{h:g}" fill="url(#fvg)"/></mask>']
    body = [f'<rect width="{w:g}" height="{h:g}" fill="url(#fg)"/>']

    # chuva: cada coluna tem um rastro (gradiente) que desce sobre pixels fixos na grade
    for k, c in enumerate(sorted(rnd.sample(range(cols), min(n_cols, cols)))):
        length = rnd.randint(8, 22) * cell
        dur = rnd.uniform(3.6, 8.0)
        run = rnd.uniform(0.6, 0.9)                 # parte do ciclo descendo; o resto é pausa
        begin = -rnd.uniform(0, dur)
        x0 = c * cell
        hl = 2.2 * cell                                # "cabeça" mais clara na ponta do rastro

        def anim(top0, top1):
            return (f'<animate attributeName="y" values="{top0:.1f};{top1:.1f};{top1:.1f}" keyTimes="0;{run:.3f};1" '
                    f'dur="{dur:.2f}s" begin="{begin:.2f}s" repeatCount="indefinite"/>')
        defs.append(f'<mask id="fm{k}" maskUnits="userSpaceOnUse" x="{x0:.1f}" y="0" width="{cell:.1f}" height="{h:.1f}">'
                    f'<rect x="{x0:.1f}" y="{-length:.1f}" width="{cell:.1f}" height="{length:.1f}" fill="url(#frg)">'
                    f'{anim(-length, h)}</rect></mask>'
                    f'<mask id="fn{k}" maskUnits="userSpaceOnUse" x="{x0:.1f}" y="0" width="{cell:.1f}" height="{h:.1f}">'
                    f'<rect x="{x0:.1f}" y="{-hl:.1f}" width="{cell:.1f}" height="{hl:.1f}" fill="url(#fhg)">'
                    f'{anim(-hl, h + length - hl)}</rect></mask>')
        body.append(f'<rect x="{x0:.1f}" width="{cell:.1f}" height="{h:.1f}" fill="url(#fr)" mask="url(#fm{k})"/>'
                    f'<rect x="{x0:.1f}" width="{cell:.1f}" height="{h:.1f}" fill="url(#fh)" mask="url(#fn{k})" opacity="0.7"/>')

    # brilho ambiente: pixels soltos que acendem e apagam devagar, em 4 grupos defasados
    css = ["@keyframes fw{0%,100%{opacity:0}50%{opacity:1}}"]
    side = cell * 0.30
    o = (cell - side) / 2
    for g in range(4):
        cells = [(rnd.randrange(cols), rnd.randrange(rows)) for _ in range(22)]
        d = "".join(f"M{cx * cell + o:.1f} {cy * cell + o:.1f}h{side:.2f}v{side:.2f}h{-side:.2f}z" for cx, cy in cells)
        dur = 3.2 + g * 0.9
        body.append(f'<path d="{d}" fill="{rain_col}" class="fw" style="animation:fw {dur:.1f}s ease-in-out {-g * 1.3:.1f}s infinite"/>')
    css.append(".fw{opacity:0}@media (prefers-reduced-motion:reduce){.fz{display:none}}")
    grid, moving = body[0], "".join(body[1:])
    return "".join(css), "".join(defs), f'<g mask="url(#fv)">{grid}<g class="fz">{moving}</g></g>'


# ---------------------------------------------------------------------------
#  Card
# ---------------------------------------------------------------------------
def build(cfg: dict, data: dict, art: list[str], colors: list[str], mask_b64: str = "",
          anim: dict | None = None) -> str:
    user = cfg.get("usuario", "user")
    host = cfg.get("host", "github")
    accent = cfg.get("cor_destaque", "#7fd1c7")
    card = cfg.get("card", {})
    phrases = card.get("frases") or ["hello, world"]
    info = [list(row) for row in card.get("info", [])]
    anim_colors = card.get("cores_animadas") or []
    use_flow = len(anim_colors) > 0
    flow_colors = anim_colors or [accent]
    seconds = card.get("velocidade_gradiente", 9)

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
                       f'rx="4" fill="{c}"/>' for i, c in enumerate(card.get("paleta", SWATCHES)))
    right_bottom = pal_y + 22

    # ----- coluna esquerda: arte + prompt -----
    if anim:
        art_w, art_h = dragon_size(anim, dragon_cell(anim))
    else:
        acw = ART_FS * K.CHAR
        cols = max((len(line) for line in art), default=1)
        art_w, art_h = cols * acw, len(art) * ART_LH
    gap, prompt_h = 40, 30 + PROMPT_FS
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
    desc = "; ".join(f"{k}: {v}" for k, v in info if k)
    pal = art_palette(cfg)

    # fundo de pontinhos atrás da arte
    bg_defs, bg_body = "", ""
    if card.get("fundo_pontinhos", True) and not anim:
        bx, by = LEFT_X - 8, art_top - 26
        bg_defs, bg_body = halftone(bx, by, LEFT_W + 16, art_h + 52)

    # silhueta: recorta as letras no contorno exato do desenho e apaga os
    # pontinhos por trás dele
    art_mask, art_attr, hider = "", "", ""
    if mask_b64 and not anim:
        box = f'x="{art_x:.1f}" y="{art_top:.1f}" width="{art_w:.1f}" height="{art_h:.1f}"'
        art_mask = (f'<mask id="sil" maskUnits="userSpaceOnUse" {box}>'
                    f'<image {box} preserveAspectRatio="none" href="data:image/png;base64,{mask_b64}"/></mask>')
        art_attr = ' mask="url(#sil)"'
        glow = card.get("brilho_silhueta", 0.16)
        hider = (f'<g mask="url(#sil)"><rect {box} fill="{BG}"/>'
                 f'<rect {box} fill="{FLOW}" opacity="{glow}"/></g>')

    anim_css, dragon_defs = "", ""
    if anim:
        anim_css, dragon_defs, art_body = dragon_art(anim, art_x, art_top, dragon_cell(anim), cfg)
    else:
        art_body = f'<g class="art"{art_attr}>{art_lines(art, colors, pal, art_x, art_top, use_flow)}</g>'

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
{anim_css}
</style>
{flow_gradient(flow_colors, seconds)}
<clipPath id="win"><rect x="1" y="1" width="{W - 2}" height="{height - 2}" rx="12"/></clipPath>
{bg_defs}
{art_mask}
{dragon_defs}
{clips}
</defs>
<g clip-path="url(#win)">
<rect width="{W}" height="{height}" fill="{BG}"/>
<rect width="{W}" height="{BAR_H}" fill="{PANEL}"/>
<line x1="0" y1="{BAR_H}" x2="{W}" y2="{BAR_H}" stroke="{BORDER}"/>
<circle cx="24" cy="{BAR_H / 2}" r="6" fill="#ff5f57"/><circle cx="44" cy="{BAR_H / 2}" r="6" fill="#febc2e"/><circle cx="64" cy="{BAR_H / 2}" r="6" fill="#28c840"/>
<text x="{W / 2}" y="{BAR_H / 2 + 4.5}" text-anchor="middle" style="font-size:13px;fill:{MUTED}">{esc(title)}: ~</text>

{bg_body}
{hider}
{art_body}

<g class="p">
<path d="M{px + 20} {p1 - 5.5:.1f} H{px} V{p2 - 5.5:.1f} h14" stroke="{FLOW}" stroke-opacity="0.75" stroke-width="1.6" fill="none"/>
<text x="{px + 26}" y="{p1:.1f}" fill="{FLOW}">({esc(title)})-[~]</text>
<text x="{px + 20}" y="{p2:.1f}" fill="{FLOW}" font-weight="700">$</text>
</g>
{typed}
<rect x="{text_x:.1f}" y="{p2 - PROMPT_FS * 0.82:.1f}" width="{pcw:.1f}" height="{PROMPT_FS * 1.05:.1f}" fill="{card.get("cor_cursor", FLOW)}">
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
    mask = ASSETS / "ascii-mask.png"
    mask_b64 = base64.b64encode(mask.read_bytes()).decode() if mask.exists() else ""
    anim = None
    animal = cfg.get("card", {}).get("animal", "tigre")
    anim_file = ASSETS / ("dragon-anim.json" if animal == "dragao" else "tiger-anim.json")
    if cfg.get("card", {}).get("arte_animada", True) and anim_file.exists():
        anim = json.loads(anim_file.read_text(encoding="utf-8"))
    K.write("terminal-card.svg",
            build(cfg, data, read("ascii-art.txt"), read("ascii-colors.txt"), mask_b64, anim))
