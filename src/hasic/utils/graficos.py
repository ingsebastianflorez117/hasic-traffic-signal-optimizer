"""Figuras de matplotlib usadas en la interfaz, el PDF y el Excel."""

from __future__ import annotations

import math

import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Circle, FancyBboxPatch, Patch, Polygon, Rectangle

from ..core.codificacion import BICI, BRT, NOMBRE_ACCESO, codigo_flujo, nombre_grupo
from ..core.conflictos import PERMITIDO
from ..core.entretiempos import despeje_peatonal
from ..core.geometria import Geometria
from ..core.motor import PlanEvaluado, Resultado
from .planta import (
    AMARILLO,
    ANDEN,
    CALZADA,
    COLOR_CARRIL,
    COLOR_PUNTO,
    DESPEJE,
    GUIA,
    INTERMITENTE,
    ROJO,
    SEPARADOR,
    TINTA,
    TINTA_SUAVE,
    VERDE,
    VERDE_CLARO,
    carriles_exclusivos,
    color_isla,
    esquinas_rectangulo,
    extremos_cebra,
    flechas_carril,
    franjas_cebra,
    franjas_ciclo,
    inicio_flechas,
    linea_de_cruce,
    linea_de_detencion,
    lineas_de_carril,
    lineas_del_anillo,
    marcas,
    posiciones_semaforos,
    puntos_isla,
    rotulo_cebra,
    tramos_separador,
)

NOMBRE_PUNTO = {
    "cruce": "Cruce",
    "convergencia": "Convergencia",
    "divergencia": "Divergencia",
    "proximidad": "Proximidad",
    "peatonal": "Vehículo y peatón",
}


def dibujar_planta(ax, geo: Geometria, puntos=None, cotas=True) -> None:
    ax.set_facecolor(ANDEN)
    ax.add_patch(Polygon(geo.contorno(), closed=True, fc=CALZADA, ec=TINTA, lw=0.8))
    inter = geo.inter
    for a, g in geo.accesos.items():
        acc, lejos = inter.accesos[a], g.lejos
        for zona, color in carriles_exclusivos(geo, g):
            ax.add_patch(Polygon(zona, fc=color, ec="none"))
        if g.carriles and g.salidas:
            medio = acc.separador / 2
            if acc.separador_dibujado:  # el espacio entre calzadas; el separador es una isla
                for d in g.medio:
                    _linea(ax, g.punto(g.detencion, d), g.punto(lejos, d), AMARILLO, 0.9)
            elif medio > 0:
                for t0, t1 in tramos_separador(g, acc):
                    ax.add_patch(Polygon(
                        esquinas_rectangulo(g, t0, t1, *g.medio), fc=SEPARADOR, ec=TINTA, lw=0.4
                    ))
            else:
                _linea(ax, g.punto(g.detencion, g.eje), g.punto(lejos, g.eje), AMARILLO, 1.2,
                       (0, (4, 4)) if g.ciclo_central else "-")
        for (p, q), discontinua in lineas_de_carril(geo, g):
            _linea(ax, p, q, "white", 0.7, (0, (6, 5)) if discontinua else "-")
        if g.carriles:
            ax.add_patch(Polygon(linea_de_detencion(g, acc), fc="white", ec="none"))
            for (desvio, _), carril in zip(g.carriles, acc.carriles):
                for linea in flechas_carril(g, desvio, carril.giros, inicio_flechas(geo, g, desvio)):
                    _flecha(ax, linea, "white", 1.0)
        if g.cebra_ini is not None:
            for f in franjas_cebra(g, extremos_cebra(g, acc.cebra) if inter.complejo else None):
                ax.add_patch(Polygon(f, fc="white", ec="none"))
            for f in franjas_ciclo(g):
                ax.add_patch(Polygon(f, fc=COLOR_CARRIL[BICI], ec="white", lw=0.4))
            if cotas:
                _texto(ax, g.punto((g.cebra_ini + g.cebra_fin) / 2, g.lado_cebra[1] + (7.5 if inter.complejo else 5.5)),
                       rotulo_cebra(geo, a), 6.5)
        for p in posiciones_semaforos(geo, a):
            _semaforo(ax, p)
        _texto(ax, g.punto(g.detencion + 27, g.borde_entrada + 5), f"{NOMBRE_ACCESO[a]}", 9, True)
    if geo.anillo:
        for franja in geo.anillo.senda():
            ax.add_patch(Polygon(franja, fc=COLOR_CARRIL[BICI], ec="none"))
    for linea in lineas_del_anillo(geo):
        ax.plot(*linea.T, color="white", lw=0.7, ls=(0, (6, 5)))
    for n in geo.nacimientos:
        ax.add_patch(Polygon(n.sobrante, fc=SEPARADOR, ec=TINTA, lw=0.4))
    for isla in geo.islas:
        relleno, borde = color_isla(isla)
        ax.add_patch(Polygon(puntos_isla(isla), fc=relleno, ec=borde, lw=0.7, zorder=2.5))
    for que, pts, color, *resto in marcas(geo):
        if que == "p":
            ax.add_patch(Polygon(pts, fc=color, ec=resto[0] or "none", lw=0.5, zorder=3))
        else:
            ax.plot(*np.array(pts).T, color=color, lw=0.7, ls=(0, (4, 4)) if resto[1] else "-", zorder=3)
    if puntos is not None:
        for t in geo.trayectorias:
            ax.plot(*t.puntos.T, color="white", lw=0.6, alpha=0.7)
        for n in geo.nacimientos:
            ax.plot(*n.linea.T, color="white", lw=0.6, alpha=0.7)
        letra = {"cruce": "X: ", "convergencia": "M: ", "divergencia": "D: "} if inter.complejo else {}
        for tipo, color in COLOR_PUNTO.items():
            xy = [(p.x, p.y) for p in puntos if p.tipo == tipo]
            if xy:
                ax.scatter(*zip(*xy), s=20, color=color, ec="white", lw=0.5, zorder=7,
                           label=f"{letra.get(tipo, '')}{NOMBRE_PUNTO[tipo]} ({len(xy)})")
        ax.legend(loc="upper left", fontsize=7, framealpha=1)
    lim = max(g.detencion for g in geo.accesos.values()) + 32
    lim = max([lim, *(np.abs(n.punto).max() + 5 for n in geo.nacimientos)])
    ax.set(xlim=(-lim, lim), ylim=(-lim, lim), aspect="equal", xticks=[], yticks=[])
    ax.annotate("N", (0.95, 0.97), (0.95, 0.88), xycoords="axes fraction", ha="center",
                color=TINTA, fontsize=9, arrowprops={"arrowstyle": "-|>", "color": TINTA})


def _semaforo(ax, p, alto=3.2) -> None:
    """Figura del semáforo, como en el editor: caja negra con las tres luces."""
    x, y = p[0], p[1]
    ax.add_patch(FancyBboxPatch((x - alto * 0.2, y - alto / 2), alto * 0.4, alto, fc=TINTA, ec="white", lw=0.5,
                                boxstyle=f"round,pad=0,rounding_size={alto * 0.12}", zorder=9))
    for k, color in enumerate((ROJO, AMARILLO, VERDE)):
        ax.add_patch(Circle((x, y + alto * (0.3 - 0.3 * k)), alto * 0.125, fc=color, ec="none", zorder=10))


def _linea(ax, p, q, color, lw, estilo="-"):
    ax.plot([p[0], q[0]], [p[1], q[1]], color=color, lw=lw, ls=estilo, solid_capstyle="butt")


def _flecha(ax, linea, color, lw, escala=6, **kw):
    ax.plot(*linea.T, color=color, lw=lw, solid_capstyle="round", **kw)
    ax.annotate("", linea[-1], linea[-2], arrowprops={
        "arrowstyle": "-|>", "color": color, "lw": lw, "mutation_scale": escala,
        "shrinkA": 0, "shrinkB": 0})


def _texto(ax, p, s, tam, negrita=False):
    ax.text(*p, s, fontsize=tam, ha="center", va="center", color=TINTA,
            weight="bold" if negrita else "normal", zorder=8)


def dibujar_fase(ax, res: Resultado, plan, k: int) -> None:
    """Movimientos con verde en la fase k; en línea discontinua los que ceden el paso."""
    geo, fase = res.geo, plan.fases[k]
    ax.add_patch(Polygon(geo.contorno(), closed=True, fc="#e6e8eb", ec="#b5bac0", lw=0.6))
    if geo.anillo and not geo.avenida:
        ax.add_patch(Circle((0, 0), geo.inter.glorieta.radio_isla, fc="white", ec="#b5bac0", lw=0.6))
    for isla in geo.islas:
        if isla.seleccion and (geo.avenida or isla.seleccion != ["anillo"]):
            ax.add_patch(Polygon(isla.vertices, closed=True, fc="white", ec="#b5bac0", lw=0.6))
    ceden = {
        c
        for i in fase.grupos
        for j in fase.grupos
        if res.conflictos[i, j] == PERMITIDO and not res.grupos[i].peatonal
        for c in res.grupos[i].codigos
        if (res.grupos[i].semaforo and res.grupos[j].semaforo or not res.grupos[i].semaforo) and any(
            {p.a, p.b} & {c} and ({p.a, p.b} - {c}) & set(res.grupos[j].codigos)
            for p in res.puntos
        )
    }
    activos = {c for g in fase.grupos for c in res.grupos[g].claves}
    vistos = set()
    for t in geo.trayectorias:
        if t.clave not in activos:
            continue
        corte = t.s <= t.s[-1] - 6
        cede = t.codigo in ceden and (t.clase != "directo" or geo.inter.cede(t.acceso, t.carril))
        color = {BRT: COLOR_CARRIL[BRT], BICI: COLOR_CARRIL[BICI]}.get(t.tipo, VERDE)
        _flecha(ax, t.puntos[corte], color, 1.6, 9, ls=(0, (3, 2)) if cede else "-")
        if geo.inter.complejo:  # un rótulo por carril, con todos sus movimientos
            if (t.acceso, t.carril) not in vistos:
                vistos.add((t.acceso, t.carril))
                g = geo.accesos[t.acceso]
                rotulo = nombre_grupo(codigo_flujo(t.acceso, x, t.tipo)
                                      for x in geo.inter.accesos[t.acceso].carriles[t.carril].giros)
                _texto(ax, g.punto(g.detencion + 3 + 3 * (t.carril % 3), g.carriles[t.carril][0]),
                       rotulo, 6.5)
        elif t.codigo not in vistos:
            vistos.add(t.codigo)
            g = geo.accesos[t.acceso]
            _texto(ax, g.punto(g.detencion + 3 + (5 if t.clase == "derecha" else 0),
                             g.carriles[t.carril][0]),
                   t.codigo, 6.5)
    for i in fase.grupos:
        if res.grupos[i].peatonal:
            p, q, rotulo, ciclo = linea_de_cruce(geo, res.grupos[i])
            ax.annotate("", p, q, arrowprops={
                "arrowstyle": "<|-|>", "color": COLOR_CARRIL[BICI] if ciclo else "#2a78d6", "lw": 1.4})
            _texto(ax, rotulo, res.grupos[i].nombre, 6.5)
    for t in geo.salidas_controladas():
        if t.clave in activos:
            _flecha(ax, t.puntos, VERDE, 1.6, 9)
    lim = max(g.detencion for g in geo.accesos.values()) + 12
    ax.set(xlim=(-lim, lim), ylim=(-lim, lim), aspect="equal", xticks=[], yticks=[])
    for lado in ax.spines.values():
        lado.set_color(GUIA)
    ax.set_title(
        f"Fase {k + 1}\nVerde {fase.verde:.0f} s · Amarillo {fase.amarillo:.0f} s · "
        f"Todo rojo {fase.todo_rojo:.0f} s", fontsize=8, color=TINTA,
    )


def dibujar_tiempos(ax, res: Resultado, ev: PlanEvaluado) -> None:
    """Diagrama de tiempos: una barra por grupo a lo largo del ciclo."""
    plan, c = ev.plan, ev.plan.ciclo
    grupos = [g for g in sorted(plan.ventanas) if res.grupos[g].semaforo]

    def barra(fila, ini, dur, color):
        ini %= c
        for x, w in ((ini, min(dur, c - ini)), (0, max(0.0, dur - (c - ini)))):
            if w > 0:
                ax.add_patch(Rectangle((x, fila - 0.3), w, 0.6, fc=color, ec="white", lw=0.8))

    for fila, g in enumerate(grupos):
        ini, dur = plan.ventanas[g]
        ax.add_patch(Rectangle((0, fila - 0.3), c, 0.6, fc=ROJO, ec="white", lw=0.8))
        barra(fila, ini, dur, VERDE)
        if dur < c:
            if res.grupos[g].peatonal:
                extra = min(despeje_peatonal(res.geo, res.grupos[g].acceso, res.grupos[g].codigos[0]), c - dur)
                barra(fila, ini + dur, extra, DESPEJE)
                barra(fila, ini + dur - INTERMITENTE, INTERMITENTE, VERDE_CLARO)
            else:
                barra(fila, ini + dur, _amarillo_de(plan, res, g), AMARILLO)
            if res.inter.parametros.rojo_amarillo and not res.grupos[g].peatonal:
                ra = res.inter.parametros.rojo_amarillo
                barra(fila, ini - ra, ra, "#eb8a1c")
        x = (ini % c) + min(dur, c - ini % c) / 2
        if dur >= 0.04 * c:
            ax.text(x, fila, f"{dur:.0f}", ha="center", va="center", color="white", fontsize=7.5,
                    weight="bold")
    for k in range(len(plan.fases)):
        x = plan.inicio_fase(k)
        ax.axvline(x, color=TINTA, lw=0.7, ls=(0, (2, 2)))
        ax.text(x + c * 0.005, -0.75, f"Fase {k + 1}", fontsize=7.5, color=TINTA_SUAVE)
    ax.set(xlim=(0, c), ylim=(len(grupos) - 0.5, -1.1), xlabel="Tiempo en el ciclo (s)")
    ax.set_yticks(range(len(grupos)), [res.grupos[g].nombre for g in grupos], fontsize=8)
    ax.set_xticks(np.arange(0, c + 1, 10))
    ax.tick_params(labelsize=7.5, colors=TINTA)
    ax.spines[["top", "right", "left"]].set_visible(False)
    leyenda = [Patch(color=VERDE, label="Verde"), Patch(color=AMARILLO, label="Amarillo"),
               Patch(color=ROJO, label="Rojo")]
    if any(res.grupos[g].peatonal for g in grupos):
        leyenda.insert(1, Patch(color=DESPEJE, label="Rojo, despeje peatonal"))
        leyenda.insert(1, Patch(color=VERDE_CLARO, label="Verde intermitente peatonal"))
    if res.inter.parametros.rojo_amarillo:
        leyenda.append(Patch(color="#eb8a1c", label="Rojo y amarillo"))
    ax.legend(handles=leyenda, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=5,
              fontsize=7.5, frameon=False)


def _amarillo_de(plan, res: Resultado, g: int) -> float:
    """Amarillo propio del grupo; en un plan existente, el de la fase donde termina."""
    if res.existente is not None and plan is res.existente.plan:
        fin = (plan.ventanas[g][0] + plan.ventanas[g][1]) % plan.ciclo
        for k, f in enumerate(plan.fases):
            if abs((plan.inicio_fase(k) + f.verde) % plan.ciclo - fin) < 0.5:
                return f.amarillo
    return float(res.datos.amarillo[g])


# --- figuras completas ------------------------------------------------------------------
def figura_planta(geo: Geometria, puntos=None, lado=7.0) -> Figure:
    fig = Figure(figsize=(lado, lado), layout="constrained")
    dibujar_planta(fig.add_subplot(), geo, puntos)
    return fig


def figura_fases(res: Resultado, ev: PlanEvaluado, ancho=9.0) -> Figure:
    n = len(ev.plan.fases)
    columnas = min(3, n)
    filas = math.ceil(n / columnas)
    fig = Figure(figsize=(ancho, filas * (ancho / 3 + 0.5)), layout="constrained")
    for k in range(n):
        dibujar_fase(fig.add_subplot(filas, columnas, k + 1), res, ev.plan, k)
    return fig


def figura_tiempos(res: Resultado, ev: PlanEvaluado, ancho=9.0) -> Figure:
    fig = Figure(figsize=(ancho, 1.4 + 0.32 * len(ev.plan.ventanas)), layout="constrained")
    dibujar_tiempos(fig.add_subplot(), res, ev)
    return fig
