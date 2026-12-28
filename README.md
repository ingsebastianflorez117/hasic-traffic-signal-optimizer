# HASIC Traffic Signal Optimizer

Herramienta de Análisis y Optimización de Intersecciones Semaforizadas para Colombia.

HASIC es una aplicación de escritorio en Python para dibujar una intersección, ingresar sus
volúmenes y obtener la matriz de conflictos, los entretiempos según RILSA, las fases, el ciclo y
los verdes. También diagnostica la geometría y la señalización, evalúa el plan que opera hoy y
exporta el informe a PDF y Excel.

![Dibujo de la intersección](docs/img/dibujo.png)

## Instalación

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
| `src/hasic/utils/` | Figuras, tablas y exportación a PDF y Excel |
| `tests/` | Pruebas |
| `data/` | Casos de ejemplo |
| `docs/` | Documentación |

## Documentación

- [Manual de usuario](docs/manual_usuario.md)
- [Documentación técnica](docs/documentacion_tecnica.md): fórmulas, fuentes y límites
- [Caso de estudio](docs/caso_estudio.md)

## Estado de la verificación normativa

Los umbrales del diagnóstico salen de guías colombianas que citan el Manual de Señalización Vial y
de los textos de referencia. Cada uno indica su fuente, y los que aún no se han leído en el texto
del Manual 2024 aparecen marcados como «por contrastar». Están en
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
