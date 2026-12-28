"""Figuras de matplotlib usadas en la interfaz, el PDF y el Excel."""

from __future__ import annotations

import math

import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Circle, Patch, Polygon, Rectangle

from ..core.codificacion import NOMBRE_ACCESO
from ..core.conflictos import PERMITIDO
from ..core.entretiempos import despeje_peatonal
from ..core.geometria import LARGO_TRAMO, Geometria
from ..core.motor import PlanEvaluado, Resultado

TINTA, TINTA_SUAVE, GUIA = "#1f2328", "#59636e", "#d9dde2"
CALZADA, ANDEN, SEPARADOR = "#6b7178", "#eef0ea", "#b9c6a7"
VERDE, AMARILLO, ROJO, DESPEJE = "#2e9e5b", "#f2b705", "#cf4040", "#e9a3a3"
VERDE_CLARO = "#a9d9bc"
INTERMITENTE = 2  # s al final del verde peatonal; máximo del Manual 2024, 4.6.5
COLOR_PUNTO = {
    "cruce": "#cf4040",
    "convergencia": "#eb8a1c",
    "proximidad": "#8b5fc7",
    "peatonal": "#2a78d6",
}
NOMBRE_PUNTO = {
    "cruce": "Cruce",
    "convergencia": "Convergencia",
    "proximidad": "Proximidad",
    "peatonal": "Vehículo y peatón",
}


def esquinas_rectangulo(g, t0, t1, d0, d1) -> np.ndarray:
    return np.array([g.punto(t0, d0), g.punto(t0, d1), g.punto(t1, d1), g.punto(t1, d0)])


def franjas_cebra(g) -> list[np.ndarray]:
    """Franjas de 0,40 m separadas 0,40 m a lo ancho del cruce."""
    ini, fin = g.lado_cebra
    n = max(1, int((fin - ini) / 0.8))
    margen = (fin - ini - (n * 0.8 - 0.4)) / 2
    return [
        esquinas_rectangulo(
            g, g.cebra_ini, g.cebra_fin, ini + margen + k * 0.8, ini + margen + k * 0.8 + 0.4
        )
        for k in range(n)
    ]


def flechas_carril(g, desvio: float, giros, t: float) -> list[np.ndarray]:
    """Líneas de las flechas de un carril, como polilíneas que terminan en la punta."""
    lineas = []
    base = g.punto(t + 4.0, desvio)
    for giro in giros:
        if giro == "directo":
            lineas.append(np.array([base, g.punto(t, desvio)]))
        elif giro == "giro_u":
            lineas.append(
                np.array([base, g.punto(t + 1.2, desvio), g.punto(t + 1.2, desvio - 0.9),
                          g.punto(t + 2.6, desvio - 0.9)])
            )
        else:
            lado = 1.0 if giro == "derecha" else -1.0
            lineas.append(
                np.array([base, g.punto(t + 1.5, desvio), g.punto(t + 1.5, desvio + lado)])
            )
    return lineas


def puntos_isla(isla) -> np.ndarray:
    a, b = isla.largo / 2, isla.ancho / 2
    if isla.forma == "triangular":
        p = np.array([[-a, -b], [a, -b], [-a, b]])
    else:
        p = np.array([[-a, -b], [a, -b], [a, b], [-a, b]])
    r = math.radians(isla.rotacion)
    return p @ np.array([[math.cos(r), math.sin(r)], [-math.sin(r), math.cos(r)]]) + [
        isla.x, isla.y
    ]


def posiciones_semaforos(geo: Geometria, a: str) -> list[np.ndarray]:
    """Ubicación esquemática de las caras: junto a la línea de detención y sobre ménsula."""
    g, n = geo.accesos[a], geo.inter.accesos[a].caras_semaforo
    if not g.carriles or n < 1:
        return []
    dentro = g.carriles[0][0] - g.carriles[0][1] / 2
    fuera = g.borde_entrada + 1.2
    return [
        g.punto(g.detencion + 0.4, fuera + (dentro - fuera) * (k / max(1, n - 1)) * 0.7)
        for k in range(n)
    ]


def dibujar_planta(ax, geo: Geometria, puntos=None, cotas=True) -> None:
    ax.set_facecolor(ANDEN)
    ax.add_patch(Polygon(geo.contorno(), closed=True, fc=CALZADA, ec=TINTA, lw=0.8))
    inter = geo.inter
    for a, g in geo.accesos.items():
        acc, lejos = inter.accesos[a], g.detencion + LARGO_TRAMO
        if g.carriles and g.salidas:
            medio = acc.separador / 2
            if medio > 0:
                for t0, t1 in tramos_separador(g, acc):
                    ax.add_patch(Polygon(
                        esquinas_rectangulo(g, t0, t1, -medio, medio), fc=SEPARADOR, ec=TINTA, lw=0.4
                    ))
            else:
                _linea(ax, g.punto(g.detencion, 0), g.punto(lejos, 0), AMARILLO, 1.2)
        for lista in (g.carriles, g.salidas):
            for (d1, w1), (d2, _) in zip(lista, lista[1:]):
                borde = d1 + math.copysign(w1 / 2, d2 - d1)
                _linea(ax, g.punto(g.detencion, borde), g.punto(lejos, borde), "white", 0.7, (0, (6, 5)))
        if g.carriles:
            ax.add_patch(Polygon(
                esquinas_rectangulo(
                    g, g.detencion, g.detencion + acc.ancho_linea_detencion,
                    g.carriles[0][0] - g.carriles[0][1] / 2, g.borde_entrada,
                ), fc="white", ec="none",
            ))
            for (desvio, _), carril in zip(g.carriles, acc.carriles):
                for linea in flechas_carril(g, desvio, carril.giros, g.detencion + 3):
                    _flecha(ax, linea, "white", 1.0)
        if g.cebra_ini is not None:
            for f in franjas_cebra(g):
                ax.add_patch(Polygon(f, fc="white", ec="none"))
            if cotas:
                largo = acc.cebra.longitud or g.longitud_cebra
                _texto(ax, g.punto((g.cebra_ini + g.cebra_fin) / 2, g.lado_cebra[1] + 5.5),
                       f"{acc.cebra.ancho:.1f} × {largo:.1f} m", 6.5)
        for p in posiciones_semaforos(geo, a):
            ax.add_patch(Circle(p, 0.75, fc=TINTA, ec="white", lw=0.5, zorder=5))
            ax.add_patch(Circle(p, 0.35, fc=VERDE, ec="none", zorder=6))
        _texto(ax, g.punto(g.detencion + 27, g.borde_entrada + 5), f"{NOMBRE_ACCESO[a]}", 9, True)
    for isla in inter.islas:
        ax.add_patch(Polygon(puntos_isla(isla), fc=SEPARADOR, ec=TINTA, lw=0.5))
    if puntos is not None:
        for t in geo.trayectorias:
            ax.plot(*t.puntos.T, color="white", lw=0.6, alpha=0.7)
        for tipo, color in COLOR_PUNTO.items():
            xy = [(p.x, p.y) for p in puntos if p.tipo == tipo]
            if xy:
                ax.scatter(*zip(*xy), s=20, color=color, ec="white", lw=0.5, zorder=7,
                           label=f"{NOMBRE_PUNTO[tipo]} ({len(xy)})")
        ax.legend(loc="upper left", fontsize=7, framealpha=1)
    lim = max(g.detencion for g in geo.accesos.values()) + 32
    ax.set(xlim=(-lim, lim), ylim=(-lim, lim), aspect="equal", xticks=[], yticks=[])
    ax.annotate("N", (0.95, 0.97), (0.95, 0.88), xycoords="axes fraction", ha="center",
                color=TINTA, fontsize=9, arrowprops={"arrowstyle": "-|>", "color": TINTA})


def tramos_separador(g, acc) -> list[tuple[float, float]]:
    lejos = g.detencion + LARGO_TRAMO
    if g.cebra_ini is None:
        return [(g.detencion, lejos)]
    if acc.cebra.refugio:  # nariz de protección antes de la cebra
        return [(max(0.0, g.cebra_ini - 1.0), g.cebra_ini), (g.cebra_fin, lejos)]
    return [(g.cebra_fin, lejos)]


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
    ceden = {
        c
        for i in fase.grupos
        for j in fase.grupos
        if res.conflictos[i, j] == PERMITIDO and not res.grupos[i].peatonal
        for c in res.grupos[i].codigos
        if any(
            {p.a, p.b} & {c} and ({p.a, p.b} - {c}) & set(res.grupos[j].codigos)
            for p in res.puntos
        )
    }
    activos = {c for g in fase.grupos for c in res.grupos[g].codigos}
    vistos = set()
    for t in geo.trayectorias:
        if t.codigo not in activos:
            continue
        corte = t.s <= t.s[-1] - 6
        cede = t.codigo in ceden and t.giro != "directo"
        _flecha(ax, t.puntos[corte], VERDE, 1.6, 9, ls=(0, (3, 2)) if cede else "-")
        if t.codigo not in vistos:
            vistos.add(t.codigo)
            g = geo.accesos[t.acceso]
            _texto(ax, g.punto(g.detencion + 3 + (5 if t.giro == "derecha" else 0),
                             g.carriles[t.carril][0]),
                   t.codigo, 6.5)
    for i in fase.grupos:
        if res.grupos[i].peatonal:
            g = geo.accesos[res.grupos[i].acceso]
            m = (g.cebra_ini + g.cebra_fin) / 2
            ax.annotate("", g.punto(m, g.lado_cebra[0]), g.punto(m, g.lado_cebra[1]),
                        arrowprops={"arrowstyle": "<|-|>", "color": "#2a78d6", "lw": 1.4})
            _texto(ax, g.punto(m, g.lado_cebra[1] + 3), res.grupos[i].nombre, 6.5)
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
    grupos = sorted(plan.ventanas)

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
                extra = min(despeje_peatonal(res.geo, res.grupos[g].acceso), c - dur)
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
