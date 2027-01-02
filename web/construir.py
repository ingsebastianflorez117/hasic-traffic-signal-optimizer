"""Arma la versión web de HASIC en web/dist: python web/construir.py

La página no descarga nada de otros sitios. Este programa toma Python para navegador (Pyodide) y
las bibliotecas, y los deja como archivos corrientes: el código como texto dentro de JSON y los
módulos compilados como .wasm. La primera vez baja unos 350 MB a web/.cache.

También arma web/hasic.html: la aplicación completa en un solo archivo, que abre con doble clic y sin
conexión.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

from guia import guia

WEB = Path(__file__).resolve().parent
RAIZ = WEB.parent
CACHE, DIST = WEB / ".cache", WEB / "dist"
PYODIDE = "0.28.3"
URL = f"https://github.com/pyodide/pyodide/releases/download/{PYODIDE}/pyodide-{PYODIDE}.tar.bz2"
NUCLEO = ["pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "pyodide-lock.json",
          "python_stdlib.zip"]
# Paquetes de Pyodide y de PyPI que lleva cada grupo. La página carga los grupos en este orden.
GUIONES = ("app.js", "editor/inspector.js", "editor/paneles.js", "editor/plano.js", "editor/impacto.js",
           "editor/medir.js", "editor/modo.js",
           "guia_texto.js", "guia.js", "inicio.js")
TEXTO_GUIA = "guia_texto.js"  # se genera de docs/guia_de_uso.md
GRUPOS = {
    "calculo": (["numpy"], []),
    "figuras": (["matplotlib", "contourpy", "cycler", "kiwisolver", "packaging", "pillow",
                 "pyparsing", "python-dateutil", "six"], []),
    "informes": ([], ["openpyxl==3.1.5", "et_xmlfile==2.0.0", "reportlab==4.4.3",
                      "charset_normalizer==3.4.3"]),
}
SOBRAN = ("/tests/", "/_pyinstaller/", "numpy/f2py/", "numpy/distutils/", "numpy/typing/",
          "/sphinxext/", "/backends/web_backend/", "/backends/qt_editor/", "pydoc_data/",
          "ensurepip/", "unittest/", ".dist-info/")
FUENTES = ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")


def descargar() -> tuple[Path, Path]:
    pyodide, pypi = CACHE / "pyodide", CACHE / "pypi"
    if not all((pyodide / n).exists() for n in NUCLEO):
        CACHE.mkdir(exist_ok=True)
        archivo = CACHE / "pyodide.tar.bz2"
        print("Descargando", URL)
        urllib.request.urlretrieve(URL, archivo)
        nombres = tuple(p.replace("-", "_") + "-" for g, _ in GRUPOS.values() for p in g)
        with tarfile.open(archivo) as tar:
            for m in tar:
                n = Path(m.name).name
                if n in NUCLEO or (n.endswith(".whl") and n.startswith(nombres)):
                    tar.extract(m, CACHE, filter="data")
        archivo.unlink()
    if not pypi.exists():
        subprocess.run([sys.executable, "-m", "pip", "download", "-q", "--no-deps",
                        "--only-binary=:all:", "--platform", "any", "--python-version", "3.13",
                        "-d", str(pypi), *(p for _, g in GRUPOS.values() for p in g)], check=True)
    return pyodide, pypi


def licencias(ruedas: list[Path]) -> str:
    """Textos de licencia de las bibliotecas que se distribuyen con la página."""
    partes = [(f"Pyodide {PYODIDE}: MPL-2.0, https://github.com/pyodide/pyodide\n"
              "Biblioteca estándar de Python: PSF-2.0, https://docs.python.org/3/license.html")]
    for rueda in ruedas:
        with zipfile.ZipFile(rueda) as z:
            for n in z.namelist():
                nombre = Path(n).name.upper()
                if ".dist-info/" in n and nombre.startswith(("LICENSE", "LICENCE", "COPYING")):
                    texto = z.read(n).decode("utf-8", "replace").strip()
                    partes.append(f"{rueda.name.split('-')[0]}: {Path(n).name}\n\n{texto}")
    partes.append("Overpass (letra)\n\n" + (WEB / "fuentes/OFL.txt").read_text(encoding="utf-8"))
    return f"\n\n{'=' * 80}\n\n".join(partes) + "\n"


def empacar(ruedas: list[Path]) -> dict:
    """Separa el código (texto) de los módulos compilados y las fuentes (archivos)."""
    textos, archivos = {}, {}
    for rueda in ruedas:
        with zipfile.ZipFile(rueda) as z:
            for n in z.namelist():
                if any(s in f"/{n}" for s in SOBRAN) or "_tests." in n:
                    continue
                if n.endswith((".py", "/matplotlibrc")):
                    textos[n] = z.read(n).decode("utf-8")
                elif n.endswith(".so"):
                    destino = f"modulos/{n.split('.')[0].replace('/', '.')}.wasm"
                    escribir(DIST / "python" / destino, z.read(n))
                    archivos[n] = destino
                elif n.endswith(FUENTES):
                    destino = f"fuentes/{Path(n).name}"
                    escribir(DIST / "python" / destino, z.read(n))
                    archivos[n] = destino
    return {"textos": textos, "archivos": archivos}


def escribir(ruta: Path, datos: bytes) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(datos)


def escribir_json(ruta: Path, datos) -> None:
    escribir(ruta, json.dumps(datos, ensure_ascii=False).encode("utf-8"))


def archivo_unico() -> None:
    """Junta web/dist en web/hasic.html."""
    indice, cuerpo = {}, bytearray()
    for p in [DIST / "trabajador.js", *sorted((DIST / "python").rglob("*"))]:
        if p.is_file():
            datos = p.read_bytes()
            indice[p.relative_to(DIST).as_posix()] = [len(cuerpo), len(datos)]
            cuerpo += datos
    cabeza = json.dumps(indice).encode()
    paquete = gzip.compress(len(cabeza).to_bytes(4, "little") + cabeza + cuerpo, 9, mtime=0)

    def leer(nombre):
        texto = (DIST / nombre if nombre == TEXTO_GUIA else WEB / nombre).read_text(encoding="utf-8")
        if "</script" in texto:
            raise SystemExit(f"{nombre}: no puede contener el cierre de una etiqueta script.")
        return texto

    def letra(m):
        datos = base64.b64encode((WEB / m[1]).read_bytes()).decode()
        return f"url(data:font/woff2;base64,{datos})"

    estilo = re.sub(r"url\((fuentes/[^)]+)\)", letra, (WEB / "app.css").read_text(encoding="utf-8"))
    guiones = (f'<script type="text/plain" id="arranque">\n{leer("arranque.js")}</script>\n'
               f'<script type="text/plain" id="paquete">{base64.b64encode(paquete).decode()}</script>\n'
               + "\n".join(f"<script>\n{leer(n)}</script>" for n in ("local.js", *GUIONES)))
    pagina = (WEB / "index.html").read_text(encoding="utf-8")
    for marca, nuevo in (('<link rel="stylesheet" href="app.css">', f"<style>\n{estilo}</style>"),
                         ("\n".join(f'<script src="{n}"></script>' for n in GUIONES), guiones)):
        if marca not in pagina:
            raise SystemExit(f"index.html ya no contiene {marca}")
        pagina = pagina.replace(marca, nuevo)
    escribir(WEB / "hasic.html", pagina.encode("utf-8"))
    print(f"{WEB / 'hasic.html'}: {len(pagina) / 1e6:.0f} MB")


def main() -> None:
    pyodide, pypi = descargar()
    shutil.rmtree(DIST, ignore_errors=True)
    python = DIST / "python"
    letras = [f"fuentes/{p.name}" for p in sorted((WEB / "fuentes").iterdir())]
    escribir(DIST / TEXTO_GUIA, f"const GUIA = {json.dumps(guia(), ensure_ascii=False)};\n".encode())
    for n in ("index.html", "app.css", *(g for g in GUIONES if g != TEXTO_GUIA), "trabajador.js", *letras):
        escribir(DIST / n, (WEB / n).read_bytes())
    for n in NUCLEO[:4]:
        escribir(python / n, (pyodide / n).read_bytes())
    escribir_json(python / "biblioteca.json", empacar([pyodide / NUCLEO[4]]))

    candado = json.loads((pyodide / "pyodide-lock.json").read_text())["packages"]
    todas = []
    for grupo, (de_pyodide, de_pypi) in GRUPOS.items():
        ruedas = []
        for p in de_pyodide:
            rueda = pyodide / candado[p]["file_name"]
            if hashlib.sha256(rueda.read_bytes()).hexdigest() != candado[p]["sha256"]:
                raise SystemExit(f"{rueda.name}: la descarga está dañada. Borre {CACHE}.")
            ruedas.append(rueda)
        for p in de_pypi:
            nombre, version = p.split("==")
            ruedas.append(next(pypi.glob(f"{nombre}-{version}-*.whl")))
        escribir_json(python / f"{grupo}.json", empacar(ruedas))
        todas += ruedas
    escribir(python / "licencias.txt", licencias(todas).encode("utf-8"))

    fuente = RAIZ / "src"
    hasic = {str(p.relative_to(fuente).as_posix()): p.read_text(encoding="utf-8")
             for p in sorted((fuente / "hasic").rglob("*")) if p.suffix in (".py", ".json")}
    ejemplos = {p.stem: p.read_text(encoding="utf-8") for p in sorted((RAIZ / "data").rglob("*.json"))}
    escribir_json(python / "hasic.json", {"textos": hasic, "archivos": {}, "ejemplos": ejemplos})

    tamanos = {str(p.relative_to(python).as_posix()): p.stat().st_size
               for p in sorted(python.rglob("*")) if p.is_file()}
    escribir_json(python / "tamanos.json", tamanos)
    print(f"{DIST}: {sum(tamanos.values()) / 1e6:.0f} MB")
    archivo_unico()


if __name__ == "__main__":
    main()
