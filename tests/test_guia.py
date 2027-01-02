"""La guía de uso solo nombra controles que existen, y sus enlaces, figuras y ejemplos están completos."""

import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "web"))

from guia import ancla, guia

TEXTO = (RAIZ / "docs/guia_de_uso.md").read_text(encoding="utf-8")
# En negrita que no son nombres de la pantalla, sino énfasis o acciones.
ENFASIS = {"desde donde llegan", "entrada", "salida", "Clic derecho", "Por el separador.", "Junto al andén.", "Junto a la cebra.",
           "Carril de bicicletas en la calzada.", "por hora", "No cambia la capacidad del carril", "Qué cambia", "Barra superior.",
           "Pestañas de datos.", "Elemento elegido.", "Resumen.", "Pestañas de resultados.", "Dibujo.",
           "No cambia el verde ni reduce la capacidad de los giros", "de la salida"}


def test_los_nombres_en_negrita_estan_en_la_pantalla():
    fuentes = [RAIZ / "web/index.html", *(p for p in (RAIZ / "web").glob("*.js")), *(RAIZ / "web/editor").glob("*.js")]
    pantalla = " ".join(p.read_text(encoding="utf-8") for p in fuentes)
    pantalla = re.sub(r"</?span[^>]*>", "", pantalla)
    pantalla = re.sub(r"\$\{LADO_SENDA[^}]*\}|\$\{n\}", "la entrada", pantalla)
    plano = re.sub(r"\s+", " ", TEXTO)
    armados = {"+ Mixto", "+ BRT", "+ Bici", "+ Isla", "+ Separador", "+ Refugio", "Agregar acceso a 60°"}  # `+ ${n}`
    faltan = [n for n in dict.fromkeys(re.findall(r"\*\*(.+?)\*\*", plano))
              if n not in ENFASIS | armados and n not in pantalla]
    assert not faltan


def test_enlaces_figuras_y_ejemplos():
    titulos = {ancla(t) for t in re.findall(r"^#+ (.*)$", TEXTO, re.MULTILINE)}
    assert set(re.findall(r"\]\(#([^)]+)\)", TEXTO)) <= titulos
    lugares = re.search(r"LUGAR_EN_GUIA = \{(.*?)\}", (RAIZ / "web/guia.js").read_text(encoding="utf-8"), re.DOTALL)[1]
    assert set(re.findall(r"'([^']+)'", lugares)) <= titulos
    for ruta in re.findall(r"\]\(([\w./]+)\)", TEXTO):
        assert (RAIZ / "docs" / ruta).exists(), ruta
    for nombre in re.findall(r"<!-- abrir: (\w+) -->", TEXTO):
        assert (RAIZ / "data/v2" / f"{nombre}.json").exists(), nombre
    pagina = guia()
    assert pagina.count("<section") == pagina.count("</section>") and "**" not in pagina and "](" not in pagina
