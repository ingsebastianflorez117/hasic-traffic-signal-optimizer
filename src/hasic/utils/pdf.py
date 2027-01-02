"""Informe técnico en PDF."""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .. import __version__
from ..core.motor import PlanEvaluado, Resultado
from . import graficos, tablas

_AZUL = colors.HexColor("#1F4E5F")
_FONDO = {
    "X": "#F4C7C3", "I": "#F4C7C3", "M": "#FCE8B2", "D": "#CDE8E8", "P": "#FCE8B2", "—": "#E6E8EB",
    "No cumple": "#F4C7C3", "Advertencia": "#FCE8B2", "Cumple": "#CFE8D5",
}
_base = getSampleStyleSheet()
_T1 = ParagraphStyle("t1", parent=_base["Title"], textColor=_AZUL, alignment=0, fontSize=18)
_T2 = ParagraphStyle("t2", parent=_base["Heading2"], textColor=_AZUL)
_TXT = ParagraphStyle("txt", parent=_base["BodyText"], fontSize=9, leading=12)
_CELDA = ParagraphStyle("celda", parent=_TXT, fontSize=7, leading=8.5)
_CAB = ParagraphStyle("cab", parent=_CELDA, textColor=colors.white, fontName="Helvetica-Bold")


def exportar_pdf(res: Resultado, ruta, ev: PlanEvaluado | None = None) -> None:
    ev = ev or res.optimo
    hoja = landscape(letter)
    doc = SimpleDocTemplate(
        str(ruta), pagesize=hoja, title=f"Informe semafórico: {res.inter.nombre}",
        leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm,
    )
    ancho = hoja[0] - 3.2 * cm
    i = res.inter
    e = [Paragraph(escape(i.nombre), _T1)]
    datos = [("Ciudad", i.ciudad), ("Analista", i.analista), ("Fecha", i.fecha),
             ("Periodo", i.periodo)]
    e.append(Paragraph(
        " &nbsp;·&nbsp; ".join(f"<b>{k}:</b> {escape(v)}" for k, v in datos if v), _TXT))
    if i.notas:
        e.append(Paragraph(escape(i.notas), _TXT))
    if ev and ev.sin_semaforos:
        e.append(Paragraph(
            "Glorieta sin semáforos: todas las entradas ceden el paso. " + escape(tablas.explicar_nivel(res, ev)), _TXT))
    elif ev:
        e.append(Paragraph(
            f"El plan tiene {len(ev.plan.fases)} fases y un ciclo de {ev.plan.ciclo:.0f} s. "
            f"El carril más cargado llega a una saturación de {ev.saturacion:.2f} y la demora "
            f"media es de {ev.demora:.1f} s por vehículo, nivel de servicio {ev.nivel}.", _TXT))
    else:
        e.append(Paragraph(
            "No se encontró un plan que cumpla todos los mínimos con los datos ingresados.", _TXT))
    e += [Spacer(1, 6), _figura(graficos.figura_planta(res.geo, res.puntos), 14.2 * cm),
          PageBreak()]
    if ev and not ev.sin_semaforos:
        e += _seccion("Diagrama de fases", _figura(graficos.figura_fases(res, ev), ancho, 15 * cm))
        e += _seccion("Diagrama de tiempos", _figura(graficos.figura_tiempos(res, ev), ancho, 13 * cm))
        e += _seccion("Planeamiento por fase", _tabla(tablas.planeamiento(res, ev), ancho, {1: 3}))
        e += _seccion("Tiempos por grupo semafórico", _tabla(tablas.grupos(res, ev), ancho, {1: 3}))
    if ev:
        e += _seccion("Capacidad y nivel de servicio", _tabla(tablas.desempeno(res, ev), ancho))
        if res.inter.complejo:
            e += _seccion("Desglose de la demora por carril", Paragraph(tablas.explicar_nivel(res, ev), _TXT),
                          _tabla(tablas.desglose_demora(res, ev), ancho, {1: 1.6}), Paragraph(tablas.nota_demora(res), _TXT))
            if not (ceden := tablas.entradas_cediendo(res, ev)).empty:
                e += _seccion("Entradas que ceden el paso: aceptación de brechas", _tabla(ceden, ancho))
            if not ev.sin_semaforos:
                e += _seccion("Demora por fase", _tabla(tablas.demora_por_fase(res, ev), ancho / 2))
            e += _seccion("Demora por movimiento", _tabla(tablas.demora_por_movimiento(res, ev), ancho / 1.6))
    if partes := tablas.contraste(res, ev):
        e.append(Paragraph("Contraste con Ingeniería de Tránsito", _T1))
        for s in partes:
            e += _seccion(s.titulo, Paragraph(escape(s.nota), _TXT), Spacer(1, 4), _tabla(s.tabla, ancho, {0: 1.3}))
    e += _seccion("Alternativas evaluadas", _tabla(tablas.alternativas(res), ancho, {9: 6}))
    e += _seccion(
        "Matriz de conflictos",
        Paragraph(tablas.nota_matriz(res), _TXT),
        _tabla(tablas.matriz_conflictos(res).reset_index(names="Grupo"), ancho),
    )
    if res.inter.complejo:
        if not (postes := tablas.semaforos(res)).empty:
            e += [Paragraph("Semáforos y líneas de parada", _T2), _tabla(postes, ancho, {3: 2, 6: 1.6}), Spacer(1, 8)]
        e += _seccion("Conflictos por tipo de usuario",
                      _tabla(tablas.conflictos_por_usuario(res), ancho))
        e += _seccion("Puntos X, M y D entre grupos",
                      _tabla(tablas.puntos_entre_grupos(res).reset_index(names="Grupo"), ancho))
        if res.geo.anillo:
            e += _seccion("Tramos de entrecruzamiento", Paragraph(tablas.NOTA_SECCIONES, _TXT),
                          _tabla(tablas.entrecruzamiento(res), ancho))
            e += _seccion("Movimientos rotacionales y equivalentes RILSA",
                          _tabla(tablas.movimientos_rotacionales(res), ancho, {0: 1.4}))
        e += _seccion("Resumen de puntos de conflicto", _tabla(tablas.resumen_puntos(res), ancho / 2))
        e += [Paragraph("Puntos de conflicto X, M y D", _T2), Paragraph(tablas.nota_puntos(res), _TXT),
            _tabla(tablas.puntos_conflicto(res), ancho, {10: 1.6}), Spacer(1, 8)]
    if not (ev and ev.sin_semaforos):
        e += _seccion(
            "Matriz de entretiempos (s)",
            Paragraph("La fila despeja y la columna entra.", _TXT),
            _tabla(tablas.matriz_entretiempos(res).reset_index(names="Grupo"), ancho),
        )
        e += [Paragraph("Cálculo del entretiempo que rige en cada par", _T2),
              _tabla(tablas.detalle_entretiempos(res), ancho, {2: 1.7})]
    e += [Paragraph("Volúmenes vehiculares", _T2), _tabla(tablas.volumenes(res), ancho)]
    if not (peat := tablas.peatones(res)).empty:
        e += _seccion("Cruces peatonales", _tabla(peat, ancho))
    nota = [Paragraph(tablas.NOTA_BICI, _TXT)] if res.inter.complejo else []
    e += _seccion("Carga por carril", *nota, _tabla(tablas.carriles(res), ancho))
    e += [Paragraph("Diagnóstico normativo", _T2),
          _tabla(tablas.hallazgos(res.geometria + (ev.hallazgos if ev else [])), ancho,
                 {1: 1.4, 2: 1.8, 3: 4, 4: 4})]
    doc.build(e, onFirstPage=_pie, onLaterPages=_pie)


def _pie(lienzo, doc) -> None:
    lienzo.setFont("Helvetica", 7)
    lienzo.setFillColor(colors.HexColor("#59636e"))
    lienzo.drawString(1.6 * cm, 0.8 * cm, f"HASIC {__version__}")
    lienzo.drawRightString(doc.pagesize[0] - 1.6 * cm, 0.8 * cm, f"Página {doc.page}")


def _seccion(titulo, *contenido) -> list:
    return [KeepTogether([Paragraph(titulo, _T2), *contenido]), Spacer(1, 8)]


def _figura(fig, ancho, alto_max=None) -> Image:
    memoria = io.BytesIO()
    fig.savefig(memoria, format="png", dpi=170)
    w, h = fig.get_size_inches()
    alto = ancho * h / w
    if alto_max and alto > alto_max:
        ancho, alto = alto_max * w / h, alto_max
    return Image(memoria, ancho, alto)


def _tabla(df, ancho, pesos=None) -> Table:
    pesos = pesos or {}
    p = [pesos.get(c, 1) for c in range(len(df.columns))]
    filas = [[Paragraph(escape(str(c)), _CAB) for c in df.columns]]
    filas += [[Paragraph(escape(str(v)), _CELDA) for v in f] for f in df.itertuples(index=False)]
    estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), _AZUL), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D9DDE2")),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]
    for r, f in enumerate(df.itertuples(index=False), 1):
        for c, v in enumerate(f):
            if v in _FONDO and not str(df.columns[c]).startswith("Nivel"):
                estilo.append(("BACKGROUND", (c, r), (c, r), colors.HexColor(_FONDO[v])))
    return Table(filas, [ancho * x / sum(p) for x in p], repeatRows=1, style=TableStyle(estilo))
