"""Demanda en automóviles directos equivalentes (ADE) y flujo de saturación por carril."""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np

from . import ingenieria as it
from .codificacion import (
    BICI,
    BRT,
    CRUCES_BICI,
    DERECHA,
    DIRECTO,
    GIRO_U,
    IZQUIERDA,
    MIXTO,
    TIPOS_CARRIL,
    clase_giro,
    codigo_flujo,
    destino,
)
from .conflictos import PERMITIDO, Grupo, PuntoConflicto, clasificar, indice_de_grupos
from .geometria import Geometria
from .glorieta import Seccion, capacidad_cediendo, coeficientes
from .modelo import TIPOS_VEHICULO, Interseccion, Parametros, Volumen

PASOS_REPARTO = 200
BRECHA_CRITICA, INTERVALO_SEGUIMIENTO = 6.2, 3.3  # s, derecha desde la vía secundaria (HCM)
# Automóviles equivalentes en una glorieta (INVIAS 2008, tabla 6.9), para los flujos sin semáforo.
EQ_GLORIETA = {"eq_livianos": 1.0, "eq_buses": 2.8, "eq_camiones": 2.8, "eq_motos": 0.75, "eq_bicicletas": 0.5}
EQ_BICI_ANILLO = EQ_GLORIETA["eq_bicicletas"]


@dataclass
class CarrilCargado:
    acceso: str
    indice: int
    grupo: int
    flujos: dict[str, float] = field(default_factory=dict)  # ADE/h por movimiento
    saturacion: float = 0.0  # ADE por hora de verde (bicicletas en un carril bici)
    tipo: str = MIXTO
    cede: bool = False  # entrada de una glorieta sin semáforo
    circulante: float = 0.0  # vc: ADE/h que pasan por el anillo frente a la entrada
    brecha: tuple[float, float] | None = None  # A y B de c = A·e^(-B·vc)
    factores: dict[str, float] = field(default_factory=dict)  # los del método "ajustada"
    llegada: int = it.ALEATORIA
    cola_inicial: float = 0.0  # ADE
    aguas_arriba: float = 0.0  # Xu

    @property
    def flujo(self) -> float:
        return sum(self.flujos.values())

    @property
    def carga(self) -> float:
        """Factor de carga y = q / s."""
        return self.flujo / self.saturacion


@dataclass
class Demanda:
    """Volumen de un movimiento y el tipo de carril por el que circula."""

    acceso: str
    giro: str
    origen: str  # a qué usuario corresponde el volumen: "mixed", "brt" o "bici"
    carril: str | None  # tipo de carril que lo atiende; None si ninguno permite el movimiento
    volumen: Volumen


def asignar_demanda(inter: Interseccion) -> list[Demanda]:
    """Lleva cada volumen a su tipo de carril o, si no existe, a los carriles mixtos."""
    lista = []
    for a, acc in inter.accesos.items():
        for origen in TIPOS_CARRIL:
            for g, v in acc.volumenes_de(origen).items():
                carril = next((t for t in (origen, MIXTO) if g in acc.giros_habilitados(t)), None)
                lista.append(Demanda(a, g, origen, carril, v))
    return lista


def flujo_en_el_anillo(d: Demanda, par: Parametros) -> float:
    """ADE/h de una demanda que entra o circula sin semáforo, con las equivalencias del INVIAS para glorietas."""
    if d.carril == BICI:
        return EQ_BICI_ANILLO * d.volumen.bicicletas / d.volumen.fhp
    return flujo_de_demanda(d, replace(par, **EQ_GLORIETA))


def _por_corriente(asignadas: list[Demanda], flujo) -> dict[tuple[str, str, str], float]:
    flujos: dict[tuple[str, str, str], float] = {}
    for d in asignadas:
        if d.carril:
            k = d.acceso, d.giro, d.carril
            flujos[k] = flujos.get(k, 0.0) + flujo(d)
    return flujos


def secciones_del_anillo(geo: Geometria) -> list[Seccion]:
    """Tramos de entrecruzamiento con su demanda en vehículos mixtos por hora."""
    return geo.anillo.secciones(_por_corriente(
        asignar_demanda(geo.inter), lambda d: d.volumen.total / d.volumen.fhp))


def flujo_de_demanda(d: Demanda, par: Parametros) -> float:
    """Flujo en las unidades del carril: bicicletas/h en el carril bici y ADE/h en los demás."""
    if d.carril == BICI:
        return d.volumen.bicicletas / d.volumen.fhp
    if d.origen == BRT:
        return d.volumen.buses * par.eq_brt / d.volumen.fhp
    return flujo_equivalente(d.volumen, par)


def flujo_equivalente(v: Volumen, par: Parametros) -> float:
    """Volumen en ADE/h llevado al cuarto de hora de máxima demanda: q = Σ(V·E) / FHP."""
    return sum(getattr(v, t) * getattr(par, f"eq_{t}") for t in TIPOS_VEHICULO) / v.fhp


def saturacion_carril(par: Parametros, pendiente: float, giros) -> float:
    """s = s0 · f_sitio · (1 - 0.03·i) / (1 + 1.53·Σ(p/r)).

    `giros` son pares (proporción del flujo del carril, radio de giro). Con un carril
    exclusivo de giro (p = 1) queda la expresión de Webster s = s0 / (1 + 1.53/r).
    """
    friccion = sum(p / max(r, 1.0) for p, r in giros if math.isfinite(r))
    return (
        par.saturacion_base * par.factor_sitio * (1 - 0.03 * pendiente) / (1 + 1.53 * friccion)
    )


def carga_de_salida(geo: Geometria, a: str) -> float:
    """Factor de carga de una salida con semáforo: todo lo que sale por `a`, repartido en sus carriles."""
    par = geo.inter.parametros
    llegan = sum(flujo_de_demanda(d, par) for d in asignar_demanda(geo.inter)
                 if d.carril and d.carril != BICI and destino(d.acceso, d.giro) == a)
    carriles = max(1, sum(t != BICI for t in geo.accesos[a].tipos_salida))
    return llegan / carriles / saturacion_carril(par, 0.0, [])


def _canal_cediendo(geo: Geometria, a: str, asignadas: list[Demanda]) -> dict:
    """Datos de la derecha canalizada que cede el paso al flujo por carril de la vía a la que entra.

    c = 3600/tf · e^(-(tc - tf/2)·vc/3600), la fórmula de Siegloch con las brechas del HCM para la derecha.
    """
    canal = next(t for t in geo.trayectorias if (t.acceso, t.carril) == (a, len(geo.accesos[a].carriles) - 1))
    llegan = sum(flujo_de_demanda(d, geo.inter.parametros) for d in asignadas
                 if d.carril and d.carril != BICI and d.acceso != a and destino(d.acceso, d.giro) == canal.salida)
    vc = llegan / max(1, sum(t != BICI for t in geo.accesos[canal.salida].tipos_salida))
    return {"cede": True, "circulante": vc,
            "brecha": (3600 / INTERVALO_SEGUIMIENTO, (BRECHA_CRITICA - INTERVALO_SEGUIMIENTO / 2) / 3600)}


def cargas_de_grupos(geo: Geometria, grupos: list[Grupo], carriles: list[CarrilCargado]) -> np.ndarray:
    """Factor de carga de cada grupo: el de su carril más cargado. Los peatones y quien cede quedan en cero."""
    carga = np.zeros(len(grupos))
    for c in carriles:
        if grupos[c.grupo].semaforo:
            carga[c.grupo] = max(carga[c.grupo], c.carga)
    for i, g in enumerate(grupos):
        if g.salida:
            carga[i] = carga_de_salida(geo, g.acceso)
    return carga


def equivalentes_de_giro(geo: Geometria, puntos: list[PuntoConflicto]) -> dict[tuple[str, int, str], float]:
    """Equivalente de cada vuelta (acceso, carril, giro) según quién se le opone con el mismo verde.

    El flujo opuesto es el de los directos, en vehículos por hora, como en el ejemplo 13.2. El libro no trata
    las motos: aquí, igual que las bicicletas, cuentan por su equivalencia (criterio HASIC).
    """
    inter, par = geo.inter, geo.inter.parametros
    opuestos: dict[tuple, set] = {}
    peatones: dict[tuple, float] = {}
    for p in puntos:
        if clasificar(geo, p) != PERMITIDO:
            continue
        if p.tipo == "peatonal":
            if p.b not in CRUCES_BICI:
                k = p.tray_a.acceso, p.tray_a.carril, p.tray_a.giro
                peatones[k] = max(peatones.get(k, 0.0), inter.accesos[p.cruce].cebra.volumen)
            continue
        for t, otra in ((p.tray_a, p.tray_b), (p.tray_b, p.tray_a)):
            if t.clase in (IZQUIERDA, GIRO_U):
                rivales = opuestos.setdefault((t.acceso, t.carril, t.giro), set())
                if otra.clase == DIRECTO and otra.acceso != t.acceso and otra.tipo != BICI:
                    rivales.add((otra.acceso, otra.carril))

    directos: dict[str, float] = {}
    for d in asignar_demanda(inter):
        if d.carril and d.carril != BICI and clase_giro(d.acceso, d.giro) == DIRECTO:
            v = d.volumen
            directos[d.acceso] = directos.get(d.acceso, 0.0) + (
                v.livianos + v.buses + v.camiones + v.motos * par.eq_motos + v.bicicletas * par.eq_bicicletas)

    salida = {}
    for t in geo.trayectorias:
        k = t.acceso, t.carril, t.giro
        if t.clase == DERECHA:
            salida[k] = it.equivalente_derecha(peatones.get(k, 0.0))
        elif t.clase in (IZQUIERDA, GIRO_U):
            salida[k] = it.IZQUIERDA_PROTEGIDA
            if k in opuestos:
                flujo = sum(directos.get(a, 0.0) for a in {a for a, _ in opuestos[k]})
                salida[k] = it.equivalente_izquierda(flujo, len(opuestos[k]))
    return salida


def cargar_carriles(
    geo: Geometria, grupos: list[Grupo], puntos: list[PuntoConflicto], metodo: str = ""
) -> list[CarrilCargado]:
    """Reparte la demanda entre los carriles de cada acceso igualando el factor de carga.

    `metodo` es el de capacidad; vacío, el de los parámetros.
    """
    par = geo.inter.parametros
    ajustada = (metodo or par.metodo_capacidad) == "ajustada"
    # En el anillo el libro no da equivalentes: ahí sigue la reducción por radio de Webster.
    equivalentes = equivalentes_de_giro(geo, puntos) if ajustada and not geo.anillo else {}
    de = indice_de_grupos(grupos)
    radio = {
        (t.acceso, t.carril, t.giro): t.radio_interior + t.ancho / 2 for t in geo.trayectorias
    }
    permisivos = {
        c
        for p in puntos
        if not geo.anillo and p.tipo != "peatonal" and clasificar(geo, p) == PERMITIDO
        for c, t in ((p.a, p.tray_a), (p.b, p.tray_b))
        if t.clase in (IZQUIERDA, GIRO_U)
    }

    asignadas = asignar_demanda(geo.inter)
    sin_semaforo = geo.inter.sin_semaforo
    circulante, en_anillo = {}, {}
    if any(map(sin_semaforo, geo.accesos)):
        en_anillo = _por_corriente(asignadas, lambda d: flujo_en_el_anillo(d, par))
        circulante = {a: geo.anillo.circulante(a, en_anillo) for a in filter(sin_semaforo, geo.accesos)}

    def por_brechas(a: str, i: int) -> dict:
        """Datos del carril `i` de una entrada que cede el paso."""
        if not sin_semaforo(a):
            return _canal_cediendo(geo, a, asignadas)
        glorieta, tipos = geo.inter.glorieta, geo.accesos[a].tipos
        if tipos[i] == BICI and glorieta.senda_bici:
            return {"cede": True}  # no entra al anillo
        motorizados = [k for k, t in enumerate(tipos) if t != BICI]
        derecha = tipos[i] == BICI or i == motorizados[-1]
        return {"cede": True, "circulante": circulante[a], "brecha": coeficientes(
            glorieta.capacidad, len(motorizados), len(geo.anillo.radios), derecha)}

    def saturacion(c: CarrilCargado) -> float:
        acc, total = geo.inter.accesos[c.acceso], c.flujo
        if c.brecha:
            capacidad = capacidad_cediendo(c.circulante, *c.brecha)
            return capacidad / EQ_BICI_ANILLO if c.tipo == BICI else capacidad
        if c.tipo == BICI:
            return par.saturacion_bici
        if equivalentes:
            proporciones = [(c.flujos[codigo_flujo(c.acceso, g, c.tipo)] / total if total else 1 / len(c.flujos), g)
                            for g in acc.carriles[c.indice].giros]
            c.factores["giros"] = it.factor_giros(
                (p, equivalentes.get((c.acceso, c.indice, g), 1.0)) for p, g in proporciones)
            return par.saturacion_base * par.factor_sitio * math.prod(c.factores.values())
        giros = [
            (
                c.flujos[codigo_flujo(c.acceso, g, c.tipo)] / total if total else 1 / len(c.flujos),
                radio.get((c.acceso, c.indice, g), math.inf),
            )
            for g in acc.carriles[c.indice].giros
            if geo.anillo or clase_giro(c.acceso, g) != DIRECTO
        ]
        if ajustada:
            return saturacion_carril(par, 0.0, giros) * math.prod(c.factores.values())
        return saturacion_carril(par, acc.pendiente, giros)

    def factores(a: str, i: int) -> dict[str, float]:
        """Factores del carril que no dependen de los giros (12.34)."""
        acc = geo.inter.accesos[a]
        borde = max((k for k, c in enumerate(acc.carriles)
                     if c.giros and c.tipo == MIXTO and not geo.inter.por_el_canal(a, k)), default=-1)
        return {
            "ancho": it.factor_ancho(acc.carriles[i].ancho), "pendiente": it.factor_pendiente(acc.pendiente),
            "estacionamiento": it.factor_estacionamiento(acc.maniobras) if acc.estacionamiento and i == borde else 1.0,
            "buses": it.factor_buses(acc.buses_paradero) if i == borde else 1.0,
        }

    resultado = []
    for a in geo.accesos:
        acc = geo.inter.accesos[a]
        carriles = [
            CarrilCargado(a, i, de[f"{a}{i + 1}"],
                          {codigo_flujo(a, g, c.tipo): 0.0 for g in c.giros}, tipo=c.tipo,
                          factores=factores(a, i) if ajustada and c.tipo != BICI and not geo.inter.cede(a, i) else {},
                          **({} if c.tipo == BICI or geo.inter.cede(a, i) else {
                              "llegada": acc.tipo_llegada, "cola_inicial": acc.cola_inicial,
                              "aguas_arriba": acc.saturacion_aguas_arriba}),
                          **(por_brechas(a, i) if geo.inter.cede(a, i) else {}))
            for i, c in enumerate(acc.carriles) if c.giros
        ]

        demanda = {}
        for c in acc.carriles:
            demanda |= {codigo_flujo(a, g, c.tipo): 0.0 for g in c.giros}
        for d in asignadas:
            if d.acceso == a and d.carril:
                cod = codigo_flujo(a, d.giro, d.carril)
                factor = par.eq_izquierda_opuesta if cod in permisivos and not equivalentes else 1.0
                cede = sin_semaforo(a) and d.carril != BICI
                demanda[cod] += (flujo_en_el_anillo if cede else flujo_de_demanda)(d, par) * factor
        opciones = {cod: [c for c in carriles if cod in c.flujos] for cod in demanda}
        # Primero los movimientos con menos carriles donde escoger.
        for cod in sorted(demanda, key=lambda m: (len(opciones[m]), m)):
            pasos = PASOS_REPARTO if len(opciones[cod]) > 1 else 1
            for _ in range(pasos):
                mejor = min(opciones[cod], key=lambda c: c.flujo / saturacion(c))
                mejor.flujos[cod] += demanda[cod] / pasos
        for c in carriles:
            c.saturacion = saturacion(c)
        resultado += carriles
    return resultado
