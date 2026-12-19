"""Actualiza la tabla de mini proyectos diarios del README.

Busca los repos publicos de USUARIO con el tema TEMA y reescribe la
tabla entre los marcadores MINI-PROYECTOS:START y MINI-PROYECTOS:END.
Si no encuentra ninguno, deja el README como esta.
"""
import json
import os
import re
import sys
import urllib.request

USUARIO = "cordovatorres8"
TEMA = "mini-proyecto-diario"
MAXIMO = 10
README = "README.md"
INICIO = "<!-- MINI-PROYECTOS:START -->"
FIN = "<!-- MINI-PROYECTOS:END -->"


def obtener_repos():
    url = f"https://api.github.com/users/{USUARIO}/repos?per_page=100&type=owner&sort=created"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def limpiar(texto):
    return (texto or "").replace("|", "\\|").replace("\n", " ").strip()


def construir_tabla(repos):
    elegidos = [
        r for r in repos
        if not r.get("private") and not r.get("fork") and TEMA in (r.get("topics") or [])
    ]
    elegidos.sort(key=lambda r: r["created_at"], reverse=True)
    filas = ["| Fecha | Proyecto | De qué trata |", "|---|---|---|"]
    for r in elegidos[:MAXIMO]:
        filas.append(
            f"| {r['created_at'][:10]} | [{r['name']}]({r['html_url']}) | {limpiar(r.get('description'))} |"
        )
    return filas if len(filas) > 2 else None


def main(repos=None):
    if repos is None:
        repos = obtener_repos()
    filas = construir_tabla(repos)
    if filas is None:
        print("No hay repos publicos con el tema; README sin cambios.")
        return 0
    with open(README, encoding="utf-8") as f:
        contenido = f.read()
    patron = re.compile(re.escape(INICIO) + r".*?" + re.escape(FIN), re.S)
    if not patron.search(contenido):
        print("No se encontraron los marcadores en el README.")
        return 1
    nuevo = patron.sub(lambda _: INICIO + "\n" + "\n".join(filas) + "\n" + FIN, contenido)
    if nuevo != contenido:
        with open(README, "w", encoding="utf-8") as f:
            f.write(nuevo)
        print("README actualizado.")
    else:
        print("README ya estaba al dia.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
