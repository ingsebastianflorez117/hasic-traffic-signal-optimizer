# HASIC Traffic Signal Optimizer

Herramienta de Análisis y Optimización de Intersecciones Semaforizadas para Colombia.

HASIC es una aplicación de escritorio en Python para dibujar una intersección, ingresar sus
volúmenes y obtener la matriz de conflictos, los entretiempos según RILSA, las fases, el ciclo y
los verdes. También diagnostica la geometría y la señalización, evalúa el plan que opera hoy y
exporta el informe a PDF y Excel.

![Dibujo de la intersección](docs/img/dibujo.png)

## Versión web

HASIC también funciona en el navegador, sin instalar nada y con el mismo motor de cálculo.

### Abrirla en su equipo, sin conexión

1. Descargue [`web/hasic.html`](web/hasic.html) (17 MB) con el botón **Download raw file** de GitHub.
2. Ábralo con doble clic. Use una versión reciente de Edge o Chrome.

Ese archivo contiene toda la aplicación. No necesita servidor, línea de comandos ni internet, y los
datos no salen del equipo. Lo que edite queda guardado en ese navegador; para conservar una copia use
**Archivo > Guardar archivo**.

El archivo `web/index.html` es el código fuente de la página y no abre con doble clic, porque los
navegadores no permiten cargar así sus demás archivos.

### Modificarla

El código fuente es HTML, CSS y JavaScript sin frameworks, en `web/`. Después de cambiarlo, o de
cambiar `src/hasic` o `data/`, vuelva a armarla. Solo este paso requiere Python e internet la primera
vez, para descargar unos 350 MB:

```bash
python web/construir.py                  # crea web/dist y web/hasic.html
python -m http.server -d web/dist 8000   # opcional: http://localhost:8000
```

Incluye Pyodide, NumPy, Matplotlib, Pillow, openpyxl, ReportLab y la letra Overpass. Sus licencias
quedan en `web/dist/python/licencias.txt` y dentro de `hasic.html`.

## Instalación de la versión de escritorio

Requiere Python 3.10 o posterior.

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # Linux y macOS
pip install -e .
```

## Uso

```bash
hasic                                             # abre la interfaz
hasic abrir data/interseccion_tipo.json           # abre un caso
hasic calcular data/interseccion_tipo.json --pdf informe.pdf --excel informe.xlsx
```

## Estructura del repositorio

| Carpeta | Contenido |
|---|---|
| `src/hasic/core/` | Modelo de datos y motor de cálculo |
| `src/hasic/gui/` | Interfaz gráfica |
| `src/hasic/web/` | Lo que la versión web usa de Python |
| `web/` | Código fuente de la página y `hasic.html`, lista para abrir |
| `src/hasic/utils/` | Figuras, tablas y exportación a PDF y Excel |
| `tests/` | Pruebas |
| `data/` | Casos de ejemplo |
| `docs/` | Documentación |

## Documentación

- [Manual de usuario](docs/manual_usuario.md)
- [Documentación técnica](docs/documentacion_tecnica.md): fórmulas, fuentes y límites
- [Caso de estudio](docs/caso_estudio.md)

## Base normativa

El diagnóstico y los tiempos de seguridad se contrastaron con el texto del Manual de Señalización
Vial de Colombia 2024. Cada resultado cita su numeral, y los valores que el Manual no fija indican
su otra fuente. Los umbrales están en
[`src/hasic/core/normativa.json`](src/hasic/core/normativa.json).

HASIC apoya el diseño, pero no reemplaza el criterio del ingeniero responsable ni la verificación
de los entretiempos en campo.

## Pruebas

```bash
pip install -e ".[dev]"
pytest
```

## Licencia

MIT. PySide6 se usa bajo LGPL.
