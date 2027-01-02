"""Convierte docs/guia_de_uso.md en el HTML que muestra el botón Guía, con las figuras incluidas.

Solo entiende el Markdown que usa la guía: títulos, párrafos, listas, tablas, imágenes, enlaces, negrita y código.
`<!-- abrir: nombre -->` pone un botón que abre data/v2/nombre.json.

python web/guia.py guia.html deja la guía sola en una página, para imprimirla.
"""

from __future__ import annotations

import base64
import html
import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
TIPO = {".svg": "image/svg+xml", ".jpg": "image/jpeg", ".png": "image/png"}
ITEM = re.compile(r"(-|\d+\.) +(.*)")


def ancla(titulo: str) -> str:
    """El mismo identificador que pone GitHub, para que los enlaces internos sirvan en los dos sitios."""
    return re.sub(r"[^\w -]", "", titulo.lower()).replace(" ", "-")


def _linea(texto: str) -> str:
    partes = re.split(r"(`[^`]+`)", texto)
    for i, p in enumerate(partes):
        if p.startswith("`"):
            partes[i] = f"<code>{html.escape(p[1:-1])}</code>"
            continue
        p = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(p, quote=False))
        p = re.sub(r"\[([^]]+)\]\((#[^)]+)\)", r'<a href="\2">\1</a>', p)
        partes[i] = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", p)  # los otros documentos no van en la aplicación
    return "".join(partes)


def _imagen(alt: str, ruta: str) -> str:
    archivo = DOCS / ruta
    datos = base64.b64encode(archivo.read_bytes()).decode()
    return f'<img alt="{html.escape(alt)}" src="data:{TIPO[archivo.suffix]};base64,{datos}">'


def _bloque(lineas: list[str]) -> str:
    primera = lineas[0]
    if m := re.fullmatch(r"!\[(.*)\]\((.*)\)", primera):
        return _imagen(*m.groups())
    if m := re.fullmatch(r"<!-- abrir: (\w+) -->", primera):
        return f'<p><button data-guia-abrir="{m[1]}">Abrir este ejemplo</button></p>'
    if primera.startswith("|"):
        filas = [[_linea(c.strip()) for c in f.strip("|").split("|")] for f in lineas]
        cabeza = "".join(f'<th scope="col">{c}</th>' for c in filas[0])
        cuerpo = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in f) + "</tr>" for f in filas[2:])
        return f'<table class="tabla"><thead><tr>{cabeza}</tr></thead><tbody>{cuerpo}</tbody></table>'
    if m := ITEM.match(primera):
        puntos: list[str] = []
        for f in lineas:
            n = ITEM.match(f)
            if n:
                puntos.append(n[2])
            else:
                puntos[-1] += " " + f.strip()
        etiqueta = "ul" if m[1] == "-" else f'ol start="{m[1][:-1]}"'
        return f"<{etiqueta}>" + "".join(f"<li>{_linea(p)}</li>" for p in puntos) + f"</{etiqueta[:2]}>"
    return f"<p>{_linea(' '.join(lineas))}</p>"


def a_html(texto: str) -> str:
    """Una <section> por título, para poder buscar y saltar a cada una."""
    partes, indice, abierta = [], [], False
    for bloque in re.split(r"\n\s*\n", texto.strip()):
        lineas = bloque.split("\n")
        if m := re.fullmatch(r"(#{1,3}) (.*)", lineas[0]):
            nivel, titulo = len(m[1]), m[2]
            if nivel == 1:
                continue  # el título ya está en el encabezado del panel
            partes.append(f'{"</section>" if abierta else ""}<section id="guia-{ancla(titulo)}"><h{nivel}>{_linea(titulo)}</h{nivel}>')
            indice.append(f'<li class="n{nivel}"><a href="#{ancla(titulo)}">{_linea(titulo)}</a></li>')
            abierta = True
        else:
            partes.append(_bloque(lineas))
    return ("".join(partes) + "</section>").replace(
        "<section", f'<details open><summary>Contenido</summary><ul class="indice">{"".join(indice)}</ul></details><section', 1)


def guia() -> str:
    return a_html((DOCS / "guia_de_uso.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    estilo = """body{font:10.5pt/1.45 "Segoe UI",Arial,sans-serif;color:#16181b;margin:0}h1{font-size:24pt;margin:0 0 8pt}
h2{font-size:16pt;margin:20pt 0 6pt;border-bottom:3px solid #ffc20e}h3{font-size:12.5pt;margin:14pt 0 4pt}h2,h3{break-after:avoid}
img{display:block;max-width:100%;max-height:92mm;margin:6pt 0;border:1px solid #d4d7db}table{border-collapse:collapse;width:100%;margin:6pt 0;font-size:9.5pt}
td,th{border-bottom:1px solid #d4d7db;padding:3pt 6pt;text-align:left;vertical-align:top}thead th{border-bottom:2px solid}tr,img{break-inside:avoid}
ul.indice{list-style:none;padding:0;columns:2}.indice .n3{padding-left:14pt;font-size:9.5pt}a{color:#0b4ea2;text-decoration:none}summary{font-weight:bold;list-style:none}button{display:none}"""
    cuerpo = guia().replace('<section id="guia-', '<section id="')
    Path(sys.argv[1]).write_text(f'<!DOCTYPE html><html lang="es"><meta charset="utf-8"><title>Guía de uso de HASIC</title><style>{estilo}</style>'
                                 f"<h1>Guía de uso de HASIC</h1>{cuerpo}</html>", encoding="utf-8")
