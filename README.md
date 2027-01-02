# HASIC Traffic Signal Optimizer

Herramienta de Análisis y Optimización de Intersecciones Semaforizadas para Colombia.

HASIC es una aplicación de escritorio en Python para dibujar una intersección, ingresar sus
volúmenes y obtener la matriz de conflictos, los entretiempos según RILSA, las fases, el ciclo y
los verdes. También diagnostica la geometría y la señalización, evalúa el plan que opera hoy y
exporta el informe a PDF y Excel, el planeamiento en PDF y el programa de señales `.sig` para PTV Vissim.

![Dibujo de la intersección](docs/img/dibujo.png)

## Versión web

HASIC también funciona en el navegador, sin instalar nada y con el mismo motor de cálculo.

### Abrirla en su equipo, sin conexión

1. Descargue [`web/hasic.html`](web/hasic.html) (17 MB) con el botón **Download raw file** de GitHub.
2. Ábralo con doble clic. Use una versión reciente de Edge o Chrome.

Ese archivo contiene toda la aplicación. No necesita servidor, línea de comandos ni internet, y los
datos no salen del equipo. Lo que edite queda guardado en ese navegador; para conservar una copia use
**Archivo > Guardar archivo**.

### Intersección compleja (editor geométrico)

El botón **Intersección compleja** de la barra superior abre el editor geométrico. El modo anterior
sigue igual en **Intersección sencilla**.

![Editor geométrico](docs/img/aceptacion_1b1/01_antes.png)

El botón **Guía** abre la [guía de uso](docs/guia_de_uso.md) al lado del dibujo, también sin conexión.

- De 2 a 8 accesos (6 por omisión) en cualquier ángulo, carriles mixtos, BRT (rojo) y bici (azul), cebras, islas, separadores y
  refugios, que se editan sobre el dibujo o con números.
- El proyecto es un JSON y es la única fuente de verdad. El SVG, los conflictos X y M, el diagnóstico,
  las fases, el ciclo y los verdes se obtienen de él.
- Al eliminar un carril o un acceso, pregunta qué hacer con sus movimientos y volúmenes, y recalcula todo.
- Los semáforos y la línea de parada se arrastran y cambian los entretiempos. **Medir** toma distancias sin tocar el proyecto.
- Se guarda y se abre como archivo `.json`, y se exporta a PDF y Excel con la tabla de conflictos por
  movimiento y tipo de usuario.

Forma general del archivo:

```json
{
  "project": {"name": "Mi cruce", "version": "2.0"},
  "intersections": [{
    "id": "I1", "type": "orthogonal", "level": 0,
    "accesses": [{
      "id": "N", "angle_deg": 90, "length_m": 45,
      "lanes": [{"index": 0, "direction": "in", "width_m": 3.5, "type": "brt", "movements": ["1"]}],
      "crosswalk": {"width_m": 4.0, "length_m": 19.5},
      "splitter_island": {"enabled": true, "length_m": 8.0, "width_m": 2.0},
      "volumes": {"brt": {"1": {"buses": 30, "phf": 1}}}
    }],
    "islands": [{"id": "IS1", "kind": "refuge", "shape": "ogive", "access": "N",
                 "station_m": 5.0, "lateral_m": 0.0, "length_m": 8.0, "width_m": 2.0}],
    "conflicts": []
  }],
  "connections": []
}
```

`conflicts` es un resultado: se escribe al guardar y se recalcula al abrir. El detalle está en el
[esquema JSON 2.0](docs/esquema_json_v2.md), las [reglas de X y M](docs/reglas_conflictos_v2.md) y la
[prueba de aceptación](docs/prueba_aceptacion_1c.md). Con `"type": "roundabout"` la intersección es una glorieta,
con semáforos o cediendo el paso; hay un caso en [`glorieta_semaforizada.json`](data/v2/glorieta_semaforizada.json).

### Respaldo

[`web/v1/hasic.html`](web/v1/hasic.html) es la versión 0.3.0, anterior al editor. También abre con doble
clic y sin conexión.

### Código fuente de la página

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
hasic calcular data/interseccion_tipo.json --pdf informe.pdf --excel informe.xlsx --sig programa.sig --planeamiento plan.pdf
```

## Estructura del repositorio

| Carpeta | Contenido |
|---|---|
| `src/hasic/core/` | Modelo de datos y motor de cálculo |
| `src/hasic/gui/` | Interfaz gráfica |
| `src/hasic/web/` | Lo que la versión web usa de Python |
| `web/` | Código fuente de la página y `hasic.html`, lista para abrir |
| `web/editor/` | Editor geométrico |
| `web/v1/` | Respaldo de la versión 0.3.0 |
| `src/hasic/utils/` | Figuras, tablas y exportación a PDF, Excel y `.sig` de Vissim |
| `tests/` | Pruebas |
| `data/` | Casos de ejemplo |
| `docs/` | Documentación |

## Documentación

- [Manual de usuario](docs/manual_usuario.md)
- [Documentación técnica](docs/documentacion_tecnica.md): fórmulas, fuentes y límites
- [Esquema JSON 2.0](docs/esquema_json_v2.md)
- [Reglas de los conflictos X y M](docs/reglas_conflictos_v2.md)
- Pruebas de aceptación: [Fase 1A](docs/prueba_aceptacion_1a.md), [1A.1](docs/prueba_aceptacion_1a1.md), [1A.2](docs/prueba_aceptacion_1a2.md), [1B, glorieta](docs/prueba_aceptacion_1b.md), [1B.1, reactividad y semáforos](docs/prueba_aceptacion_1b1.md), [1C, glorietas según la norma](docs/prueba_aceptacion_1c.md) y [1C.1, distancia al anillo](docs/prueba_aceptacion_1c1.md)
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
