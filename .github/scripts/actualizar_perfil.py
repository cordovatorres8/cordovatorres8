"""Actualiza el perfil de GitHub sin depender de servicios externos.

Con la API de GitHub (GITHUB_TOKEN) genera en assets/:
  - encabezado.svg   texto animado del encabezado
  - stats.svg        estadisticas generales
  - lenguajes.svg    lenguajes mas usados en los repos publicos
  - racha.svg        racha de contribuciones
  - pin-<repo>.svg   tarjetas de los proyectos destacados

Y reescribe en README.md los bloques entre marcadores:
  - DESTACADOS:START / DESTACADOS:END   tarjetas de proyectos destacados
  - LAB:START / LAB:END                 tabla del Credit Risk & AI Lab
"""
import datetime as dt
import html
import json
import os
import re
import sys
import textwrap
import urllib.request

USUARIO = "cordovatorres8"
DESTACADOS = ["IFRS9-Credit-Risk", "finanzas-con-ia", "scorecard-pd-credito"]
# topic del repo -> nombre del tema en la tabla del Lab (se revisan en este orden)
TEMAS = {
    "ia": "IA",
    "inteligencia-artificial": "IA",
    "automatizacion": "Automatización",
    "automation": "Automatización",
    "riesgo-credito": "Riesgo de crédito",
    "riesgo-crediticio": "Riesgo de crédito",
    "credit-risk": "Riesgo de crédito",
    "mini-proyecto-diario": "Riesgo de crédito",
}
MAXIMO_LAB = 15
OCULTAR_LENGUAJES = {"Jupyter Notebook"}
LINEAS_ENCABEZADO = [
    "Data Scientist · Riesgo de Crédito",
    "Modelos PD · LGD · CCF bajo IFRS 9",
    "IA generativa aplicada a finanzas",
    "Credit Risk & AI Lab",
]
README = "README.md"
CARPETA = "assets"

API = "https://api.github.com"
FUENTE = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"
FONDO = "#0d1117"
BORDE = "#30363d"
TITULO = "#58a6ff"
TEXTO = "#c9d1d9"
TENUE = "#8b949e"
ACENTO = "#f78166"
COLORES = {
    "Python": "#3572A5", "HTML": "#e34c26", "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6", "CSS": "#563d7c", "Shell": "#89e051",
    "R": "#198CE7", "Julia": "#a270ba", "Jupyter Notebook": "#DA5B0B",
    "Dockerfile": "#384d54", "Mermaid": "#ff3670", "TeX": "#3D6117",
    "PLpgSQL": "#336790", "SQL": "#e38c00", "Makefile": "#427819",
    "Go": "#00ADD8", "Java": "#b07219", "PowerShell": "#012456",
}


# ---------------------------------------------------------------- API
def _peticion(url, datos=None, aceptar="application/vnd.github+json"):
    req = urllib.request.Request(url, data=datos, headers={"Accept": aceptar, "User-Agent": "perfil"})
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith(API):
        req.add_header("Authorization", f"Bearer {token}")
    if datos is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def graphql(consulta, variables=None):
    cuerpo = json.dumps({"query": consulta, "variables": variables or {}}).encode()
    respuesta = json.loads(_peticion(f"{API}/graphql", cuerpo))
    if respuesta.get("errors"):
        raise RuntimeError(respuesta["errors"])
    return respuesta["data"]


CONSULTA_PERFIL = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    repositories(first: 100, privacy: PUBLIC, ownerAffiliations: OWNER, isFork: false,
                 orderBy: {field: CREATED_AT, direction: DESC}) {
      totalCount
      nodes {
        name description url createdAt stargazerCount forkCount
        primaryLanguage { name color }
        repositoryTopics(first: 20) { nodes { topic { name } } }
        languages(first: 15, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar { totalContributions }
    }
  }
}
"""

CONSULTA_CALENDARIO = """
query($login: String!, $desde: DateTime!, $hasta: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $desde, to: $hasta) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def obtener_datos():
    usuario = graphql(CONSULTA_PERFIL, {"login": USUARIO})["user"]
    repos = []
    for n in usuario["repositories"]["nodes"]:
        repos.append({
            "name": n["name"],
            "description": n.get("description") or "",
            "url": n["url"],
            "created_at": n["createdAt"],
            "stars": n["stargazerCount"],
            "forks": n["forkCount"],
            "language": (n.get("primaryLanguage") or {}).get("name"),
            "language_color": (n.get("primaryLanguage") or {}).get("color"),
            "topics": [t["topic"]["name"] for t in n["repositoryTopics"]["nodes"]],
            "languages": [(e["node"]["name"], e["node"]["color"], e["size"]) for e in n["languages"]["edges"]],
        })
    contrib = usuario["contributionsCollection"]
    dias = calendario_completo(usuario["createdAt"])
    return {
        "repos": repos,
        "repos_publicos": usuario["repositories"]["totalCount"],
        "seguidores": usuario["followers"]["totalCount"],
        "commits_anio": contrib["totalCommitContributions"] + contrib["restrictedContributionsCount"],
        "contrib_anio": contrib["contributionCalendar"]["totalContributions"],
        "dias": dias,
    }


def calendario_completo(creado):
    """Contribuciones por dia desde que se creo la cuenta hasta hoy."""
    inicio = dt.datetime.fromisoformat(creado.replace("Z", "+00:00")).date()
    hoy = dt.datetime.now(dt.timezone.utc).date()
    dias = {}
    desde = inicio
    while desde <= hoy:
        hasta = min(desde + dt.timedelta(days=364), hoy)
        datos = graphql(CONSULTA_CALENDARIO, {
            "login": USUARIO,
            "desde": f"{desde.isoformat()}T00:00:00Z",
            "hasta": f"{hasta.isoformat()}T23:59:59Z",
        })
        semanas = datos["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        for semana in semanas:
            for d in semana["contributionDays"]:
                dias[d["date"]] = d["contributionCount"]
        desde = hasta + dt.timedelta(days=1)
    return dict(sorted(dias.items()))


# ---------------------------------------------------------------- calculos
def calcular_racha(dias, hoy=None):
    hoy = hoy or dt.datetime.now(dt.timezone.utc).date()
    fechas = sorted(dt.date.fromisoformat(d) for d in dias if dt.date.fromisoformat(d) <= hoy)
    total = sum(dias.values())
    larga, inicio_larga, fin_larga = 0, None, None
    actual, inicio_actual = 0, None
    for f in fechas:
        if dias[f.isoformat()] > 0:
            if actual == 0:
                inicio_actual = f
            actual += 1
            if actual > larga:
                larga, inicio_larga, fin_larga = actual, inicio_actual, f
        else:
            actual = 0
    # racha actual: si hoy aun no hay contribuciones, se cuenta desde ayer
    racha, fin = 0, hoy
    if dias.get(hoy.isoformat(), 0) == 0:
        fin = hoy - dt.timedelta(days=1)
    f = fin
    while dias.get(f.isoformat(), 0) > 0:
        racha += 1
        f -= dt.timedelta(days=1)
    inicio_racha = f + dt.timedelta(days=1) if racha else None
    primera = fechas[0] if fechas else hoy
    return {
        "total": total, "desde": primera,
        "actual": racha, "actual_inicio": inicio_racha, "actual_fin": fin if racha else None,
        "larga": larga, "larga_inicio": inicio_larga, "larga_fin": fin_larga,
    }


def sumar_lenguajes(repos):
    totales, colores = {}, {}
    for r in repos:
        for nombre, color, tam in r["languages"]:
            if nombre in OCULTAR_LENGUAJES:
                continue
            totales[nombre] = totales.get(nombre, 0) + tam
            colores[nombre] = color or COLORES.get(nombre, TENUE)
    orden = sorted(totales.items(), key=lambda x: x[1], reverse=True)[:8]
    suma = sum(t for _, t in orden) or 1
    return [(n, colores[n], 100 * t / suma) for n, t in orden]


# ---------------------------------------------------------------- SVG
def e(texto):
    return html.escape(str(texto), quote=True)


def marco(ancho, alto, cuerpo, titulo=None):
    cabecera = ""
    if titulo:
        cabecera = f'<text x="25" y="35" class="titulo">{e(titulo)}</text>'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" viewBox="0 0 {ancho} {alto}" role="img">
<style>
  text {{ font-family: {FUENTE}; }}
  .titulo {{ font-size: 18px; font-weight: 600; fill: {TITULO}; }}
  .texto {{ font-size: 14px; fill: {TEXTO}; }}
  .tenue {{ font-size: 12px; fill: {TENUE}; }}
  .valor {{ font-size: 14px; font-weight: 700; fill: {TEXTO}; }}
</style>
<rect x="0.5" y="0.5" width="{ancho - 1}" height="{alto - 1}" rx="6" fill="{FONDO}" stroke="{BORDE}"/>
{cabecera}
{cuerpo}
</svg>
"""


def svg_stats(datos):
    estrellas = sum(r["stars"] for r in datos["repos"])
    filas = [
        ("Contribuciones en el último año", datos["contrib_anio"]),
        ("Commits en el último año", datos["commits_anio"]),
        ("Repositorios públicos", datos["repos_publicos"]),
        ("Estrellas recibidas", estrellas),
        ("Seguidores", datos["seguidores"]),
    ]
    cuerpo = []
    for i, (etiqueta, valor) in enumerate(filas):
        y = 70 + i * 25
        cuerpo.append(f'<circle cx="31" cy="{y - 5}" r="4" fill="{ACENTO}"/>')
        cuerpo.append(f'<text x="45" y="{y}" class="texto">{e(etiqueta)}:</text>')
        cuerpo.append(f'<text x="330" y="{y}" class="valor" text-anchor="end">{valor:,}</text>')
    return marco(360, 195, "\n".join(cuerpo), "Estadísticas de GitHub")


def svg_lenguajes(lenguajes):
    ancho, barra = 360, 310
    cuerpo, x = [], 25
    cuerpo.append(f'<clipPath id="barra"><rect x="25" y="52" width="{barra}" height="8" rx="4"/></clipPath>')
    cuerpo.append('<g clip-path="url(#barra)">')
    for nombre, color, pct in lenguajes:
        w = barra * pct / 100
        cuerpo.append(f'<rect x="{x:.2f}" y="52" width="{w + 0.5:.2f}" height="8" fill="{color}"/>')
        x += w
    cuerpo.append("</g>")
    for i, (nombre, color, pct) in enumerate(lenguajes):
        col, fila = i % 2, i // 2
        cx, cy = 30 + col * 160, 85 + fila * 24
        cuerpo.append(f'<circle cx="{cx}" cy="{cy - 4}" r="5" fill="{color}"/>')
        cuerpo.append(f'<text x="{cx + 12}" y="{cy}" class="tenue">{e(nombre)} {pct:.1f}%</text>')
    alto = 85 + ((len(lenguajes) + 1) // 2) * 24
    return marco(ancho, max(alto, 195), "\n".join(cuerpo), "Lenguajes más usados")


def fecha_corta(f):
    meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    return f"{f.day} {meses[f.month - 1]} {f.year}" if f else "—"


def rango(a, b):
    if not a:
        return "Sin racha activa"
    return f"{fecha_corta(a)} – {fecha_corta(b)}"


def svg_racha(r):
    cols = [
        (f"{r['total']:,}", "Contribuciones totales", f"Desde {fecha_corta(r['desde'])}", TEXTO),
        (f"{r['actual']}", "Racha actual", rango(r["actual_inicio"], r["actual_fin"]), ACENTO),
        (f"{r['larga']}", "Racha más larga", rango(r["larga_inicio"], r["larga_fin"]), TEXTO),
    ]
    cuerpo = []
    for i, (valor, etiqueta, sub, color) in enumerate(cols):
        cx = 95 + i * 180
        cuerpo.append(f'<text x="{cx}" y="70" text-anchor="middle" style="font-size:28px;font-weight:700;fill:{color}">{e(valor)}</text>')
        cuerpo.append(f'<text x="{cx}" y="100" text-anchor="middle" class="texto">{e(etiqueta)}</text>')
        cuerpo.append(f'<text x="{cx}" y="122" text-anchor="middle" class="tenue">{e(sub)}</text>')
    for xl in (185, 365):
        cuerpo.append(f'<line x1="{xl}" y1="35" x2="{xl}" y2="130" stroke="{BORDE}"/>')
    return marco(550, 160, "\n".join(cuerpo))


# Iconos de Octicons (licencia MIT)
ICONO_ESTRELLA = "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Zm0 2.445L6.615 5.5a.75.75 0 0 1-.564.41l-3.097.45 2.24 2.184a.75.75 0 0 1 .216.664l-.528 3.084 2.769-1.456a.75.75 0 0 1 .698 0l2.77 1.456-.53-3.084a.75.75 0 0 1 .216-.664l2.24-2.183-3.096-.45a.75.75 0 0 1-.564-.41L8 2.694Z"
ICONO_FORK = "M5 5.372v.878c0 .414.336.75.75.75h4.5a.75.75 0 0 0 .75-.75v-.878a2.25 2.25 0 1 1 1.5 0v.878a2.25 2.25 0 0 1-2.25 2.25h-1.5v2.128a2.251 2.251 0 1 1-1.5 0V8.5h-1.5A2.25 2.25 0 0 1 3.5 6.25v-.878a2.25 2.25 0 1 1 1.5 0ZM5 3.25a.75.75 0 1 0-1.5 0 .75.75 0 0 0 1.5 0Zm6.75.75a.75.75 0 1 0 0-1.5.75.75 0 0 0 0 1.5Zm-3 8.75a.75.75 0 1 0-1.5 0 .75.75 0 0 0 1.5 0Z"


def svg_pin(repo):
    lineas = textwrap.wrap(repo["description"] or "Sin descripción.", width=52)[:3]
    if len(textwrap.wrap(repo["description"] or "", width=52)) > 3:
        lineas[-1] = lineas[-1][:49].rstrip() + "…"
    cuerpo = [f'<text x="25" y="38" class="titulo" style="font-size:16px">{e(repo["name"])}</text>']
    for i, linea in enumerate(lineas):
        cuerpo.append(f'<text x="25" y="{65 + i * 18}" class="tenue" style="font-size:13px">{e(linea)}</text>')
    y = 130
    x = 25
    if repo["language"]:
        color = repo["language_color"] or COLORES.get(repo["language"], TENUE)
        cuerpo.append(f'<circle cx="{x + 6}" cy="{y - 4}" r="6" fill="{color}"/>')
        cuerpo.append(f'<text x="{x + 18}" y="{y}" class="tenue">{e(repo["language"])}</text>')
        x += 40 + 7 * len(repo["language"])
    cuerpo.append(f'<path transform="translate({x},{y - 12}) scale(0.85)" fill="{TENUE}" d="{ICONO_ESTRELLA}"/>')
    cuerpo.append(f'<text x="{x + 18}" y="{y}" class="tenue">{repo["stars"]}</text>')
    x += 45
    cuerpo.append(f'<path transform="translate({x},{y - 12}) scale(0.85)" fill="{TENUE}" d="{ICONO_FORK}"/>')
    cuerpo.append(f'<text x="{x + 18}" y="{y}" class="tenue">{repo["forks"]}</text>')
    return marco(400, 150, "\n".join(cuerpo))


def svg_encabezado(lineas):
    """Texto que se escribe y se borra, una linea tras otra, solo con CSS."""
    ancho, alto, tam = 620, 50, 20
    por_linea = 4.5
    total = por_linea * len(lineas)
    oculto, visible = "clip-path: inset(0 100% 0 0)", "clip-path: inset(0 0 0 0)"
    reglas, textos = [], []
    for i, linea in enumerate(lineas):
        n = len(linea)
        ini = 100 * i / len(lineas)
        fin = 100 * (i + 1) / len(lineas)
        tramo = fin - ini
        escrito, borrar = ini + tramo * 0.40, ini + tramo * 0.80
        reglas.append(
            f"@keyframes l{i} {{"
            f" 0% {{ {oculto}; opacity: 0; animation-timing-function: steps(1, end) }}"
            f" {ini:.3f}% {{ {oculto}; opacity: 1; animation-timing-function: steps({n}, end) }}"
            f" {escrito:.3f}% {{ {visible}; opacity: 1; animation-timing-function: steps(1, end) }}"
            f" {borrar:.3f}% {{ {visible}; opacity: 1; animation-timing-function: steps({n}, end) }}"
            f" {fin - 0.01:.3f}% {{ {oculto}; opacity: 1; animation-timing-function: steps(1, end) }}"
            f" {fin:.3f}% {{ {oculto}; opacity: 0 }}"
            f" 100% {{ {oculto}; opacity: 0 }} }}"
            f"\n.l{i} {{ animation: l{i} {total}s infinite; }}"
        )
        textos.append(
            f'<text x="50%" y="32" text-anchor="middle" class="l{i}" '
            f'style="font-family: Consolas, \'Fira Code\', \'Courier New\', monospace; font-size:{tam}px; font-weight:500; fill:#36BCF7; opacity:0">{e(linea)}</text>'
        )
    # sin animacion (lectores que no la soportan) se ve la primera linea
    reglas.append("@media (prefers-reduced-motion: reduce) { .l0 { animation: none; opacity: 1 !important; clip-path: none; } }")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" viewBox="0 0 {ancho} {alto}" role="img" aria-label="{e(' · '.join(lineas))}">
<style>
{chr(10).join(reglas)}
</style>
{chr(10).join(textos)}
</svg>
"""


# ---------------------------------------------------------------- README
def tema_de(repo):
    for topic, nombre in TEMAS.items():
        if topic in repo["topics"]:
            return nombre
    return None


def limpiar(texto):
    return (texto or "").replace("|", "\\|").replace("\n", " ").strip()


def tabla_lab(repos):
    elegidos = [r for r in repos if tema_de(r)]
    elegidos.sort(key=lambda r: r["created_at"], reverse=True)
    filas = ["| Fecha | Proyecto | Tema | De qué trata |", "|---|---|---|---|"]
    for r in elegidos[:MAXIMO_LAB]:
        filas.append(
            f"| {r['created_at'][:10]} | [{r['name']}]({r['url']}) | {tema_de(r)} | {limpiar(r['description'])} |"
        )
    return "\n".join(filas) if len(filas) > 2 else None


def bloque_destacados(nombres):
    enlaces = [
        f'<a href="https://github.com/{USUARIO}/{n}"><img src="./{CARPETA}/pin-{n}.svg" alt="{n}" /></a>'
        for n in nombres
    ]
    return "\n".join(enlaces)


def reemplazar(contenido, marca, nuevo):
    inicio, fin = f"<!-- {marca}:START -->", f"<!-- {marca}:END -->"
    patron = re.compile(re.escape(inicio) + r".*?" + re.escape(fin), re.S)
    if not patron.search(contenido):
        raise RuntimeError(f"No se encontraron los marcadores {marca} en el README.")
    return patron.sub(lambda _: f"{inicio}\n{nuevo}\n{fin}", contenido)


def escribir(ruta, texto):
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(texto)


def main(datos=None):
    datos = datos or obtener_datos()
    os.makedirs(CARPETA, exist_ok=True)

    escribir(f"{CARPETA}/encabezado.svg", svg_encabezado(LINEAS_ENCABEZADO))
    escribir(f"{CARPETA}/stats.svg", svg_stats(datos))
    escribir(f"{CARPETA}/lenguajes.svg", svg_lenguajes(sumar_lenguajes(datos["repos"])))
    escribir(f"{CARPETA}/racha.svg", svg_racha(calcular_racha(datos["dias"])))

    por_nombre = {r["name"]: r for r in datos["repos"]}
    hechos = []
    for nombre in DESTACADOS:
        if nombre in por_nombre:
            escribir(f"{CARPETA}/pin-{nombre}.svg", svg_pin(por_nombre[nombre]))
            hechos.append(nombre)
        else:
            print(f"Aviso: {nombre} no es un repo publico; se omite su tarjeta.")

    with open(README, encoding="utf-8") as f:
        contenido = f.read()
    nuevo = reemplazar(contenido, "DESTACADOS", bloque_destacados(hechos))
    tabla = tabla_lab(datos["repos"])
    if tabla:
        nuevo = reemplazar(nuevo, "LAB", tabla)
    else:
        print("No hay repos publicos con los topics del Lab; la tabla queda igual.")
    if nuevo != contenido:
        escribir(README, nuevo)
        print("README actualizado.")
    else:
        print("README ya estaba al dia.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
