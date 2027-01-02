"""Planeamiento semafórico en PDF, con el orden y los cuadros de los que usa Bogotá.

Lleva la ficha, el esquema con los grupos de señales, las matrices de conflictos y de tiempos intermedios, el programa
de señales y las fases. No lleva escudos, firmas ni vistos buenos: es un borrador para revisión.
"""

from __future__ import annotations

import io
import math
import re

from matplotlib.figure import Figure
from matplotlib.patches import Circle, Rectangle
from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from .. import __version__
from ..core.conflictos import INCOMPATIBLE
from ..core.modelo import ErrorDeDatos
from . import graficos
from .planta import INTERMITENTE, linea_de_cruce
from .vissim import GrupoSig, fijos, grupos_nuevos, siempre_verde

ANCHO, ALTO = landscape(letter)
IZQ, DER = 1.4 * cm, ANCHO - 1.4 * cm
CABEZA, PIE = ALTO - 1.5 * cm, 3.1 * cm  # alto de las líneas que limitan el contenido
VERDE, AMARILLO, ROJO, GRIS = HexColor("#2e9e44"), HexColor("#f2c230"), HexColor("#c62828"), HexColor("#d9dce0")
N, B = "Helvetica", "Helvetica-Bold"
AVISO = "Borrador generado por HASIC para revisión. No es un documento oficial ni tiene aprobación de la autoridad de tránsito."


def partes_del_nombre(nombre: str) -> tuple[str, str]:
    """(número externo, dirección): "3290 KR 81A x CL 59 S" es el externo 3290."""
    m = re.match(r"\s*(\d{1,9}(?:-\w)?)\b[\s:.-]*(.*)", nombre)
    return (m[1], m[2] or nombre) if m else ("", nombre)


def exportar_planeamiento(res, ruta, ev=None) -> None:
    ev = ev or res.optimo
    if not ev or not ev.plan.fases:
        raise ErrorDeDatos("No hay un plan con semáforos para el planeamiento.")
    externo, _ = partes_del_nombre(res.inter.nombre)
    lista, marca = grupos_nuevos(res), f"_{externo}" if externo else ""
    hojas = [
        ("Planeamiento semafórico", lambda c: _ficha(c, res, ev, lista)),
        ("Mapa", lambda c: _mapa(c, res, lista)),
        (f"Datos relevantes de seguridad \\ Matriz de conflictos MC{marca}", lambda c: _conflictos(c, res, lista)),
        (f"Datos relevantes de seguridad \\ Matriz de tiempos intermedios MI{marca}", lambda c: _intermedios(c, res, lista)),
        (f"Programas de señal \\ PS_1{marca}", lambda c: _programa(c, res, ev, lista, marca)),
        ("Definición y secuencia de las fases", lambda c: _fases(c, res, ev)),
    ]
    c = Canvas(str(ruta), pagesize=(ANCHO, ALTO))
    c.setTitle(f"Planeamiento semafórico: {res.inter.nombre}")
    for k, (titulo, dibujar) in enumerate(hojas, 1):
        _marco(c, res, titulo, f"Hoja {k} de {len(hojas)}")
        dibujar(c)
        c.showPage()
    c.save()


# --- trazos comunes ------------------------------------------------------------------
def _texto(c, x, y, s, tam=8.0, letra=N, lado="izq", ancho=None) -> None:
    """Texto en una línea. Si no cabe en `ancho` se reduce y, de ser necesario, se corta."""
    s = str(s)
    if ancho:
        while tam > 5.5 and stringWidth(s, letra, tam) > ancho:
            tam -= 0.25
        if stringWidth(s, letra, tam) > ancho:
            while s and stringWidth(s + "...", letra, tam) > ancho:
                s = s[:-1]
            s += "..."
    c.setFont(letra, tam)
    {"izq": c.drawString, "der": c.drawRightString, "cen": c.drawCentredString}[lado](x, y, s)


def _cuadro(c, x, y, anchos, filas, alto=15.0, tam=8.0, letra=N, cabeza=True, lados=None) -> float:
    """Tabla con la esquina superior izquierda en (x, y). Devuelve la altura de su borde inferior."""
    c.setLineWidth(0.5)
    for i, fila in enumerate(filas):
        cx, base = x, y - (i + 1) * alto
        for j, (w, v) in enumerate(zip(anchos, fila)):
            c.rect(cx, base, w, alto)
            lado = (lados or {}).get(j, "cen")
            px = {"izq": cx + 3, "cen": cx + w / 2, "der": cx + w - 3}[lado]
            _texto(c, px, base + (alto - tam * 0.7) / 2, v, tam, B if cabeza and i == 0 else letra, lado, w - 5)
            cx += w
    return y - len(filas) * alto


def _marco(c, res, titulo, hoja) -> None:
    i = res.inter
    externo, direccion = partes_del_nombre(i.nombre)
    c.setLineWidth(0.5)
    c.line(IZQ, CABEZA, DER, CABEZA)
    _texto(c, IZQ, CABEZA + 5, i.ciudad or "Planeamiento semafórico", 8, "Helvetica-BoldOblique")
    _texto(c, DER, CABEZA + 5, hoja, 8, "Helvetica-BoldOblique", "der")
    _texto(c, IZQ, CABEZA - 18, titulo, 12, B, ancho=DER - IZQ)
    anchos = [x * (DER - IZQ) for x in (0.08, 0.17, 0.08, 0.37, 0.08, 0.22)]
    filas = [("Externo:", externo or "Sin número", "Dirección:", direccion, "Fecha:", i.fecha),
             ("Encargado:", i.analista, "Periodo:", i.periodo, "Versión:", f"HASIC {__version__}")]
    base = PIE - 6
    for f, fila in enumerate(filas):
        x = IZQ
        for j, (w, v) in enumerate(zip(anchos, fila)):
            c.rect(x, base - (f + 1) * 16, w, 16)
            _texto(c, x + 3, base - (f + 1) * 16 + 5, v, 7.5, N if j % 2 else B, ancho=w - 6)
            x += w
    _texto(c, IZQ, base - 2 * 16 - 10, AVISO, 6.5, "Helvetica-Oblique")


def _imagen(c, fig, x, y, ancho, alto, dpi=190) -> None:
    """Figura centrada en el rectángulo cuya esquina inferior izquierda es (x, y)."""
    memoria = io.BytesIO()
    fig.savefig(memoria, format="png", dpi=dpi)
    w, h = fig.get_size_inches()
    k = min(ancho / w, alto / h)
    c.drawImage(ImageReader(memoria), x + (ancho - w * k) / 2, y + (alto - h * k) / 2, w * k, h * k)


# --- hojas -----------------------------------------------------------------------------
def _clase(grupo) -> str:
    if grupo.peatonal:
        return "Cicloruta" if grupo.parte == "ciclo" else "Peatonal"
    return {"mixto": "Vehicular", "brt": "BRT", "bici": "Bicicletas"}.get(str(grupo.tipo).lower(), "Vehicular")


def _ficha(c, res, ev, lista) -> None:
    plan, y = ev.plan, CABEZA - 36
    _cuadro(c, IZQ, y, [95, 95, 95, 95, 95, 95], [
        ("Grupos de señales", "Fases", "Ciclo (s)", "Programas", "Saturación", "Nivel de servicio"),
        (len(lista), len(plan.fases), f"{plan.ciclo:.0f}", 1, f"{ev.saturacion:.2f}", ev.nivel)])
    y -= 46
    _texto(c, IZQ, y, "Grupos de señales", 10, B)
    filas = [("N.º", "Grupo", "Movimientos", "Clase", "Descripción", "Verde mínimo (s)", "Final del verde (s)", "Rojo y amarillo (s)")]
    for g in lista:
        grupo = res.grupos[g.propio]
        cola, ra = fijos(res, g.propio, plan)
        filas.append((g.id, g.nombre, grupo.nombre, _clase(grupo), grupo.descripcion, f"{res.datos.verde_min[g.propio]:.0f}",
                      f"{cola} de {'intermitente' if grupo.peatonal else 'amarillo'}", ra or "-"))
    alto = min(15.0, (y - 8 - PIE) / len(filas))
    _cuadro(c, IZQ, y - 6, [28, 42, 90, 62, 242, 82, 92, 74], filas, alto, min(8.0, alto * 0.6), lados={4: "izq"})


def _sitio(res, grupo, atras=13.0):
    """Dónde va el rótulo de un grupo en el esquema; `atras`, los metros desde la línea de detención."""
    geo = res.geo
    if grupo.peatonal:
        return linea_de_cruce(geo, grupo)[2]
    if grupo.salida:
        return next(t.puntos[0] for t in geo.salidas_controladas() if t.clave in grupo.claves)
    g = geo.accesos[grupo.acceso]
    desvios = [g.carriles[k][0] for k in grupo.carriles]
    return g.punto(g.detencion + atras, sum(desvios) / len(desvios))


def _mapa(c, res, lista) -> None:
    alto, ancho = CABEZA - 26 - PIE, DER - IZQ
    fig = Figure(figsize=(ancho / 72, alto / 72))
    ax = fig.add_axes([0, 0, 1, 1])
    graficos.dibujar_planta(ax, res.geo, cotas=False)
    medio = max(g.detencion for g in res.geo.accesos.values()) + 20
    medio_x = medio * ancho / alto
    ax.set(xlim=(-medio_x, medio_x), ylim=(-medio, medio))
    for t in ax.texts:
        t.set_clip_on(True)
    tam = max(5.5, min(8.0, 8.0 * 42 / medio))
    k = medio / 42  # los rótulos miden lo mismo en la hoja sea cual sea el tamaño del cruce
    vistos = []
    for g in lista:
        grupo = res.grupos[g.propio]
        vistos.append(grupo.acceso)
        sitio = _sitio(res, grupo, 13 + 4.5 * min(k, 1.5) * ((vistos.count(grupo.acceso) - 1) % 2))  # los vecinos, alternados
        forma = "square" if grupo.peatonal else "circle" if len(g.nombre) < 4 else "round"
        ax.text(*sitio, g.nombre, fontsize=tam, ha="center", va="center", zorder=12, clip_on=True, bbox={
            "boxstyle": f"{forma},pad=0.25", "fc": "white",
            "ec": "#2a78d6" if grupo.peatonal else "black", "lw": 0.8})
    x, y = -medio_x + 5, -medio + 6  # escala de 10 m en los dos sentidos
    ax.plot([x, x, x + 10], [y + 10, y, y], color="black", lw=1.5, zorder=12)
    ax.text(x + 5, y - 1, "10 m", ha="center", va="top", fontsize=7, zorder=12)
    ax.add_patch(Rectangle((medio_x - 32 * k, -medio + k), 31 * k, 10 * k, fc="white", ec="black", lw=0.6, zorder=11))
    ax.add_patch(Circle((medio_x - 29 * k, -medio + 8 * k), 1.3 * k, fc="white", ec="black", lw=0.8, zorder=12))
    ax.text(medio_x - 26.5 * k, -medio + 8 * k, "Grupo vehicular o de bicicletas", va="center", fontsize=7, zorder=12)
    ax.text(medio_x - 29 * k, -medio + 4 * k, "  ", ha="center", va="center", fontsize=5, zorder=12,
            bbox={"boxstyle": "square,pad=0.25", "fc": "white", "ec": "#2a78d6", "lw": 0.8})
    ax.text(medio_x - 26.5 * k, -medio + 4 * k, "Grupo peatonal", va="center", fontsize=7, zorder=12)
    _imagen(c, fig, IZQ, PIE, ancho, alto)


def _matriz(c, y, lista, valor) -> float:
    """Fila: grupo que despeja. Columna: grupo que entra."""
    n = len(lista)
    lado = min(20.0, (y - PIE - 50) / (n + 1), (DER - IZQ - 130) / n)
    tam, x0, arriba = min(8.0, lado * 0.55), IZQ + 130, y - 42
    c.setLineWidth(0.5)
    c.rect(IZQ, arriba, 100, 42)
    c.rect(IZQ + 100, arriba, 30, 42)
    _texto(c, IZQ + 3, arriba + 5, "GS de despeje", 7.5, B)
    c.saveState()
    c.translate(IZQ + 118, arriba + 3)
    c.rotate(90)
    _texto(c, 0, 0, "GS entrada", 7, B)
    c.restoreState()
    for j, g in enumerate(lista):
        x = x0 + j * lado
        c.rect(x, arriba, lado, 42)
        c.saveState()
        c.translate(x + lado / 2 + tam * 0.35, arriba + 4)
        c.rotate(90)
        _texto(c, 0, 0, g.nombre, tam, B, ancho=27)
        _texto(c, 37, 0, g.id, tam * 0.85, N, "der")
        c.restoreState()
    for i, a in enumerate(lista):
        base = arriba - (i + 1) * lado
        c.rect(IZQ, base, 100, lado)
        c.rect(IZQ + 100, base, 30, lado)
        _texto(c, IZQ + 3, base + (lado - tam * 0.7) / 2, a.id, tam)
        _texto(c, IZQ + 115, base + (lado - tam * 0.7) / 2, a.nombre, tam, B, "cen", 27)
        for j, b in enumerate(lista):
            x = x0 + j * lado
            c.setFillColor(GRIS if i == j else white)
            c.rect(x, base, lado, lado, fill=1)
            c.setFillColor(black)
            if i != j:
                _texto(c, x + lado / 2, base + (lado - tam * 0.7) / 2, valor(a.propio, b.propio), tam, N, "cen")
    return arriba - n * lado


def _conflictos(c, res, lista) -> None:
    _texto(c, IZQ, CABEZA - 36, "X: los dos grupos no pueden tener verde a la vez.", 8)
    _matriz(c, CABEZA - 46, lista, lambda i, j: "X" if res.datos.conflictos[i, j] == INCOMPATIBLE else "")


def _intermedios(c, res, lista) -> None:
    _texto(c, IZQ, CABEZA - 36, "Segundos entre el final del verde del grupo que despeja (fila) y el inicio del verde del que entra (columna).", 8)

    def valor(i, j):
        v = res.entretiempos[i, j]
        return "" if res.datos.conflictos[i, j] != INCOMPATIBLE or math.isnan(v) else f"{v:.0f}"
    _matriz(c, CABEZA - 46, lista, valor)


def _barras(ciclo: float, ini: float, dur: float):
    """Tramos de un intervalo que puede pasar por el final del ciclo."""
    ini %= ciclo
    return [(a, b) for a, b in ((ini, min(ciclo, ini + dur)), (0, ini + dur - ciclo)) if b - a > 1e-6]


def _tiempos_grupo(res, plan, g: GrupoSig) -> tuple[int, int, int, int]:
    """(inicio, final y duración del verde, y lo que pasa del verde mínimo)."""
    ciclo, (ini, dur) = round(plan.ciclo), (round(x) for x in plan.ventanas[g.propio])
    reserva = dur - round(float(res.datos.verde_min[g.propio]))
    if siempre_verde(plan, g.propio):
        return 0, ciclo, ciclo, reserva
    return ini % ciclo, (ini + dur) % ciclo or ciclo, dur, reserva


def _programa(c, res, ev, lista, marca) -> None:
    plan, ciclo = ev.plan, round(ev.plan.ciclo)
    y = _cuadro(c, IZQ, CABEZA - 32, [40, 110, 110, 90, 60, 70, 110], [
        ("N.º", "Nombre", "Periodo", "Tiempo de ciclo (s)", "Desfase (s)", "Fases", "Matriz intermedia"),
        (1, f"PS_1{marca}", res.inter.periodo, ciclo, 0, len(plan.fases), f"MI{marca}")]) - 24
    x0, x1 = IZQ + 78, DER - 158
    k = (x1 - x0) / ciclo
    alto = min(18.0, (y - PIE - 62 - 14 * (len(plan.fases) + 1)) / len(lista))
    tam = min(8.0, alto * 0.6)

    def escala(base, sentido):
        paso = 10 if ciclo <= 200 else 20
        for s in [*range(0, ciclo, paso), ciclo]:
            if s == ciclo or ciclo - s > paso * 0.45:
                _texto(c, x0 + s * k, base + (5 if sentido > 0 else -9), s, 6.5, N, "cen")

    escala(y, 1)
    cabezas, w = ("TVI", "TVF", "TFD", "RES"), 36
    for j, t in enumerate(cabezas):
        c.rect(x1 + 10 + j * w, y, w, 14)
        _texto(c, x1 + 10 + (j + 0.5) * w, y + 4, t, 7.5, B, "cen")
    c.rect(IZQ, y, 70, 14)
    _texto(c, IZQ + 35, y + 4, "Grupo de señales", 7.5, B, "cen", 66)
    for i, g in enumerate(lista):
        base = y - (i + 1) * alto
        medio, h = base + alto / 2, alto * 0.5
        c.setLineWidth(0.5)
        c.rect(IZQ, base, 70, alto)
        _texto(c, IZQ + 35, medio - tam * 0.35, g.nombre, tam, N, "cen")
        datos = _tiempos_grupo(res, plan, g)
        for j, v in enumerate(datos):
            c.rect(x1 + 10 + j * w, base, w, alto)
            _texto(c, x1 + 10 + (j + 0.5) * w, medio - tam * 0.35, v, tam, N, "cen")
        ini, fin, dur, _ = datos
        cola, ra = fijos(res, g.propio, plan)
        peatonal, continuo = res.grupos[g.propio].peatonal, siempre_verde(plan, g.propio)
        if not continuo:
            for a, b in _barras(ciclo, fin if peatonal else fin + cola, ciclo - dur - (0 if peatonal else cola)):
                _linea(c, x0 + a * k, x0 + b * k, medio, ROJO)
        _tramo(c, x0, k, medio, h, _barras(ciclo, ini, dur - (cola if peatonal and not continuo else 0)), VERDE)
        if not continuo and peatonal:
            for a, b in _barras(ciclo, fin - cola, cola):
                _rayas(c, x0 + a * k, x0 + b * k, medio, h)
        elif not continuo:
            _tramo(c, x0, k, medio, h, _barras(ciclo, fin, cola), AMARILLO)
            for a, b in _barras(ciclo, ini - ra, ra):
                _linea(c, x0 + a * k, x0 + b * k, medio - 1.5, AMARILLO)
        verde = max(_barras(ciclo, ini, dur), key=lambda t: t[1] - t[0])
        if (verde[1] - verde[0]) * k > 26 and alto > 9:
            c.setFillColor(white)
            _texto(c, x0 + sum(verde) / 2 * k, medio - 2.1, f"{ini}-{fin}", 6, B, "cen")
            c.setFillColor(black)
    fondo = y - len(lista) * alto
    c.saveState()
    c.setStrokeColor(HexColor("#9aa1a9"))
    c.setDash(1, 2)
    c.setLineWidth(0.3)
    for s in range(0, ciclo + 1, 10):
        c.line(x0 + s * k, fondo, x0 + s * k, y)
    c.restoreState()
    escala(fondo, -1)
    _leyenda(c, x0, fondo - 22)
    _texto(c, IZQ, fondo - 36, "TVI: inicio del verde. TVF: final del verde. TFD: duración del verde. RES: segundos por encima del verde mínimo. "
           "El verde peatonal incluye el intermitente.", 6.5)
    nombres = {g.propio: g.nombre for g in lista}
    filas = [("Fase", "Grupos con verde", "Inicio (s)", "Verde (s)", "Amarillo (s)", "Todo rojo (s)")]
    filas += [(f"F{i + 1}", ", ".join(nombres[x] for x in f.grupos if x in nombres), f"{plan.inicio_fase(i) % plan.ciclo:.0f}",
               f"{f.verde:.0f}", f"{f.amarillo:.0f}", f"{f.todo_rojo:.0f}") for i, f in enumerate(plan.fases)]
    _cuadro(c, IZQ, fondo - 44, [40, 330, 60, 60, 65, 70], filas, 14, 7.5)


def _tramo(c, x0, k, medio, h, tramos, color) -> None:
    c.setFillColor(color)
    c.setLineWidth(0.3)
    for a, b in tramos:
        c.rect(x0 + a * k, medio - h / 2, (b - a) * k, h, fill=1)
    c.setFillColor(black)


def _linea(c, a, b, y, color) -> None:
    c.setStrokeColor(color)
    c.setLineWidth(1.6)
    c.line(a, y, b, y)
    c.setStrokeColor(black)


def _rayas(c, a, b, medio, h) -> None:
    c.setStrokeColor(VERDE)
    c.setLineWidth(0.7)
    c.rect(a, medio - h / 2, b - a, h)
    n = max(2, round((b - a) / 2.2))
    for i in range(1, n):
        c.line(a + (b - a) * i / n, medio - h / 2, a + (b - a) * i / n, medio + h / 2)
    c.setStrokeColor(black)


def _leyenda(c, x, y) -> None:
    for i, nombre in enumerate(("Verde", "Rojo", f"Verde intermitente ({INTERMITENTE} s)", "Amarillo", "Rojo y amarillo")):
        a = x + i * 92
        medio = y + 2.5
        if i in (0, 3):
            _tramo(c, a, 1, medio, 6, [(0, 18)], VERDE if i == 0 else AMARILLO)
        elif i == 2:
            _rayas(c, a, a + 18, medio, 6)
        else:
            _linea(c, a, a + 18, medio, ROJO)
            if i == 4:
                _linea(c, a, a + 18, medio - 1.5, AMARILLO)
        _texto(c, a + 21, y, nombre, 6.5)


def _fases(c, res, ev) -> None:
    _imagen(c, graficos.figura_fases(res, ev), IZQ, PIE, DER - IZQ, CABEZA - 28 - PIE)
