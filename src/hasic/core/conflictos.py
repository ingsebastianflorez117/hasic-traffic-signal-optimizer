"""Puntos de conflicto, grupos semafóricos y matriz de conflictos."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .codificacion import (
    BICI,
    BRT,
    DERECHA,
    DIRECTO,
    GIRO_U,
    IZQUIERDA,
    MIXTO,
    NOMBRE_ACCESO,
    NOMBRE_TIPO,
    PEATON,
    TIPOS_CARRIL,
    TODOS_LOS_ACCESOS,
    USUARIO,
    clase_giro,
    codigo_flujo,
    codigo_peatonal,
    nombre_giro,
    nombre_grupo,
    son_opuestos,
)
from .geometria import Geometria, Trayectoria

COMPATIBLE, PERMITIDO, INCOMPATIBLE = 0, 1, 2
SEPARACION_CONVERGENCIA = 0.3  # m entre líneas medias para considerarlas unidas
TOLERANCIA = 1e-6  # fracción de un tramo, para contar los toques en un vértice
SEPARACION_CARROCERIAS = 2.3  # m entre líneas medias: dos vehículos se tocarían


@dataclass
class PuntoConflicto:
    """Encuentro de dos corrientes `a` y `b`.

    `sa` y `sb` son las distancias desde cada línea de detención. En los conflictos con
    peatones `a` es el vehículo y `sb` no se usa: la franja que ocupa el vehículo sobre
    la cebra queda en `franja`, medida desde un extremo del cruce.
    """

    a: str
    b: str
    tipo: str  # "cruce", "convergencia", "proximidad" o "peatonal"
    x: float
    y: float
    sa: float
    sb: float = 0.0
    tray_a: Trayectoria | None = None
    tray_b: Trayectoria | None = None
    franja: tuple[float, float] = (0.0, 0.0)

    @property
    def usuarios(self) -> tuple[str, str]:
        """Usuarios de las dos corrientes: vehicle, brt, bici o ped."""
        return USUARIO[self.tray_a.tipo], USUARIO[self.tray_b.tipo] if self.tray_b else PEATON


@dataclass
class Grupo:
    """Grupo semafórico: movimientos que reciben siempre la misma indicación."""

    nombre: str
    codigos: list[str]
    acceso: str
    peatonal: bool = False
    giros: list[str] = field(default_factory=list)
    tipo: str = MIXTO

    @property
    def descripcion(self) -> str:
        lado = NOMBRE_ACCESO[self.acceso]
        if self.peatonal:
            return f"Peatones, cruce del acceso {lado}"
        clase = "" if self.tipo == MIXTO else f" ({NOMBRE_TIPO[self.tipo]})"
        return f"{lado}{clase}: " + ", ".join(_minuscula(nombre_giro(self.acceso, g)) for g in self.giros)


def _minuscula(s: str) -> str:
    return s[:1].lower() + s[1:]


def puntos_de_conflicto(geo: Geometria) -> list[PuntoConflicto]:
    puntos = []
    tray = geo.trayectorias
    for i, ta in enumerate(tray):
        for tb in tray[i + 1 :]:
            # Dentro de un acceso solo se comparan usuarios distintos, que tienen señal propia: por
            # ejemplo, la izquierda mixta que cruza el carril BRT central.
            if ta.acceso != tb.acceso or ta.tipo != tb.tipo:
                puntos += _entre_vehiculos(ta, tb, geo.inter.complejo)
        puntos += _con_peatones(geo, ta)
    return puntos


def _entre_vehiculos(ta: Trayectoria, tb: Trayectoria, complejo=False) -> list[PuntoConflicto]:
    def punto(tipo, sa, sb):
        x, y = ta.en(sa)
        return PuntoConflicto(
            ta.codigo, tb.codigo, tipo, float(x), float(y), float(sa), float(sb), ta, tb
        )

    puntos = [punto("cruce", sa, sb) for sa, sb in _intersecciones(ta, tb)]
    sa = np.linspace(0, ta.s[-1], int(ta.s[-1] / 0.25) + 2)
    sb = np.linspace(0, tb.s[-1], int(tb.s[-1] / 0.25) + 2)
    dist = np.linalg.norm(ta.en(sa)[:, None] - tb.en(sb)[None], axis=-1)
    mismo_carril = ta.carril_salida == tb.carril_salida
    comparten = ta.acceso != tb.acceso and ta.tipo_salida == tb.tipo_salida
    if ta.salida == tb.salida and (
        mismo_carril or (comparten and DERECHA not in (ta.clase, tb.clase))
    ):
        # Dos corrientes hacia la misma salida convergen aunque el dibujo las lleve a
        # carriles distintos. Quedan libres la derecha con carril de salida propio y las que
        # llegan a carriles de tipos distintos.
        limite = SEPARACION_CONVERGENCIA if mismo_carril else (ta.ancho + tb.ancho) / 2 + 0.5
        juntos = np.argwhere(dist < max(limite, dist.min() + 0.01))
        i, j = juntos[0]
        if complejo and mismo_carril:
            # Desde que las dos líneas se unen hasta el final hay una sola convergencia: los
            # toques posteriores no se cuentan como cruces.
            separados = np.nonzero(dist.min(axis=1) >= max(limite, dist[-1].min() + 0.01))[0]
            i = min(separados[-1] + 1, len(sa) - 1) if len(separados) else 0
            j = int(dist[i].argmin())
            puntos = [p for p in puntos if p.sa < sa[i] - 0.5]
        puntos.append(punto("convergencia", sa[i], sb[j]))
    elif (
        not puntos
        and ta.clase == tb.clase == IZQUIERDA
        and BICI not in (ta.tipo, tb.tipo)
        and son_opuestos(ta.acceso, tb.acceso)
        and dist.min() < SEPARACION_CARROCERIAS
    ):
        # Izquierdas enfrentadas: no se cruzan, pero las carrocerías pueden tocarse.
        i, j = np.unravel_index(dist.argmin(), dist.shape)
        puntos.append(punto("proximidad", sa[i], sb[j]))
    return puntos


def _intersecciones(ta: Trayectoria, tb: Trayectoria) -> list[tuple[float, float]]:
    """Cortes entre dos polilíneas, como distancias recorridas sobre cada una.

    Incluye el punto donde una curva llega justo a tocar la otra línea. Sin la tolerancia, que
    ese punto contara dependía del redondeo de cada computador, y podía cambiar en 1 s el
    entretiempo.
    """
    p, q = ta.puntos[:-1, None], tb.puntos[None, :-1]
    r, s = np.diff(ta.puntos, axis=0)[:, None], np.diff(tb.puntos, axis=0)[None]
    den = r[..., 0] * s[..., 1] - r[..., 1] * s[..., 0]
    d = q - p
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (d[..., 0] * s[..., 1] - d[..., 1] * s[..., 0]) / den
        u = (d[..., 0] * r[..., 1] - d[..., 1] * r[..., 0]) / den
        e = TOLERANCIA
        ok = (np.abs(den) > 1e-6) & (t > -e) & (t < 1 + e) & (u > -e) & (u < 1 + e)
    la, lb = np.diff(ta.s), np.diff(tb.s)
    cortes = []
    for i, j in np.argwhere(ok):
        sa, sb = ta.s[i] + t[i, j] * la[i], tb.s[j] + u[i, j] * lb[j]
        if all(abs(sa - x) + abs(sb - y) > 0.01 for x, y in cortes):  # vértice compartido
            cortes.append((sa, sb))
    return cortes


def _con_peatones(geo: Geometria, tr: Trayectoria) -> list[PuntoConflicto]:
    puntos = []
    for a in sorted({tr.acceso, tr.salida}):
        g = geo.accesos[a]
        if g.cebra_ini is None:
            continue
        rel_t = tr.puntos @ g.u
        rel_o = tr.puntos @ g.r
        medio = (g.cebra_ini + g.cebra_fin) / 2
        signo = rel_t - medio
        # Se compara el lado, no el signo del producto: un vértice puede caer justo en el eje.
        for k in np.nonzero(np.diff(signo > 0))[0]:
            f = signo[k] / (signo[k] - signo[k + 1])
            desvio = rel_o[k] + f * (rel_o[k + 1] - rel_o[k])
            s = tr.s[k] + f * (tr.s[k + 1] - tr.s[k])
            centro = desvio - g.lado_cebra[0]
            if not -tr.ancho / 2 < centro < g.longitud_cebra + tr.ancho / 2:
                continue  # corta la prolongación de la cebra, no la cebra
            franja = (max(0.0, centro - tr.ancho / 2), min(g.longitud_cebra, centro + tr.ancho / 2))
            x, y = tr.en(s)
            puntos.append(
                PuntoConflicto(
                    tr.codigo, codigo_peatonal(a), "peatonal", float(x), float(y), float(s),
                    tray_a=tr, franja=franja,
                )
            )
    return puntos


def formar_grupos(geo: Geometria) -> list[Grupo]:
    """Los movimientos que comparten un carril quedan en el mismo grupo semafórico.

    Cada tipo de carril (mixto, BRT, bici) tiene su propia señal y por tanto su propio grupo.
    """
    grupos = []
    for a in TODOS_LOS_ACCESOS:
        if a not in geo.accesos:
            continue
        orden = (DIRECTO, IZQUIERDA, DERECHA, GIRO_U)
        for tipo in TIPOS_CARRIL:
            conjuntos: list[set[str]] = []
            for carril in geo.inter.accesos[a].carriles:
                if carril.tipo != tipo:
                    continue
                nuevo = set(carril.giros)
                for c in [c for c in conjuntos if c & nuevo]:
                    nuevo |= c
                    conjuntos.remove(c)
                conjuntos.append(nuevo)
            for c in conjuntos:
                giros = sorted(c, key=lambda g: (orden.index(clase_giro(a, g)), g))
                cods = [codigo_flujo(a, g, tipo) for g in giros]
                grupos.append(Grupo(nombre_grupo(cods), cods, a, False, giros, tipo))
    grupos.sort(key=lambda g: [TODOS_LOS_ACCESOS.index(g.acceso), TIPOS_CARRIL.index(g.tipo), g.nombre])
    for a in TODOS_LOS_ACCESOS:
        if a in geo.accesos and geo.accesos[a].cebra_ini is not None:
            cod = codigo_peatonal(a)
            grupos.append(Grupo(cod, [cod], a, True))
    return grupos


def clasificar(geo: Geometria, p: PuntoConflicto) -> int:
    """Decide si el conflicto exige fases separadas o puede resolverse cediendo el paso."""
    par = geo.inter.parametros
    ta, tb = p.tray_a, p.tray_b
    if p.tipo == "peatonal":
        cruza_al_salir = p.b == codigo_peatonal(ta.salida) and ta.clase != GIRO_U
        if not par.giro_con_peatones or par.fase_peatonal_exclusiva or not cruza_al_salir:
            return INCOMPATIBLE
        if ta.clase == DERECHA:
            return PERMITIDO
        # Una izquierda con carril y fase propios recibe flecha verde, que promete paso
        # libre: no puede coincidir con peatones. Sí cuando avanza junto con el directo.
        con_directo = any(
            clase_giro(ta.acceso, g) == DIRECTO
            for g in geo.inter.accesos[ta.acceso].carriles[ta.carril].giros)
        if ta.clase == IZQUIERDA and (par.izquierda_permisiva or con_directo):
            return PERMITIDO
        return INCOMPATIBLE
    if cede_a_bicicleta(p):
        return PERMITIDO if par.giro_con_bicicletas else INCOMPATIBLE
    if ta.acceso == tb.acceso and BICI in (ta.tipo, tb.tipo) and ta.clase == tb.clase == DIRECTO:
        return PERMITIDO  # se incorpora al carril mixto al salir; lo informa el diagnóstico
    if BRT in (ta.tipo, tb.tipo):
        return INCOMPATIBLE
    enfrentados = son_opuestos(ta.acceso, tb.acceso)
    if par.izquierda_permisiva and enfrentados and {ta.clase, tb.clase} & {IZQUIERDA, GIRO_U}:
        return PERMITIDO
    return INCOMPATIBLE


def cede_a_bicicleta(p: PuntoConflicto) -> bool:
    """Derecha sobre la bicicleta del mismo acceso que sigue derecho (Manual 2024, 6.2.5.4)."""
    ta, tb = p.tray_a, p.tray_b
    if tb is None or ta.acceso != tb.acceso:
        return False
    return any(x.tipo != BICI and x.clase == DERECHA and y.tipo == BICI and y.clase == DIRECTO
               for x, y in ((ta, tb), (tb, ta)))


def matriz_de_conflictos(
    geo: Geometria, grupos: list[Grupo], puntos: list[PuntoConflicto]
) -> np.ndarray:
    """Matriz simétrica con COMPATIBLE, PERMITIDO o INCOMPATIBLE para cada par de grupos."""
    de = {c: i for i, g in enumerate(grupos) for c in g.codigos}
    m = np.zeros((len(grupos), len(grupos)), dtype=int)
    for p in puntos:
        i, j = de[p.a], de[p.b]
        m[i, j] = m[j, i] = max(m[i, j], clasificar(geo, p))
    if geo.inter.parametros.fase_peatonal_exclusiva:
        for i, a in enumerate(grupos):
            for j, b in enumerate(grupos):
                if a.peatonal != b.peatonal:
                    m[i, j] = INCOMPATIBLE
    return m
