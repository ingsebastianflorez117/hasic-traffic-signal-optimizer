"""Exportación a Excel: una hoja por tema."""

from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ..core.motor import PlanEvaluado, Resultado
from . import graficos, tablas

_TITULO = PatternFill("solid", fgColor="1F4E5F")
_FONDO = {
    "X": "F4C7C3", "I": "F4C7C3", "M": "FCE8B2", "D": "CDE8E8", "P": "FCE8B2", "—": "E6E8EB",
    "No cumple": "F4C7C3", "Advertencia": "FCE8B2", "Cumple": "CFE8D5",
}
_BORDE = Border(*(Side(style="thin", color="D9DDE2"),) * 4)

HOJAS_CONTRASTE = {  # Excel admite 31 caracteres
    "Las mismas fases con los dos métodos de capacidad": "IT Métodos de capacidad",
    "Flujo de saturación por carril": "IT Flujo de saturación",
    "Intervalo de cambio por acceso": "IT Intervalo de cambio",
    "Cola en un ciclo promedio": "IT Cola por ciclo",
    "Demora por acceso": "Demora por acceso",
}


def exportar_excel(res: Resultado, ruta, ev: PlanEvaluado | None = None) -> None:
    ev = ev or res.optimo
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Resumen"
    _resumen(hoja, res, ev)

    _hoja(libro, "Volúmenes", tablas.volumenes(res))
    _hoja(libro, "Peatones", tablas.peatones(res))
    _hoja(libro, "Conflictos", tablas.matriz_conflictos(res), indice="Grupo",
          nota=tablas.nota_matriz(res))
    if res.inter.complejo:
        if not (postes := tablas.semaforos(res)).empty:
            _hoja(libro, "Semáforos", postes)
        _hoja(libro, "Conflictos X, M y D", tablas.puntos_conflicto(res), nota=tablas.nota_puntos(res))
        _hoja(libro, "Resumen X, M y D", tablas.resumen_puntos(res), nota=tablas.nota_puntos(res))
        _hoja(libro, "X, M y D entre grupos", tablas.puntos_entre_grupos(res), indice="Grupo")
        if res.geo.anillo:
            _hoja(libro, "Movimientos rotacionales", tablas.movimientos_rotacionales(res))
            _hoja(libro, "Entrecruzamiento", tablas.entrecruzamiento(res), nota=tablas.NOTA_SECCIONES)
        _hoja(libro, "Conflictos por usuario", tablas.conflictos_por_usuario(res))
        _hoja(libro, "Vehículo y peatón", tablas.puntos_conflicto(res, ("peatonal", "proximidad")))
    con_semaforos = not (ev and ev.sin_semaforos)
    if con_semaforos:
        _hoja(libro, "Entretiempos", tablas.matriz_entretiempos(res), indice="Despeja \\ Entra",
              nota="Segundos entre el fin del verde de la fila y el inicio del verde de la columna.")
        _hoja(libro, "Cálculo entretiempos", tablas.detalle_entretiempos(res, todos=True))
    nota_bici = tablas.NOTA_BICI if res.inter.complejo else None
    _hoja(libro, "Carriles", tablas.carriles(res), nota=nota_bici)
    if ev:
        if con_semaforos:
            _hoja(libro, "Planeamiento", tablas.planeamiento(res, ev),
                  nota=f"Ciclo total: {ev.plan.ciclo:.0f} s")
            _hoja(libro, "Grupos", tablas.grupos(res, ev))
        _hoja(libro, "Desempeño", tablas.desempeno(res, ev), nota=nota_bici)
        if res.inter.complejo:
            _hoja(libro, "Desglose de la demora", tablas.desglose_demora(res, ev),
                  nota=f"{tablas.explicar_nivel(res, ev)} {tablas.nota_demora(res)}")
            if not (ceden := tablas.entradas_cediendo(res, ev)).empty:
                _hoja(libro, "Entradas que ceden", ceden, nota=tablas.nota_demora(res))
            if con_semaforos:
                _hoja(libro, "Demora por fase", tablas.demora_por_fase(res, ev))
            _hoja(libro, "Demora por movimiento", tablas.demora_por_movimiento(res, ev))
    for s in tablas.contraste(res, ev):
        _hoja(libro, HOJAS_CONTRASTE[s.titulo], s.tabla, nota=s.nota)
    _hoja(libro, "Alternativas", tablas.alternativas(res))
    _hoja(libro, "Diagnóstico", tablas.hallazgos(res.geometria + (ev.hallazgos if ev else [])))

    figuras = libro.create_sheet("Figuras")
    fila = 1
    lista = [graficos.figura_planta(res.geo, res.puntos)]
    if ev and con_semaforos:
        lista += [graficos.figura_fases(res, ev), graficos.figura_tiempos(res, ev)]
    for fig in lista:
        memoria = io.BytesIO()
        fig.savefig(memoria, format="png", dpi=110)
        imagen = Image(memoria)
        figuras.add_image(imagen, f"A{fila}")
        fila += int(imagen.height / 20) + 2
    libro.save(ruta)


def _resumen(hoja, res: Resultado, ev) -> None:
    i = res.inter
    filas = [
        ("Intersección", i.nombre), ("Ciudad", i.ciudad), ("Analista", i.analista),
        ("Fecha", i.fecha), ("Periodo", i.periodo), ("Notas", i.notas),
    ]
    if ev and ev.sin_semaforos:
        filas += [
            ("Control", "Sin semáforos: todas las entradas ceden el paso"),
            ("Saturación crítica", round(ev.saturacion, 2)),
            ("Demora media (s/veh)", round(ev.demora, 1)), ("Nivel de servicio", ev.nivel),
        ]
    elif ev:
        filas += [
            ("Ciclo (s)", ev.plan.ciclo), ("Número de fases", len(ev.plan.fases)),
            ("Factor de carga Y", round(ev.plan.carga_total, 3)),
            ("Tiempo perdido L (s)", ev.plan.tiempo_perdido),
            ("Saturación crítica", round(ev.saturacion, 2)),
            ("Demora media (s/veh)", round(ev.demora, 1)), ("Nivel de servicio", ev.nivel),
        ]
    else:
        filas.append(("Plan", "No se encontró un plan que cumpla los mínimos."))
    for f, (k, v) in enumerate(filas, 1):
        hoja.cell(f, 1, k).font = Font(bold=True)
        hoja.cell(f, 2, _seguro(v)).alignment = Alignment(wrap_text=True, horizontal="left")
    hoja.column_dimensions["A"].width = 26
    hoja.column_dimensions["B"].width = 70


def _hoja(libro, nombre, tabla, indice=None, nota=None) -> None:
    hoja = libro.create_sheet(nombre)
    if indice:
        tabla = tabla.reset_index(names=indice)
    for c, col in enumerate(tabla.columns, 1):
        celda = hoja.cell(1, c, str(col))
        celda.font, celda.fill = Font(bold=True, color="FFFFFF"), _TITULO
        celda.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        largo = max([len(str(col)) * 0.7] + [len(str(v)) for v in tabla[col]])
        hoja.column_dimensions[get_column_letter(c)].width = min(60, max(9, largo + 2))
    for f, fila in enumerate(tabla.itertuples(index=False), 2):
        for c, v in enumerate(fila, 1):
            celda = hoja.cell(f, c, _seguro(v))
            celda.border = _BORDE
            celda.alignment = Alignment(wrap_text=True, vertical="top")
            if v in _FONDO and not str(tabla.columns[c - 1]).startswith("Nivel"):
                celda.fill = PatternFill("solid", fgColor=_FONDO[v])
    hoja.freeze_panes = "B2"
    if nota:
        hoja.cell(len(tabla) + 3, 1, nota).font = Font(italic=True)


def _seguro(v):
    """Evita que un texto del usuario que empiece por '=' se lea como fórmula."""
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "@") else v
