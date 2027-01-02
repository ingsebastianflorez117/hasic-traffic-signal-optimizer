"""Tiempos de seguridad: Manual de Señalización Vial 2024, 4.4.4, y RILSA, 2.5.

    tz = tü + tr - te        (en el Manual, Ti = Tp + (Dd + Lv) / Vd - De / Ve)

con tü el tiempo de paso, tr el de despeje y te el de entrada del que arranca.
El Manual define el tiempo de seguridad como el amarillo más un periodo de todo rojo. Por eso,
cuando despeja un vehículo, tz no baja de amarillo + 1 s (criterio HASIC). Ese piso cubre
también el de RILSA 2.5.2, tü + tr >= amarillo + 1.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .codificacion import BICI, BRT, CANAL, CRUCES_BICI, DIRECTO, MIXTO
from .conflictos import Grupo, PuntoConflicto, cruza_con_la_cebra, indice_de_grupos
from .geometria import REFUGIO_MINIMO, Geometria, corte_con_cebra
from .modelo import Acceso, Isla, Parametros, Volumen

GRAVEDAD = 9.8
VEHICULO, BUS_BRT, BICICLETA, PEATON = "vehículo", "BRT", "bicicleta", "peatón"
TODO_ROJO_MINIMO = 1  # s


@dataclass
class DetalleEntretiempo:
    """Cálculo del entretiempo para un punto de conflicto y un orden de paso."""

    despeja: str
    entra: str
    tipo: str
    usuario: str  # quién despeja: vehículo, bicicleta o peatón
    carril_despeja: str
    carril_entra: str
    s0: float  # distancia básica de despeje
    longitud: float
    v_despeje: float
    tu: float
    tr: float
    se: float
    v_entrada: float
    te: float
    tz: float
    ajustado: bool  # rige el piso de amarillo más todo rojo

    @property
    def tz_redondeado(self) -> int:
        return redondear_arriba(self.tz)

    @property
    def claves(self) -> tuple[str, str]:
        """Carril o código de cebra de quien despeja y de quien entra, como en PuntoConflicto."""
        return (self.despeja if self.carril_despeja == "cebra" else self.carril_despeja,
                self.entra if self.carril_entra == "cebra" else self.carril_entra)


def redondear_arriba(x: float) -> int:
    return max(0, math.ceil(x - 1e-6))


def amarillo(acc: Acceso, par: Parametros) -> int:
    """Duración del amarillo en segundos enteros, entre 3 y 5."""
    if par.metodo_amarillo == "cinematico":
        return min(5, max(3, redondear_arriba(amarillo_cinematico(acc, par))))
    return 3 if acc.velocidad <= 50 else 4 if acc.velocidad <= 60 else 5


def amarillo_cinematico(acc: Acceso, par: Parametros) -> float:
    """AM = TR + v / (2d + 2·g·i), en Valencia 2000, numeral 5.5.4.1."""
    v = acc.velocidad / 3.6
    return par.tiempo_reaccion + v / (
        2 * par.desaceleracion + 2 * GRAVEDAD * acc.pendiente / 100
    )


def tramos_cebra(geo: Geometria, a: str, cod: str = "") -> list[tuple[float, float]]:
    """Tramos que el peatón cruza sin parar. Los separan el refugio del separador y las islas.

    Con `cod`, solo los de esa parte del cruce. La bicicleta cruza de borde a borde.
    """
    if cod in CRUCES_BICI:
        return [(0.0, _largo_ciclo(geo, a))]
    if cod:
        parte = geo.accesos[a].parte(cod)
        if parte.clase == CANAL:
            return [(0.0, parte.fin)]
        dentro = [(max(i, parte.ini), min(f, parte.fin)) for i, f in tramos_cebra(geo, a)]
        return [t for t in dentro if t[1] - t[0] > 0.01] or [(parte.ini, parte.fin)]
    g, acc = geo.accesos[a], geo.inter.accesos[a]
    largo = g.longitud_cebra
    if acc.cebra.refugio and acc.separador > 0 and g.carriles and g.salidas:
        ini = g.medio[0] - g.lado_cebra[0]
        tramos = [(0.0, ini), (ini + acc.separador, largo)]
    else:
        tramos = [(0.0, largo)]
    for isla in geo.islas:
        if isla.vertices and isla.clase != "separator" and cubre_cebra(geo, a, isla):
            for i, f in isla_en_cebra(geo, a, isla):
                if f - i >= REFUGIO_MINIMO - 1e-6:
                    tramos = [t for u in tramos for t in _restar(u, i, f)]
    return tramos or [(0.0, largo)]


def _largo_ciclo(geo: Geometria, a: str) -> float:
    """La bicicleta cruza de borde a borde, también el canal de la derecha."""
    g = geo.accesos[a]
    return g.longitud_cebra + (g.via_canal.ancho if g.via_canal and g.via_canal.con_cruce else 0.0)


def _escala(geo: Geometria, a: str, cod: str = "") -> float:
    """De lo medido en el dibujo a la longitud que ingresó el usuario. El canal se mide siempre."""
    canal = cod and cod not in CRUCES_BICI and geo.accesos[a].parte(cod).clase == CANAL
    return 1.0 if canal else longitud_cruce(geo, a) / geo.accesos[a].longitud_cebra


def cubre_cebra(geo: Geometria, a: str, isla: Isla) -> bool:
    """La isla llega de un borde al otro de la cebra, así que protege todo su ancho."""
    g = geo.accesos[a]
    t = np.array(isla.vertices) @ g.u
    return t.min() <= g.cebra_ini + 0.01 and t.max() >= g.cebra_fin - 0.01


def _restar(tramo, i, f) -> list[tuple[float, float]]:
    a, b = tramo
    if f <= a or i >= b:
        return [tramo]
    return [(x, y) for x, y in ((a, i), (f, b)) if y - x > 0.01]


def isla_en_cebra(geo: Geometria, a: str, isla: Isla) -> list[tuple[float, float]]:
    """Partes del eje de la cebra que ocupa una isla, medidas desde un extremo del cruce."""
    return corte_con_cebra(geo.accesos[a], isla)


def longitud_cruce(geo: Geometria, a: str) -> float:
    """Longitud de la cebra: la que ingresó el usuario o la medida en el dibujo."""
    return geo.inter.accesos[a].cebra.longitud or geo.accesos[a].longitud_cebra


def largos_de_tramos(geo: Geometria, a: str, cod: str = "") -> list[float]:
    """Longitud de cada tramo del cruce, o de la parte `cod`, a la escala de la longitud ingresada."""
    escala = _escala(geo, a, cod)
    return [(f - i) * escala for i, f in tramos_cebra(geo, a, cod)]


def verde_minimo_peatonal(geo: Geometria, a: str, cod: str = "") -> int:
    """Manual 4.6.8.4: 7 s. RILSA 2.7.4: al menos la mitad del cruce.

    Con refugio: el tramo más largo, el refugio y la mitad del otro tramo. Con varios refugios
    rige el par de tramos vecinos más exigente. `cod` es la parte del cruce que tiene el semáforo.
    """
    par = geo.inter.parametros
    escala = _escala(geo, a, cod)
    tramos = tramos_cebra(geo, a, cod)
    largos = [(f - i) * escala for i, f in tramos]
    if len(tramos) == 1:
        recorrido = largos[0] / 2
    else:
        recorrido = max(
            max(largos[k : k + 2]) + (tramos[k + 1][0] - tramos[k][1]) + min(largos[k : k + 2]) / 2
            for k in range(len(tramos) - 1)
        )
    if cod in CRUCES_BICI:
        return redondear_arriba(max(par.verde_minimo_vehicular, recorrido / par.v_despeje_bicicleta))
    return redondear_arriba(max(par.verde_minimo_peatonal, recorrido / par.v_peaton))


def despeje_peatonal(geo: Geometria, a: str, cod: str = "") -> int:
    """Tiempo de paso más el de cruzar el tramo más largo a la velocidad de despeje."""
    largo, par = max(largos_de_tramos(geo, a, cod)), geo.inter.parametros
    if cod in CRUCES_BICI:
        return redondear_arriba(par.sobrepaso_bicicleta + largo / par.v_despeje_bicicleta)
    return redondear_arriba(par.sobrepaso_peaton + largo / par.v_peaton)


def detalles(geo: Geometria, puntos: list[PuntoConflicto]) -> list[DetalleEntretiempo]:
    """Entretiempo de cada punto de conflicto en los dos órdenes de paso."""
    salida = []
    for p in puntos:
        if p.tipo == "divergencia":
            continue  # no se despeja: los dos salen del mismo carril
        if cruza_con_la_cebra(p):
            continue  # la bicicleta espera en ese ramal: no lo cruza al terminar su verde
        if p.tipo == "peatonal":
            for usuario in _usuarios(geo, p.tray_a):
                salida.append(_despeja_vehiculo_entra_peaton(geo, p, usuario))
            salida.append(_despeja_peaton(geo, p))
        else:
            for sale, entra, s0, se in (
                (p.tray_a, p.tray_b, p.sa, p.sb), (p.tray_b, p.tray_a, p.sb, p.sa)
            ):
                for usuario in _usuarios(geo, sale):
                    salida.append(_vehiculos(geo, sale, entra, s0, se, p.tipo, usuario))
    return salida


def _usuarios(geo, tr) -> list[str]:
    """Usuarios que despejan por separado: el Manual pide un cálculo para cada uno."""
    if tr.tipo != MIXTO:
        return [BUS_BRT if tr.tipo == BRT else BICICLETA]
    acc = geo.inter.accesos[tr.acceso]
    bicicletas = acc.volumenes.get(tr.giro, Volumen()).bicicletas
    if tr.giro not in acc.giros_habilitados(BICI):  # las del carril bici van por el mixto
        bicicletas += acc.volumenes_bici.get(tr.giro, Volumen()).bicicletas
    con_bicicletas = geo.inter.parametros.despeje_bicicletas and bicicletas > 0
    return [VEHICULO, BICICLETA] if con_bicicletas else [VEHICULO]


def _despeje(geo, tr, s0, usuario):
    """Devuelve (tü, velocidad, longitud, tr) de quien despeja: vehículo, BRT o bicicleta."""
    par = geo.inter.parametros
    vehiculo = par.longitud_brt if usuario == BUS_BRT else par.longitud_vehiculo
    if usuario == BICICLETA:
        tu, v, largo = par.sobrepaso_bicicleta, par.v_despeje_bicicleta, 0.0
    elif tr.clase == DIRECTO and not tr.arco:
        tu, v, largo = par.sobrepaso_directo, par.v_despeje_directo, vehiculo
    else:
        cerrado = tr.radio_interior < 10
        v = par.v_despeje_giro_cerrado if cerrado else par.v_despeje_giro
        tu, largo = par.sobrepaso_giro, vehiculo
    return tu, v, largo, (s0 + largo) / v


def _v_entrada(par: Parametros, tr) -> float:
    """Velocidad de entrada en m/s de la corriente que arranca."""
    return par.v_entrada_bicicleta if tr.tipo == BICI else par.v_entrada_vehiculo / 3.6


def _con_piso(tu, tr, te, am) -> tuple[float, bool]:
    """Entretiempo de quien ve amarillo, y si rige el piso de amarillo más todo rojo."""
    tz, piso = tu + tr - te, am + TODO_ROJO_MINIMO
    return max(tz, piso), piso > tz + 1e-9


def _carril(tr) -> str:
    return tr.clave


def _vehiculos(geo, sale, entra, s0, se, tipo, usuario) -> DetalleEntretiempo:
    par = geo.inter.parametros
    tu, v, largo, tr = _despeje(geo, sale, s0, usuario)
    ve = _v_entrada(par, entra)
    te = se / ve
    tz, ajustado = _con_piso(tu, tr, te, amarillo(geo.inter.accesos[sale.acceso], par))
    return DetalleEntretiempo(
        sale.codigo, entra.codigo, tipo, usuario, _carril(sale), _carril(entra), s0,
        largo, v, tu, tr, se, ve, te, tz, ajustado,
    )


def _despeja_vehiculo_entra_peaton(geo, p, usuario) -> DetalleEntretiempo:
    """El peatón puede estar ya en el borde, así que su tiempo de entrada es cero."""
    par, t = geo.inter.parametros, p.tray_a
    a = p.cruce
    cebra, g = geo.inter.accesos[a].cebra, geo.accesos[a]
    ancho = cebra.ciclo.ancho if p.b in CRUCES_BICI else cebra.ancho
    # El punto de conflicto es el centro de la cebra; si mide más de 4 m, 2 m antes del final.
    s0 = p.sa + max(0.0, ancho / 2 - 2.0)
    if cebra.ciclo and not cebra.ciclo.propio and not t.por_canal and (
            g.ciclo_ini > g.cebra_ini) == (t.controlada or a != t.acceso):
        s0 += g.ciclo_fin - g.ciclo_ini  # las bicicletas pasan con los peatones, del lado más lejano
    tu, v, largo, tr = _despeje(geo, t, s0, usuario)
    tz, ajustado = _con_piso(tu, tr, 0.0, amarillo(geo.inter.accesos[t.acceso], par))
    return DetalleEntretiempo(
        p.a, p.b, "peatonal", usuario, _carril(t), "cebra", s0, largo, v, tu, tr,
        0.0, 0.0, 0.0, tz, ajustado,
    )


def _despeja_peaton(geo, p) -> DetalleEntretiempo:
    """El peatón recorre toda la calzada o, con refugio, el tramo donde está el conflicto."""
    par, a = geo.inter.parametros, p.cruce
    escala = _escala(geo, a, p.b)
    ve, cebra = _v_entrada(par, p.tray_a), geo.inter.accesos[a].cebra
    if p.b in CRUCES_BICI:  # circula en los dos sentidos: rige el que entra por el borde más lejano
        s0 = escala * max(p.franja[1], _largo_ciclo(geo, a) - p.franja[0])
        se = max(0.0, p.sa - cebra.ciclo.ancho / 2)
        tu, v, te = par.sobrepaso_bicicleta, par.v_despeje_bicicleta, se / ve
        return DetalleEntretiempo(
            p.b, p.a, "peatonal", BICICLETA, "cebra", _carril(p.tray_a), s0, 0.0, v, tu, s0 / v,
            se, ve, te, max(0.0, tu + s0 / v - te), False,
        )
    s0 = escala * max(
        f - i for i, f in _tramos_con_franja(geo, p) if i <= sum(p.franja) / 2 <= f
    )
    se = max(0.0, p.sa - cebra.ancho / 2)
    tu, tr, te = par.sobrepaso_peaton, s0 / par.v_peaton, se / ve
    return DetalleEntretiempo(
        p.b, p.a, "peatonal", PEATON, "cebra", _carril(p.tray_a), s0, 0.0, par.v_peaton, tu, tr,
        se, ve, te, max(0.0, tu + tr - te), False,
    )


def _tramos_con_franja(geo, p) -> list[tuple[float, float]]:
    """Tramos de la cebra; si la franja cae fuera de todos, se usa el cruce completo."""
    a = p.cruce
    tramos, medio = tramos_cebra(geo, a, p.b), sum(p.franja) / 2
    if any(i <= medio <= f for i, f in tramos):
        return tramos
    parte = geo.accesos[a].parte(p.b)
    return [(parte.ini, parte.fin)]


def matriz_de_entretiempos(grupos: list[Grupo], lista: list[DetalleEntretiempo]) -> np.ndarray:
    """Entretiempo entero que rige cuando la fila despeja y la columna entra (NaN: no hay)."""
    de = indice_de_grupos(grupos)
    m = np.full((len(grupos), len(grupos)), np.nan)
    for d in lista:
        i, j = (de[c] for c in d.claves)
        if i == j or not (grupos[i].semaforo and grupos[j].semaforo):
            continue
        m[i, j] = np.nanmax([m[i, j], d.tz_redondeado])
    return m


def detalle_que_rige(
    grupos: list[Grupo], lista: list[DetalleEntretiempo]
) -> list[tuple[int, int, DetalleEntretiempo]]:
    """El cálculo más desfavorable de cada par de grupos."""
    de = indice_de_grupos(grupos)
    peor: dict[tuple[int, int], DetalleEntretiempo] = {}
    for d in lista:
        k = tuple(de[c] for c in d.claves)
        if k[0] == k[1] or not all(grupos[i].semaforo for i in k):
            continue
        if k not in peor or d.tz > peor[k].tz + 1e-9:
            peor[k] = d
    return [(i, j, d) for (i, j), d in sorted(peor.items(), key=lambda x: x[0])]
