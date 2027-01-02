"""Puntos de conflicto, grupos semafóricos y matriz de conflictos."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .codificacion import (
    BICI,
    BRT,
    CANAL,
    CICLO,
    CRUCES_BICI,
    DERECHA,
    DIRECTO,
    ENTRADA,
    GIRO_U,
    IZQUIERDA,
    MIXTO,
    NOMBRE_ACCESO,
    NOMBRE_TIPO,
    PEATON,
    SALIDA,
    TIPOS_CARRIL,
    TODOS_LOS_ACCESOS,
    USUARIO,
    clase_giro,
    codigo_flujo,
    nombre_giro,
    nombre_grupo,
    son_opuestos,
)
from .geometria import Geometria, Trayectoria, cortes_de_lineas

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
    tipo: str  # "cruce", "convergencia", "divergencia", "proximidad" o "peatonal"
    x: float
    y: float
    sa: float
    sb: float = 0.0
    tray_a: Trayectoria | None = None
    tray_b: Trayectoria | None = None
    franja: tuple[float, float] = (0.0, 0.0)
    cruce: str = ""  # acceso de la cebra, en los conflictos con peatones
    en_acceso: bool = False  # divergencia donde nace un carril, antes de la línea de detención

    @property
    def claves(self) -> tuple[str, str]:
        """Carril de cada corriente (N1) o código de la cebra: identifican el grupo semafórico."""
        return self.tray_a.clave, self.tray_b.clave if self.tray_b else self.b

    @property
    def usuarios(self) -> tuple[str, str]:
        """Usuarios de las dos corrientes: vehicle, brt, bici o ped."""
        cruza = USUARIO[BICI] if self.b in CRUCES_BICI else PEATON
        return USUARIO[self.tray_a.tipo], USUARIO[self.tray_b.tipo] if self.tray_b else cruza


@dataclass
class Grupo:
    """Grupo semafórico: movimientos que reciben siempre la misma indicación."""

    nombre: str
    codigos: list[str]
    acceso: str
    peatonal: bool = False
    giros: list[str] = field(default_factory=list)
    tipo: str = MIXTO
    carriles: list[int] = field(default_factory=list)
    semaforo: bool = True  # False si solo cede el paso: entrada de una glorieta o derecha canalizada
    parte: str = ""  # de la cebra, si es peatonal: ENTRADA, SALIDA, CANAL o CICLO; vacío: completa
    salida: bool = False  # salida de una glorieta que se detiene ante la cebra

    @property
    def claves(self) -> list[str]:
        if self.peatonal:
            return self.codigos
        return [f"{'s' if self.salida else ''}{self.acceso}{i + 1}" for i in self.carriles]

    @property
    def descripcion(self) -> str:
        return self._descripcion() + ("" if self.semaforo else " (sin semáforo)")

    def _descripcion(self) -> str:
        lado = NOMBRE_ACCESO[self.acceso]
        if self.peatonal:
            que = {ENTRADA: "Peatones, entrada", SALIDA: "Peatones, salida", CANAL: "Peatones, canal de la derecha",
                   CICLO: "Bicicletas, cruce"}.get(self.parte, "Peatones, cruce")
            return f"{que} del acceso {lado}"
        if self.salida:
            return f"Salida por el {lado}, ante la cebra"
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
            if ta.senda or tb.senda:
                puntos += _con_la_senda(ta, tb)
            elif ta.arco and tb.arco:
                puntos += _en_el_anillo(ta, tb)
            elif ta.acceso != tb.acceso or ta.tipo != tb.tipo or _de_otra_calzada(geo, ta, tb):
                puntos += _entre_vehiculos(ta, tb, geo.inter.complejo)
            elif geo.inter.complejo and ta.carril == tb.carril:
                puntos += _divergencia(ta, tb)
        puntos += _con_peatones(geo, ta)
    for t in geo.salidas_controladas():
        puntos += _con_peatones(geo, t)
    return puntos + _nacen_en_el_acceso(geo)


def _de_otra_calzada(geo: Geometria, ta: Trayectoria, tb: Trayectoria) -> bool:
    """Del mismo acceso, pero uno por la calzada central y otro por la lateral."""
    g = geo.accesos[ta.acceso]
    return g.calzada(ta.carril) != g.calzada(tb.carril)


def _punto(tipo, ta: Trayectoria, tb: Trayectoria, sa: float, sb: float) -> PuntoConflicto:
    x, y = ta.en(sa)
    return PuntoConflicto(ta.codigo, tb.codigo, tipo, float(x), float(y), float(sa), float(sb), ta, tb)


def _divergencia(ta: Trayectoria, tb: Trayectoria) -> list[PuntoConflicto]:
    """Donde se separan dos movimientos que salen del mismo carril, como la derecha y el directo."""
    largo = min(ta.s[-1], tb.s[-1])
    s = np.linspace(0, largo, int(largo / 0.1) + 2)
    lejos = np.linalg.norm(ta.en(s) - tb.en(s), axis=-1) > SEPARACION_CONVERGENCIA
    if not lejos.any():
        return []
    donde = s[int(lejos.argmax())]
    return [_punto("divergencia", ta, tb, donde, donde)]


def _nacen_en_el_acceso(geo: Geometria) -> list[PuntoConflicto]:
    """Donde un carril (BRT, bici o de giro) se separa de otro antes de la línea de detención."""
    puntos = []
    for n in geo.nacimientos:
        a, b = (_principal(geo, n.acceso, i) for i in (n.carril, n.origen))
        if a and b:
            x, y = (float(v) for v in n.punto)
            s = -float(np.linalg.norm(n.punto - n.linea[-1]))
            puntos.append(PuntoConflicto(a.codigo, b.codigo, "divergencia", x, y, s, s, a, b,
                                         en_acceso=True))
    return puntos


def _principal(geo: Geometria, a: str, i: int) -> Trayectoria | None:
    """Movimiento que representa a un carril: el directo o, si no lo tiene, el primero."""
    lista = [t for t in geo.trayectorias if (t.acceso, t.carril) == (a, i)]
    return min(lista, key=lambda t: t.clase != DIRECTO, default=None)


def _en_el_anillo(ta: Trayectoria, tb: Trayectoria) -> list[PuntoConflicto]:
    """Conflictos entre dos recorridos de una glorieta.

    Por el mismo carril del anillo: una M donde se incorpora el que llega después y una D donde sale
    el primero. Por carriles distintos: una X donde el recorrido de uno corta el del otro y una M
    si terminan en el mismo carril de salida.
    """
    mismo_carril = (ta.acceso, ta.carril) == (tb.acceso, tb.carril)
    misma_salida = (ta.salida, ta.carril_salida) == (tb.salida, tb.carril_salida)
    if ta.arco.carril != tb.arco.carril:
        if mismo_carril:
            return _divergencia(ta, tb)
        return _entre_vehiculos(ta, tb, True) if misma_salida else [
            _punto("cruce", ta, tb, sa, sb) for sa, sb in _intersecciones(ta, tb)]
    puntos = []
    for x, y in ((ta, tb), (tb, ta)):
        entra = y.arco.avance(x.arco.inicio)  # el recorrido `x` se incorpora delante de `y`
        if not mismo_carril and entra < y.arco.giro and (entra or x is ta):
            puntos.append(("convergencia", x, x.arco.s_ini, y, y.arco.distancia(entra)))
        sale = y.arco.avance(x.arco.fin)
        if not misma_salida and 1e-6 < sale < y.arco.giro - 1e-6:
            puntos.append(("divergencia", x, x.arco.s_fin, y, y.arco.distancia(sale)))
    return [_punto(tipo, ta, tb, *((sx, sy) if x is ta else (sy, sx))) for tipo, x, sx, y, sy in puntos]


def _con_la_senda(ta: Trayectoria, tb: Trayectoria) -> list[PuntoConflicto]:
    """Donde la bicicleta que rodea la glorieta por su senda cruza las entradas y salidas de otros ramales.

    Las bicicletas van todas en el mismo sentido por la senda y no se cuentan entre ellas.
    """
    if ta.senda and tb.senda:
        return []
    if (ta.salida, ta.carril_salida) == (tb.salida, tb.carril_salida):
        return _entre_vehiculos(ta, tb, True)  # sale por un carril mixto
    return [_punto("cruce", ta, tb, sa, sb) for sa, sb in _intersecciones(ta, tb)]


def cruza_con_la_cebra(p: PuntoConflicto) -> bool:
    """Bicicleta de la senda en otro ramal: espera allí, como el peatón, y no depende de su semáforo."""
    ta, tb = p.tray_a, p.tray_b
    if tb:
        return ta.senda or tb.senda
    return ta.senda and p.cruce != ta.acceso


def lugares(puntos: list[PuntoConflicto], tipo: str, radio: float = 1.5) -> int:
    """Sitios distintos de la calzada donde hay puntos de un tipo: varios pares coinciden en cada uno."""
    centros: list[tuple[float, float]] = []
    for p in puntos:
        if p.tipo == tipo and all(np.hypot(p.x - x, p.y - y) > radio for x, y in centros):
            centros.append((p.x, p.y))
    return len(centros)


def _entre_vehiculos(ta: Trayectoria, tb: Trayectoria, complejo=False) -> list[PuntoConflicto]:
    def punto(tipo, sa, sb):
        return _punto(tipo, ta, tb, sa, sb)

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
    """Cruces del recorrido con cada cebra y con su cicloruta."""
    # Si la salida tiene semáforo propio, su conflicto con la cebra es de ese semáforo.
    accesos = {tr.acceso} if geo.inter.solo_cebras else {tr.acceso, tr.salida}
    puntos = []
    for a in sorted(accesos):
        g = geo.accesos[a]
        if tr.por_canal and a == tr.acceso and not g.via_canal.despues:
            puntos += _con_el_canal(g, tr)
            continue
        if g.cebra_ini is None:
            continue
        if tr.por_canal and a != tr.acceso and (geo.anillo or (g.cebra_ini + g.cebra_fin) / 2 < sum(g.curvas[1][:2])):
            continue  # se incorpora después de la cebra, que termina en la isla
        puntos += _con_la_franja(g, tr, (g.cebra_ini + g.cebra_fin) / 2, [p for p in g.partes if p.clase != CICLO])
        puntos += _con_la_franja(g, tr, ((g.ciclo_ini or 0) + (g.ciclo_fin or 0)) / 2,
                                 [p for p in g.partes if p.clase == CICLO])
    return puntos


def _con_el_canal(g, tr: Trayectoria) -> list[PuntoConflicto]:
    """Cruce peatonal y ciclista del canal de la derecha, perpendiculares a él."""
    via, puntos = g.via_canal, []
    for p in g.partes:
        if p.clase == CANAL or p.clase == CICLO and via.con_cruce:
            # El cruce de las bicicletas sigue al de la entrada: sus distancias se suman.
            ini = g.longitud_cebra if p.clase == CICLO else 0.0
            a, b = via.cruce(p.clase == CICLO)
            corte = cortes_de_lineas(tr.puntos, [a, b])
            if corte:
                k, xy = corte[0]
                i = int(k)
                s = tr.s[i] + (k - i) * (tr.s[i + 1] - tr.s[i])
                centro = ini + float(np.linalg.norm(xy - a))
                franja = max(ini, centro - tr.ancho / 2), min(ini + via.ancho, centro + tr.ancho / 2)
                puntos.append(PuntoConflicto(tr.codigo, p.codigo, "peatonal", *map(float, xy), float(s), tray_a=tr,
                                             franja=franja, cruce=g.nombre))
    return puntos


def _con_la_franja(g, tr: Trayectoria, medio: float, partes) -> list[PuntoConflicto]:
    """Puntos donde el recorrido corta la línea a la distancia `medio` del centro."""
    puntos = []
    if partes:
        rel_t = tr.puntos @ g.u
        rel_o = tr.puntos @ g.r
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
            parte = min(partes, key=lambda p: max(p.ini - centro, centro - p.fin))
            if g.ciclo_central and max(parte.ini - centro, centro - parte.fin) > tr.ancho / 2 - 0.01:
                continue  # la bicicleta pasa por la plataforma central, entre las dos mitades
            x, y = tr.en(s)
            puntos.append(
                PuntoConflicto(
                    tr.codigo, parte.codigo, "peatonal", float(x), float(y), float(s),
                    tray_a=tr, franja=franja, cruce=g.nombre,
                )
            )
    return puntos


def formar_grupos(geo: Geometria) -> list[Grupo]:
    """Los movimientos que comparten un carril quedan en el mismo grupo semafórico.

    Cada tipo de carril (mixto, BRT, bici) tiene su propia señal y por tanto su propio grupo. En una
    glorieta la señal es una por acceso o una por carril, según su modo.
    """
    grupos = []
    modo = geo.inter.glorieta.modo if geo.inter.glorieta else ""
    for a in TODOS_LOS_ACCESOS:
        if a not in geo.accesos:
            continue
        orden = (DIRECTO, IZQUIERDA, DERECHA, GIRO_U)
        for tipo in TIPOS_CARRIL:
            conjuntos: list[tuple[set[str], list[int]]] = []  # movimientos y carriles
            for i, carril in enumerate(geo.inter.accesos[a].carriles):
                if carril.tipo != tipo:
                    continue
                nuevo, propios = set(carril.giros), [i]
                canal = geo.inter.por_el_canal(a, i)
                if not nuevo:
                    continue  # cicloruta que termina en el acceso: no entra al cruce
                for c in [c for c in conjuntos if _misma_senal(modo, c[0], nuevo)
                          and geo.inter.por_el_canal(a, c[1][0]) == canal]:
                    nuevo |= c[0]
                    propios = c[1] + propios
                    conjuntos.remove(c)
                conjuntos.append((nuevo, propios))
            for c, propios in conjuntos:
                giros = sorted(c, key=lambda g: (orden.index(clase_giro(a, g)), g))
                cods = [codigo_flujo(a, g, tipo) for g in giros]
                nombre = nombre_grupo(cods)
                if modo == "per_lane":
                    nombre += f" ({a}{propios[0] + 1})"
                elif nombre in {g.nombre for g in grupos}:
                    nombre += " canal"  # la misma derecha por la calzada y por el canal
                grupos.append(Grupo(nombre, cods, a, False, giros, tipo, propios, not geo.inter.cede(a, propios[0])))
    grupos.sort(key=lambda g: [TODOS_LOS_ACCESOS.index(g.acceso), TIPOS_CARRIL.index(g.tipo), g.nombre])
    for a in TODOS_LOS_ACCESOS:
        if a in geo.accesos:
            partes = geo.accesos[a].partes
            sola = sum(p.clase in (ENTRADA, SALIDA) for p in partes) == 1
            for p in partes:
                grupos.append(Grupo(p.codigo, [p.codigo], a, True, semaforo=not geo.inter.cruce_sin_semaforo(a, p.codigo),
                                    parte="" if sola and p.clase in (ENTRADA, SALIDA) else p.clase))
    for a in dict.fromkeys(t.acceso for t in geo.salidas_controladas()):
        nombre = f"Salida {a}"
        grupos.append(Grupo(nombre, [nombre], a, carriles=list(range(len(geo.accesos[a].salidas))), salida=True))
    return grupos


def _misma_senal(modo: str, giros: set[str], otros: set[str]) -> bool:
    if modo == "per_lane":
        return False
    return bool(modo) or bool(giros & otros)


def indice_de_grupos(grupos: list[Grupo]) -> dict[str, int]:
    """Grupo de cada carril de entrada (N1, N2...) y de cada cebra (21, 22...)."""
    return {c: i for i, g in enumerate(grupos) for c in g.claves}


def clasificar(geo: Geometria, p: PuntoConflicto) -> int:
    """Decide si el conflicto exige fases separadas o puede resolverse cediendo el paso.

    La divergencia no exige nada: los dos vehículos van uno detrás del otro.
    """
    par = geo.inter.parametros
    ta, tb = p.tray_a, p.tray_b
    if p.tipo == "divergencia":
        return COMPATIBLE
    if tb and geo.inter.solo_cebras:
        return PERMITIDO  # el semáforo protege la cebra; en el anillo la entrada cede el paso
    inter = geo.inter
    if ta.controlada:
        return INCOMPATIBLE
    if inter.cede(ta.acceso, ta.carril) or (inter.cede(tb.acceso, tb.carril) if tb else inter.cruce_sin_semaforo(p.cruce, p.b)):
        return PERMITIDO  # señal SR-02: cede el paso a quien circula por el anillo y al peatón
    if cruza_con_la_cebra(p):
        return PERMITIDO
    if ta.arco and p.tipo == "peatonal":
        # Del anillo siempre se sale girando a la derecha. RILSA pide fase propia si sale por dos carriles.
        cede = (par.giro_con_peatones and not par.fase_peatonal_exclusiva
                and p.sa > ta.arco.s_fin and len(geo.accesos[ta.salida].salidas) == 1)
        return PERMITIDO if cede else INCOMPATIBLE
    if p.tipo == "peatonal":
        cruza_al_salir = p.cruce == ta.salida and ta.clase != GIRO_U
        cede = par.giro_con_bicicletas if p.b in CRUCES_BICI else par.giro_con_peatones
        if not cede or par.fase_peatonal_exclusiva or not cruza_al_salir:
            return INCOMPATIBLE
        if ta.clase == DERECHA:
            return PERMITIDO
        # Una izquierda con carril y fase propios recibe flecha verde, que promete paso
        # libre: no puede coincidir con peatones. Sí cuando avanza junto con el directo.
        con_directo = any(
            clase_giro(ta.acceso, g) == DIRECTO
            for g in geo.inter.accesos[ta.acceso].carriles[ta.carril].giros)
        if ta.clase == IZQUIERDA and (inter.izquierda_cede(ta.acceso) or con_directo):
            return PERMITIDO
        return INCOMPATIBLE
    if cede_a_bicicleta(p):
        return PERMITIDO if par.giro_con_bicicletas else INCOMPATIBLE
    if ta.acceso == tb.acceso and BICI in (ta.tipo, tb.tipo) and ta.clase == tb.clase == DIRECTO:
        return PERMITIDO  # se incorpora al carril mixto al salir; lo informa el diagnóstico
    if BRT in (ta.tipo, tb.tipo):
        return INCOMPATIBLE
    giran = [t.acceso for t in (ta, tb) if t.clase in (IZQUIERDA, GIRO_U)]
    enfrentados = son_opuestos(ta.acceso, tb.acceso) and not (ta.arco or tb.arco)
    if enfrentados and giran and all(map(inter.izquierda_cede, giran)):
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
    de = indice_de_grupos(grupos)
    m = np.zeros((len(grupos), len(grupos)), dtype=int)
    for p in puntos:
        i, j = (de[c] for c in p.claves)
        if i == j:
            continue
        m[i, j] = m[j, i] = max(m[i, j], clasificar(geo, p))
    if geo.inter.parametros.fase_peatonal_exclusiva:
        for i, a in enumerate(grupos):
            for j, b in enumerate(grupos):
                if a.peatonal != b.peatonal and a.semaforo and b.semaforo:
                    m[i, j] = INCOMPATIBLE
    return m
