"""Geometría en planta: carriles, cebras, líneas de detención y trayectorias.

Sistema de ejes: x al este, y al norte, origen en el centro de la intersección.
Sobre cada acceso se usan dos coordenadas locales:

    t       distancia al centro, medida hacia afuera a lo largo del acceso
    desvio  distancia al eje, positiva a la derecha de quien entra
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from itertools import product

import numpy as np

from .codificacion import (
    BICI,
    CANAL,
    CICLO,
    DERECHA,
    DIRECTO,
    ENTRADA,
    GIRO_U,
    IZQUIERDA,
    MIXTO,
    SALIDA,
    TIPOS_CARRIL,
    TODOS_LOS_ACCESOS,
    clase_giro,
    codigo_flujo,
    codigo_peatonal,
    destino,
    giros_de,
    opuesto,
)
from .glorieta import ANCHO_SENDA, Anillo, Arco, ensanche
from .modelo import LARGO_TRAMO, ErrorDeDatos, Interseccion, Isla

TRANSICION = 10.0  # m en los que un carril que nace en el acceso toma su ancho
REFUGIO_MINIMO = 1.8  # m, Manual 4.5.3 y 4.6.8.4
SEPARACION_CICLO = 0.3  # m entre la cebra y el cruce de bicicletas
HOLGURA_ISLA = 0.3  # m entre los carriles y la isla que canaliza la derecha
REDONDEO_ISLA = 1.0  # m que se recortan en las puntas de la isla de un canal
NARIZ = 1.0  # m que avanza, redondeada, la plataforma de una cicloruta central
EMPALME_RECTO = 12.0  # m en los que se ajusta el ancho de una calzada que sigue derecho
ESQUINA_CERRADA = 75  # grados: por debajo, la cebra se corre hasta donde empieza el andén


@dataclass
class Parte:
    """Parte de un cruce peatonal o ciclista con código propio. `ini` y `fin` se miden como los tramos."""

    codigo: str
    clase: str  # ENTRADA, SALIDA, CANAL o CICLO
    ini: float
    fin: float


@dataclass
class CanalDerecha:
    """Calzada propia de la derecha canalizada, de la entrada de un acceso a la salida del anterior."""

    acceso: str
    salida: str
    centro: np.ndarray
    radio: float  # del bordillo
    ancho: float
    a0: float  # ángulo, en radianes, donde empieza la curva del bordillo
    giro: float  # lo que gira, con signo
    largo_recto: float  # m de carril recto que se consideran antes y después de la curva
    s_cruce: float = 0.0  # distancias desde donde empieza la curva, por el eje de la calzada
    s_parada: float = 0.0
    con_cruce: bool = True
    ancho_cruce: float = 0.0
    s_ciclo: float | None = None  # cruce de la cicloruta, al lado del peatonal
    ancho_ciclo: float = 0.0
    isla: list = field(default_factory=list)
    espera: float = 0.0  # m de isla donde termina la cebra de la entrada
    despues: bool = False  # el canal empieza después de la cebra, que entonces cruza todos los carriles

    @property
    def medio(self) -> float:
        return self.radio + self.ancho / 2

    def _marco(self, s: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Punto del centro de la curva, dirección de avance y normal hacia la isla, a la distancia `s`."""
        largo = abs(self.giro) * self.medio
        k = min(max(s / largo, 0.0), 1.0)
        x = self.a0 + self.giro * k
        n = np.array([math.cos(x), math.sin(x)])
        avance = np.array([-n[1], n[0]]) * math.copysign(1, self.giro)
        return self.centro + avance * (s - largo * k), avance, n

    def punto(self, s: float, d: float) -> np.ndarray:
        """Punto a la distancia `s` y a `d` metros del bordillo, hacia la isla."""
        base, _, n = self._marco(s)
        return base + n * (self.radio + d)

    def zona(self, s0: float, s1: float, d0: float = 0.0, d1: float | None = None) -> np.ndarray:
        """Superficie entre dos secciones del canal."""
        d1 = self.ancho if d1 is None else d1
        x = np.linspace(s0, s1, 9)
        return np.array([*(self.punto(s, d0) for s in x), *(self.punto(s, d1) for s in x[::-1])])

    def cruce(self, ciclo=False) -> tuple[np.ndarray, np.ndarray]:
        """Extremos del cruce, en la isla y en el andén."""
        s = self.s_ciclo if ciclo else self.s_cruce
        return self.punto(s, self.ancho), self.punto(s, 0.0)


@dataclass
class GeoAcceso:
    nombre: str
    u: np.ndarray  # del centro hacia afuera
    r: np.ndarray  # a la derecha de quien entra
    carriles: list[tuple[float, float]]  # (desvío del eje del carril, ancho)
    salidas: list[tuple[float, float]]
    borde_entrada: float
    borde_salida: float
    esquina: float = 0.0  # t donde terminan los bordillos que se cruzan
    tangente: float = 0.0  # t donde termina la curva de la esquina
    anden: float = 0.0  # t donde empieza el andén entre dos accesos muy juntos
    curvas: tuple = ()  # (t de esquina, longitud tangente, radio) en entrada y salida
    cebra_ini: float | None = None
    cebra_fin: float | None = None
    detencion: float = 0.0
    lado_cebra: tuple[float, float] = (0.0, 0.0)  # desvíos de los dos extremos
    tipos: list[str] = field(default_factory=list)  # de cada carril de entrada
    tipos_salida: list[str] = field(default_factory=list)
    largo: float = LARGO_TRAMO
    huecos: list[tuple[str, int, float, float]] = field(default_factory=list)  # separadores laterales
    partes: list[Parte] = field(default_factory=list)  # cruces con código propio
    ciclo_ini: float | None = None  # franja de la cicloruta junto a la cebra
    ciclo_fin: float | None = None
    canal: int = 0  # cuántos carriles de entrada, los últimos, giran a la derecha por detrás de una isla
    via_canal: CanalDerecha | None = None
    eje: float = 0.0  # desvío del eje entre las dos calzadas
    medio: tuple[float, float] = (0.0, 0.0)  # bordes del separador
    mediana: tuple[float, float] = (0.0, 0.0)  # lo mismo, con la cicloruta que vaya por el centro
    ciclo_central: bool = False  # cicloruta de doble sentido por el separador
    borde_principal: float = 0.0  # borde de la entrada, sin los carriles del canal
    fin_ciclo: float = 0.0  # desvío donde termina la cicloruta que acompaña a la cebra
    minimo: float = 0.0  # distancia al centro hasta donde debe llegar el dibujo

    @property
    def banda_ini(self) -> float | None:
        """Comienzo de la cebra o de la cicloruta que la acompaña, lo que quede más cerca del cruce."""
        return self.cebra_ini if self.ciclo_ini is None else min(self.cebra_ini, self.ciclo_ini)

    @property
    def banda_fin(self) -> float | None:
        return self.cebra_fin if self.ciclo_fin is None else max(self.cebra_fin, self.ciclo_fin)

    def parte(self, codigo: str) -> Parte:
        return next(p for p in self.partes if p.codigo == codigo)

    def calzada(self, carril: int) -> int:
        """Posición de la calzada de un carril de entrada: 0 es la central y las demás, laterales."""
        return sum(s == "in" and i <= carril for s, i, _, _ in self.huecos)

    def punto(self, t: float, desvio: float) -> np.ndarray:
        return self.u * t + self.r * desvio

    @property
    def lejos(self) -> float:
        """Distancia al centro donde termina el dibujo del acceso."""
        return max(self.detencion + self.largo, self.minimo)

    @property
    def longitud_cebra(self) -> float:
        return self.lado_cebra[1] - self.lado_cebra[0]


@dataclass
class Trayectoria:
    """Línea media del recorrido de un carril de entrada a uno de salida."""

    acceso: str
    giro: str
    carril: int
    salida: str
    carril_salida: int
    ancho: float
    puntos: np.ndarray  # empieza en la línea de detención
    radio_interior: float = math.inf
    tipo: str = MIXTO  # tipo del carril de entrada
    tipo_salida: str = MIXTO
    arco: Arco | None = None  # tramo por el anillo, en una glorieta
    senda: bool = False  # bicicleta que rodea la glorieta por fuera, por su propia senda
    controlada: bool = False  # salida de una glorieta que se detiene ante la cebra
    por_canal: bool = False  # derecha canalizada

    def __post_init__(self):
        tramos = np.hypot(*np.diff(self.puntos, axis=0).T)
        self.s = np.concatenate([[0.0], np.cumsum(tramos)])

    @property
    def codigo(self) -> str:
        return f"Salida {self.acceso}" if self.controlada else codigo_flujo(self.acceso, self.giro, self.tipo)

    @property
    def clave(self) -> str:
        """Carril de entrada, por ejemplo N1, o de una salida con semáforo, sN1."""
        return f"{'s' if self.controlada else ''}{self.acceso}{self.carril + 1}"

    @property
    def clase(self) -> str:
        """Izquierda, directo, derecha o giro en U."""
        return clase_giro(self.acceso, self.giro)

    def en(self, s) -> np.ndarray:
        """Punto(s) a la distancia s de la línea de detención."""
        return np.stack(
            [np.interp(s, self.s, self.puntos[:, 0]), np.interp(s, self.s, self.puntos[:, 1])], -1
        )


@dataclass
class Nacimiento:
    """Carril que no llega al inicio del acceso: se separa de otro, y ahí hay una divergencia."""

    acceso: str
    carril: int
    origen: int  # carril del que se separa
    punto: np.ndarray
    linea: np.ndarray  # de la separación a la línea de detención
    sobrante: np.ndarray  # superficie que el carril no ocupa


class Geometria:
    def __init__(self, inter: Interseccion):
        self.inter = inter
        self.accesos = {a: self._acceso(a) for a in TODOS_LOS_ACCESOS if a in inter.accesos}
        self.orden = sorted(self.accesos, key=lambda a: inter.accesos[a].rumbo % 360)
        self._descartar_canales()
        self.anillo = Anillo(self) if inter.glorieta else None
        if self.anillo:
            self.anillo.ajustar()
        else:
            self._esquinas()
        self._canales()
        self._cebras()
        self._cruces_de_canal()
        self.avenida = inter.glorieta.avenida if inter.glorieta else []
        self.islas = [x for i in inter.islas for x in self._isla_atravesada(self._isla(i))]
        self.islas += self._separadores_laterales() + self._islas_de_canal()
        self._partes()
        self.trayectorias = [t for a in self.accesos for t in self._trayectorias(a)]
        self.nacimientos = [n for a in self.accesos for n in self._nacimientos(a)]

    # --- secciones transversales ------------------------------------------------
    def _acceso(self, a: str) -> GeoAcceso:
        acc = self.inter.accesos[a]
        b = math.radians(acc.rumbo)
        u = np.array([math.sin(b), math.cos(b)])
        d = -u
        r = np.array([d[1], -d[0]])
        ancho_ent = sum(c.ancho for c in acc.carriles) + sum(c.separacion for c in acc.carriles[1:])
        lista_salidas = acc.lista_salidas()
        ancho_sal = sum(c.ancho for c in lista_salidas) + sum(c.separacion for c in lista_salidas[1:])
        # Vía de un solo sentido: la calzada se centra en el eje.
        eje = acc.corrimiento
        medio = (eje - acc.separador / 2, eje + acc.separador / 2)
        x = medio[1] if ancho_ent and ancho_sal else eje - ancho_ent / 2
        carriles, huecos = [], []
        for i, c in enumerate(acc.carriles):
            if i and c.separacion:
                huecos.append(("in", i, x, x + c.separacion))
                x += c.separacion
            carriles.append((x + c.ancho / 2, c.ancho))
            x += c.ancho
        borde_ent = x
        x = medio[0] if ancho_ent and ancho_sal else eje + ancho_sal / 2
        salidas = []
        for i, c in enumerate(lista_salidas):
            if i and c.separacion:
                huecos.append(("out", i, x - c.separacion, x))
                x -= c.separacion
            salidas.append((x - c.ancho / 2, c.ancho))
            x -= c.ancho
        borde_sal = x
        if not ancho_ent:
            borde_ent = eje + ancho_sal / 2
        if not ancho_sal:
            borde_sal = eje - ancho_ent / 2
        mediana, central = list(medio), 0
        if ancho_ent and ancho_sal and not acc.separador:
            for k, lista in enumerate((lista_salidas, acc.carriles)):
                if len(lista) > 1 and lista[0].tipo == BICI and lista[1].separacion:
                    d, w = (salidas, carriles)[k][1]
                    mediana[k] = d + (w / 2 if k == 0 else -w / 2)
                    central += 1
        canal = self.inter.carriles_de_canal(a)
        return GeoAcceso(
            a, u, r, carriles, salidas, borde_ent, borde_sal, largo=acc.largo,
            tipos=[c.tipo for c in acc.carriles], tipos_salida=[c.tipo for c in lista_salidas],
            huecos=huecos, canal=canal, eje=eje, medio=medio, mediana=tuple(mediana), ciclo_central=central > 0,
            borde_principal=borde_ent - sum(c.ancho + c.separacion for c in acc.carriles[len(carriles) - canal:]),
        )

    def angulo_a_siguiente(self, a: str) -> float:
        """Ángulo en grados, en sentido horario, hasta el acceso siguiente."""
        i = self.orden.index(a)
        b = self.orden[(i + 1) % len(self.orden)]
        rumbo = self.inter.accesos
        return (rumbo[b].rumbo - rumbo[a].rumbo) % 360 or 360.0

    def siguiente(self, a: str) -> str:
        return self.orden[(self.orden.index(a) + 1) % len(self.orden)]

    def _esquinas(self) -> None:
        """Cruza el bordillo de salida de cada acceso con el de entrada del siguiente."""
        datos = {a: {"entrada": (0.0, 0.0, 0.0), "salida": (0.0, 0.0, 0.0)} for a in self.accesos}
        for a in self.orden:
            b, theta = self.siguiente(a), self.angulo_a_siguiente(a)
            if theta > 165:
                continue  # frente recto (intersección en T)
            ga, gb = self.accesos[a], self.accesos[b]
            ta, tb = _cruce_de_rectas(
                ga.r * ga.borde_salida, ga.u, gb.r * gb.borde_entrada, gb.u
            )
            medio = math.radians(theta) / 2
            radio = self.inter.accesos[b].canal_derecha.radio if gb.canal else self.inter.accesos[b].radio_esquina
            if self.inter.complejo and theta < 90:
                # Una esquina cerrada no se redondea más allá que una recta con el mismo radio. Sin
                # este límite la curva, y con ella la cebra y las convergencias, se alejan del cruce.
                radio *= math.tan(medio)
            tangente = radio / math.tan(medio)
            if self.inter.complejo and theta < ESQUINA_CERRADA:
                nariz = (math.hypot(radio, tangente) - radio) * math.cos(medio)
                ga.anden, gb.anden = max(ga.anden, ta + nariz), max(gb.anden, tb + nariz)
            datos[a]["salida"] = (ta, tangente, radio)
            datos[b]["entrada"] = (tb, tangente, radio)
        for a, g in self.accesos.items():
            g.curvas = (datos[a]["entrada"], datos[a]["salida"])
            g.esquina = max(0.0, *(c[0] for c in g.curvas))
            g.tangente = max(g.esquina, *(c[0] + c[1] for c in g.curvas))

    def _cebras(self) -> None:
        for a, g in self.accesos.items():
            acc = self.inter.accesos[a]
            if not acc.cebra.existe and not (self.inter.complejo and acc.cebra.ciclo):
                g.detencion = g.esquina + acc.distancia_detencion
                continue
            g.cebra_ini = max(g.esquina + acc.cebra.retranqueo, g.anden)
            ciclo = acc.cebra.ciclo
            if ciclo and ciclo.lado == "inner":
                g.ciclo_ini, g.ciclo_fin = g.cebra_ini, g.cebra_ini + ciclo.ancho
                g.cebra_ini = g.ciclo_fin + SEPARACION_CICLO
            g.cebra_fin = g.cebra_ini + acc.cebra.ancho
            if not acc.cebra.existe:  # solo cruza la cicloruta
                ciclo = replace(ciclo, lado="inner")
                g.cebra_ini = g.cebra_fin = g.ciclo_fin = g.cebra_ini - SEPARACION_CICLO if acc.cebra.ciclo.lado == "inner" else (
                    g.cebra_ini + ciclo.ancho)
                g.ciclo_ini = g.ciclo_fin - ciclo.ancho
            if ciclo and ciclo.lado == "outer":
                g.ciclo_ini = g.cebra_fin + SEPARACION_CICLO
                g.ciclo_fin = g.ciclo_ini + ciclo.ancho
            g.detencion = g.banda_fin + acc.distancia_detencion
            t = (g.cebra_ini + g.cebra_fin) / 2
            ent, sal = (ensanche(t, *c) for c in g.curvas)
            # Junto a un canal la cebra termina en la isla: el canal se cruza aparte.
            if self.accesos[self.siguiente(a)].via_canal and not self.anillo:
                sal = 0.0
            borde = g.borde_principal
            if via := g.via_canal:
                via.despues = g.cebra_ini >= float(via.punto(0, 0) @ g.u) - 0.5
                if via.despues:
                    borde, ent = g.borde_entrada, 0.0
                elif not self.anillo:
                    ent = HOLGURA_ISLA
            g.lado_cebra = (g.borde_salida - sal, borde + ent)

    def _partes(self) -> None:
        """Divide cada cebra en los cruces que tienen código y semáforo propios."""
        for a, g in self.accesos.items():
            if g.cebra_ini is None:
                if g.via_canal and g.via_canal.con_cruce:
                    g.partes = [Parte(codigo_peatonal(a, CANAL), CANAL, 0.0, g.via_canal.ancho)]
                continue
            acc, largo = self.inter.accesos[a], g.longitud_cebra
            fin, canal = largo, None
            if g.via_canal and g.via_canal.con_cruce:
                canal = Parte(codigo_peatonal(a, CANAL), CANAL, 0.0, g.via_canal.ancho)
            doble = bool(g.carriles and g.salidas)
            if not acc.cebra.existe:
                g.partes = []
            elif doble and self.por_mitades(a):
                b = opuesto(a)
                # En un paso peatonal a mitad de cuadra, la otra calzada es la entrada del acceso de enfrente.
                paso = set(self.accesos) == {a, b} and self.accesos[b].cebra_ini is None
                g.partes = [Parte(codigo_peatonal(b) if paso else codigo_peatonal(a, SALIDA), SALIDA, 0.0,
                                 g.mediana[0] - g.lado_cebra[0]),
                            Parte(codigo_peatonal(a), ENTRADA, g.mediana[1] - g.lado_cebra[0], fin)]
            else:
                # En una vía que solo sale del cruce la cebra lleva el código de la salida.
                clase = SALIDA if self.inter.complejo and not g.carriles else ENTRADA
                g.partes = [Parte(codigo_peatonal(a, clase), clase, 0.0, fin)]
            g.partes += [canal] if canal else []
            if acc.cebra.ciclo and (acc.cebra.ciclo.propio or not acc.cebra.existe):
                g.partes.append(Parte(codigo_peatonal(a, CICLO), CICLO, 0.0, largo))

    def por_mitades(self, a: str) -> bool:
        """La entrada y la salida se cruzan con semáforos distintos, parando en el separador."""
        g = self.accesos[a]
        return (self.inter.accesos[a].cebra.por_mitades or self.inter.solo_cebras) and g.mediana[1] - g.mediana[0] > 0

    # --- islas ------------------------------------------------------------------
    def _isla(self, isla: Isla) -> Isla:
        """Isla con sus vértices en el plano.

        La de un acceso se ubica en sus ejes locales y se mueve con él: `estacion` es la distancia de
        su centro al borde del cruce y `lateral` su distancia al eje, positiva hacia la entrada.
        """
        if not self.inter.complejo or isla.vertices:
            return isla
        forma = contorno_isla(isla.forma, isla.largo, isla.ancho, isla.radio)
        x = math.radians(isla.rotacion)
        forma = forma @ np.array([[math.cos(x), math.sin(x)], [-math.sin(x), math.cos(x)]])
        if g := self.accesos.get(isla.acceso):
            estacion = self.estacion_usual(isla) if isla.estacion is None else isla.estacion
            centro = g.punto(g.esquina + estacion, g.eje + isla.lateral)
            falta = g.lejos - (g.esquina + estacion + isla.largo / 2)
            if isla.forma == "rectangle" and not isla.rotacion and abs(falta) < 1.5:
                # El separador sigue más allá del dibujo: se corta recto, sin punta.
                forma[forma[:, 0] > isla.largo / 2 - isla.radio - 1e-6, 0] = isla.largo / 2 + falta
            puntos = centro + forma[:, :1] * g.u + forma[:, 1:] * g.r
        else:
            estacion, centro = isla.estacion, np.array([isla.x, isla.y])
            puntos = centro + forma
        return replace(isla, x=float(centro[0]), y=float(centro[1]), estacion=estacion,
                       vertices=puntos.tolist())

    def _separadores_laterales(self) -> list[Isla]:
        """Separadores entre la calzada central y las laterales: llegan hasta la cebra o la cruzan."""
        lista = []
        for a, g in self.accesos.items():
            if g.ciclo_central and not (g.cebra_ini is None and set(self.accesos) == {a, opuesto(a)}):
                lista.append(self._plataforma(a, g))
            for sentido, i, d0, d1 in g.huecos:
                if g.ciclo_central and i == 1 and (d0 if sentido == "in" else d1) in _bordes_bici(g, sentido):
                    lista.append(_dibujada([g.punto(g.detencion, d0), g.punto(g.detencion, d1), g.punto(g.lejos, d1),
                                            g.punto(g.lejos, d0)], f"Separador de la cicloruta {a}", "island",
                                           ["carril", a, sentido, i]))
                    continue
                refugio = d1 - d0 >= REFUGIO_MINIMO - 1e-6
                if g.cebra_ini is None:
                    ini = g.detencion
                else:
                    ini = g.banda_ini - 1.0 if refugio else g.banda_fin
                puntos = [g.punto(ini, d0), g.punto(ini, d1), g.punto(g.lejos, d1), g.punto(g.lejos, d0)]
                lista.append(_dibujada(puntos, f"Separador lateral {a}{i + 1}", "refuge" if refugio else "separator",
                                       ["carril", a, sentido, i]))
        return lista

    def _islas_de_canal(self) -> list[Isla]:
        """Isla entre el canal de la derecha y los demás carriles."""
        return [_dibujada(g.via_canal.isla, f"Isla de la derecha {a}", "island", ["canal", a])
                for a, g in self.accesos.items() if g.via_canal]

    def _plataforma(self, a: str, g: GeoAcceso) -> Isla:
        """Centro de un acceso con cicloruta por el separador: ahí esperan los peatones y pasan las bicicletas."""
        d0, d1 = g.mediana
        if g.cebra_ini is None:
            ini, fin = g.detencion - 1.0, g.detencion
        else:
            ini, fin = g.banda_ini - 0.3, g.detencion
        x = np.linspace(0, math.pi, 13)
        nariz = [g.punto(ini - min(NARIZ, (d1 - d0) / 2) * math.sin(v), (d0 + d1) / 2 - (d1 - d0) / 2 * math.cos(v)) for v in x]
        return _dibujada([*nariz, g.punto(fin, d1), g.punto(fin, d0)], f"Plataforma central {a}",
                         "refuge" if d1 - d0 >= REFUGIO_MINIMO - 1e-6 else "separator", ["acceso", a])

    # --- derecha canalizada -------------------------------------------------------
    def _descartar_canales(self) -> None:
        """Sin una esquina a la derecha o sin salida por ella no hay canal: el carril gira como los demás."""
        for a, g in self.accesos.items():
            b = self.orden[self.orden.index(a) - 1]
            if b == a or self.angulo_a_siguiente(b) > 165 or not self.accesos[b].salidas:
                g.canal, g.borde_principal = 0, g.borde_entrada

    def _canales(self) -> None:
        """Curva del bordillo de cada canal y la isla que lo separa de la calzada."""
        for a, g in self.accesos.items():
            b = self.orden[self.orden.index(a) - 1]  # por donde sale la derecha
            theta, gb = self.angulo_a_siguiente(b), self.accesos[b]
            if not g.canal:
                continue
            canal = self.inter.accesos[a].canal_derecha
            ancho = max(g.borde_entrada - g.borde_principal, sum(w for _, w in gb.salidas[-g.canal:]))
            ta, tb = _cruce_de_rectas(g.r * g.borde_entrada, g.u, gb.r * gb.borde_salida, gb.u)
            medio = math.radians(theta) / 2
            radio = g.curvas[0][2]
            if self.anillo:
                # La curva pasa por fuera del anillo y deja al menos el ancho de un refugio.
                vertice = np.linalg.norm(g.punto(ta, g.borde_entrada))
                falta = self.anillo.exterior + 2 * REFUGIO_MINIMO + ancho - vertice
                radio = max(canal.radio, falta / (1 / math.sin(medio) - 1))
            tangente = radio / math.tan(medio)
            vertice = g.punto(ta, g.borde_entrada)
            bis = g.u + gb.u
            centro = vertice + bis / np.linalg.norm(bis) * math.hypot(radio, tangente)
            p0, p1 = vertice + g.u * tangente, vertice + gb.u * tangente
            a0, a1 = (math.atan2(*(p - centro)[::-1]) for p in (p0, p1))
            dif = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
            via = CanalDerecha(a, b, centro, radio, ancho, a0, dif, 0.0)
            if self.anillo:
                g.minimo, gb.minimo = max(g.minimo, ta + tangente + 8), max(gb.minimo, tb + tangente + 8)
            via.isla = self._isla_del_canal(via)
            if via.isla:
                g.via_canal = via
            elif self.anillo:
                raise ErrorDeDatos(f"El canal de la derecha del acceso {a} no cabe junto al anillo.")
            else:
                g.canal, g.borde_principal = 0, g.borde_entrada

    def _isla_del_canal(self, via: CanalDerecha) -> list:
        """Contorno con las puntas redondeadas, o nada si no cabe entre el canal y la calzada."""
        g, gb = self.accesos[via.acceso], self.accesos[via.salida]
        izquierda, abajo = g.borde_principal + HOLGURA_ISLA, gb.borde_salida - HOLGURA_ISLA
        x = via.a0 + np.linspace(0, via.giro, 121)
        arco = via.centro + (via.radio + via.ancho + HOLGURA_ISLA) * np.stack([np.cos(x), np.sin(x)], -1)
        if self.anillo:
            dentro = np.array(self.anillo.contorno(via.salida, False)[::-1])  # de la entrada a la salida
            d = np.gradient(dentro, axis=0)
            n = np.stack([-d[:, 1], d[:, 0]], -1) / np.maximum(np.hypot(*d.T), 1e-9)[:, None]
            dentro = dentro + n * math.copysign(HOLGURA_ISLA, float(n[len(n) // 2] @ dentro[len(n) // 2]))
            lejos = float(np.abs(arco).sum(axis=1).max())
            borde = np.array([dentro[0] + g.u * lejos, *dentro, dentro[-1] + gb.u * lejos])
            del_arco, del_borde = cortes_de_lineas(arco, borde), cortes_de_lineas(borde, arco)
            if len(del_arco) < 2:
                return []
            (i0, p), (i1, q) = del_arco[0], del_arco[-1]
            (j0, _), (j1, _) = del_borde[0], del_borde[-1]
            return redondear([p, *arco[int(i0) + 1:int(i1) + 1], q, *borde[int(j0) + 1:int(j1) + 1][::-1]], REDONDEO_ISLA)
        ta, _ = _cruce_de_rectas(g.r * izquierda, g.u, gb.r * abajo, gb.u)
        arco = [p for p in arco if p @ g.r > izquierda and p @ gb.r < abajo]
        if len(arco) < 3:
            return []
        return redondear([g.punto(ta, izquierda), *arco], REDONDEO_ISLA)

    def _cruces_de_canal(self) -> None:
        """Cruce peatonal del canal, perpendicular a él, su línea de detención y la espera en la isla."""
        for a, g in self.accesos.items():
            via, acc = g.via_canal, self.inter.accesos[a]
            if not via:
                g.fin_ciclo = g.lado_cebra[1]
                continue
            largo = abs(via.giro) * via.medio
            k = acc.canal_derecha.cruce
            via.con_cruce = acc.canal_derecha.cebra and not via.despues
            if via.despues:
                via.s_parada = float(via.punto(0, 0) @ g.u) - g.detencion
                g.fin_ciclo, via.espera = g.lado_cebra[1], math.inf
                continue
            if self.anillo and g.cebra_ini is not None:  # a la misma distancia del anillo que la cebra
                t = (g.cebra_ini + g.cebra_fin) / 2
                x = np.linspace(-40, largo, 400)
                via.s_cruce = float(x[np.argmin([abs(via.punto(s, via.ancho / 2) @ g.u - t) for s in x])])
            else:
                via.s_cruce = k * largo
            antes = 0.0
            if via.con_cruce:
                via.ancho_cruce = antes = acc.cebra.ancho
                antes /= 2
                if ciclo := acc.cebra.ciclo:
                    via.ancho_ciclo = ciclo.ancho
                    via.s_ciclo = via.s_cruce - antes - SEPARACION_CICLO - ciclo.ancho / 2
                    antes += SEPARACION_CICLO + ciclo.ancho
            via.s_parada = via.s_cruce - antes - acc.distancia_detencion
            g.fin_ciclo = g.lado_cebra[1]
            if g.cebra_ini is not None:
                isla = Isla(vertices=np.array(via.isla).tolist())
                ancho = via.ancho + 60
                cortes = corte_con_cebra(g, isla, ancho)
                via.espera = cortes[-1][1] - cortes[-1][0] if cortes else 0.0

    def ciclorutas(self) -> list[np.ndarray]:
        """Ejes y anchos de las ciclorutas que van junto a los accesos, unidas a los cruces de las esquinas."""
        lineas = []
        for a in self.orden:
            b = self.siguiente(a)
            g, gb = self.accesos[a], self.accesos[b]
            sale = next((c for c in self.inter.accesos[a].ciclorutas if c.lado == "out"), None)
            entra = next((c for c in self.inter.accesos[b].ciclorutas if c.lado == "in"), None)
            recto = self.angulo_a_siguiente(a) > 165
            puntas = []
            for x, c, k, signo in ((g, sale, 1, -1), (gb, entra, 0, 1)):
                if c:
                    d = (x.borde_salida if k else x.borde_entrada) + signo * (c.separacion + c.ancho / 2)
                    t, tangente, _ = x.curvas[k] if not recto else (x.esquina, 0.0, 0.0)
                    if self.anillo:
                        t, tangente = self.anillo.exterior, x.curvas[k][1]
                    puntas.append((x, d, t + tangente, c.ancho, k))
            cruces = []
            if g.ciclo_ini is not None:
                cruces.append((g.punto((g.ciclo_ini + g.ciclo_fin) / 2, g.lado_cebra[0]), -g.r, 1,
                               self.inter.accesos[a].cebra.ciclo.ancho))
            if gb.ciclo_ini is not None:
                via = gb.via_canal
                p, hacia = gb.punto((gb.ciclo_ini + gb.ciclo_fin) / 2, gb.fin_ciclo), gb.r
                if via and via.s_ciclo is not None:
                    isla, p = via.cruce(True)
                    hacia = (p - isla) / np.linalg.norm(p - isla)
                cruces.append((p, hacia, 0, self.inter.accesos[b].cebra.ciclo.ancho))
            unidas = False
            for x, d, t, ancho, k in puntas:
                otros = [c for c in cruces if c[2] != k]  # el cruce del otro acceso de la esquina
                lejos = x.punto(x.lejos, d)
                if otros and not recto:
                    p, hacia, _, _ = otros[0]
                    ini = max(float(p @ x.u) + 3.0, min(t, float(p @ x.u) + 12.0))
                    lineas.append((np.array([lejos, *_bezier(x.punto(ini, d), -x.u, p, hacia)]), ancho))
                elif len(puntas) == 2 and not (cruces and not recto):
                    if not unidas:
                        (x0, d0, t0, w, _), (x1, d1, t1, _, _) = puntas
                        if recto:  # el desfase entre los dos lados se reparte en un tramo largo
                            t0 = t1 = max(t0, t1, min(6 + 3 * np.linalg.norm(x0.punto(0, d0) - x1.punto(0, d1)), 25))
                        lineas.append((np.array([x0.punto(x0.lejos, d0), *_bezier(x0.punto(t0, d0), -x0.u, x1.punto(t1, d1), -x1.u),
                                                 x1.punto(x1.lejos, d1)]), w))
                        unidas = True
                else:
                    lineas.append((np.array([lejos, x.punto(max(x.detencion, t), d)]), ancho))
            if len(puntas) == 1 and len(cruces) == 2 and not recto:  # el otro cruce también llega a la esquina
                p, hacia, k, ancho = next(c for c in cruces if c[2] == puntas[0][4])
                q, otra = next((c[0], c[1]) for c in cruces if c[2] != puntas[0][4])
                lineas.append((np.array(_bezier(p, hacia, q, otra)), ancho))
            if len(puntas) == len(cruces) == 1 and puntas[0][4] == cruces[0][2]:  # dobla hacia el cruce de su acceso
                x, d, t, ancho, _ = puntas[0]
                p, hacia = cruces[0][:2]
                lineas.append((np.array(_bezier(x.punto(max(x.detencion, t), d), -x.u, p, hacia)), ancho))
        for a, g in self.accesos.items():  # en la isla de un canal, de un cruce al otro
            via = g.via_canal
            if via and via.s_ciclo is not None and not self.anillo:
                p, q = via.cruce(True)
                ini = g.punto((g.ciclo_ini + g.ciclo_fin) / 2, g.lado_cebra[1])
                lineas.append((np.array(_bezier(ini, g.r, p, (p - q) / np.linalg.norm(p - q))), via.ancho_ciclo))
        return lineas

    def cruce_central(self) -> list[tuple[np.ndarray, float]]:
        """Paso de las ciclorutas centrales por el cruce: eje y ancho."""
        lista, vistos = [], set()
        for a, g in self.accesos.items():
            b = opuesto(a)
            if not g.ciclo_central or a in vistos or b not in self.accesos or not self.accesos[b].ciclo_central:
                continue
            vistos |= {a, b}
            gb = self.accesos[b]
            eje = [g.punto(g.detencion, _eje_bici(g)), g.punto(0.6 * g.banda_ini if g.cebra_ini is not None else g.esquina, _eje_bici(g)),
                   gb.punto(0.6 * gb.banda_ini if gb.cebra_ini is not None else gb.esquina, _eje_bici(gb)),
                   gb.punto(gb.detencion, _eje_bici(gb))]
            lista.append((np.array(eje), g.carriles[0][1] + g.salidas[0][1]))
        return lista

    def _isla_atravesada(self, isla: Isla) -> list[Isla]:
        """La isla central o, si una avenida la atraviesa, las dos partes que quedan y su separador."""
        if not self.avenida or isla.nombre != "Isla central":
            return [isla]
        a, b = self.avenida
        ga, gb = self.accesos[a], self.accesos[b]
        bajo = min(ga.borde_salida, -gb.borde_entrada) - 0.5
        alto = max(ga.borde_entrada, -gb.borde_salida) + 0.5
        puntos = np.array(contorno_isla("circle", 0, 0, isla.radio))
        puntos = puntos[:, :1] * ga.u + puntos[:, 1:] * ga.r
        lista = []
        for lado, e, limite in (("derecha", ga.r, alto), ("izquierda", -ga.r, -bajo)):
            if limite < isla.radio - 0.5:
                corte = math.sqrt(isla.radio**2 - limite**2)
                arco = [p for p in puntos if p @ e > limite]
                arco.sort(key=lambda p: p @ ga.u)
                lista.append(_dibujada([ga.u * -corte + e * limite, *arco, ga.u * corte + e * limite],
                                       f"Isla central, {lado} de {a}", isla.clase, ["anillo"]))
        medio = min(self.inter.accesos[x].separador for x in self.avenida) / 2
        if medio >= 0.3:
            t = isla.radio - 1
            lista.append(_dibujada([ga.punto(-t, -medio), ga.punto(-t, medio), ga.punto(t, medio), ga.punto(t, -medio)],
                                   "Separador de la avenida", "separator", ["anillo"]))
        return lista

    def estacion_usual(self, isla: Isla) -> float:
        """Un refugio empieza 1 m antes de la cebra; lo demás, donde ella termina."""
        g = self.accesos[isla.acceso]
        if g.cebra_ini is None:
            ini = g.detencion
        else:
            ini = g.banda_ini - 1.0 if isla.clase == "refuge" else g.banda_fin
        return ini - g.esquina + isla.largo / 2

    # --- trayectorias -------------------------------------------------------------
    def _trayectorias(self, a: str) -> list[Trayectoria]:
        carriles = self.inter.accesos[a].carriles
        resultado = []
        for giro, tipo in product(giros_de(a), TIPOS_CARRIL):
            clase = clase_giro(a, giro)
            usados = [i for i, c in enumerate(carriles) if giro in c.giros and c.tipo == tipo]
            b = destino(a, giro)
            if not usados or b not in self.accesos:
                continue
            posibles = self.inter.accesos[b].salidas_para(tipo)
            if not posibles:
                continue
            n = len(posibles)
            por_anillo = self.anillo and not (clase == DIRECTO and a in self.avenida)
            for k, i in enumerate(usados):
                if self.va_por_el_canal(a, i):
                    j = posibles[n - 1 - min(len(usados) - 1 - k, n - 1)]
                    resultado.append(self._por_el_canal(a, giro, i, b, j))
                    continue
                if por_anillo and tipo == BICI and self.anillo.dato.senda_bici:
                    resultado.append(self._por_la_senda(a, giro, i, b, posibles[-1]))
                    continue
                if por_anillo:
                    j = self.anillo.salida_de(self.anillo.carril_de(a, giro, i), posibles)
                    resultado.append(self._por_el_anillo(a, giro, i, b, j))
                    continue
                # La bicicleta sin carril propio de salida sigue junto al andén.
                junto_al_anden = tipo == BICI != self.accesos[b].tipos_salida[posibles[0]]
                if clase == DERECHA or junto_al_anden:  # del andén hacia adentro
                    j = n - 1 - min(len(usados) - 1 - k, n - 1)
                elif clase == DIRECTO:  # se conserva la distancia al andén si caben
                    j = max(0, n - len(usados)) + k if n > len(usados) else min(k, n - 1)
                else:
                    j = min(k, n - 1)
                resultado.append(self._trayectoria(a, giro, i, b, posibles[j]))
        return resultado

    def va_por_el_canal(self, a: str, carril: int) -> bool:
        g = self.accesos[a]
        return g.via_canal is not None and carril >= len(g.carriles) - g.canal

    def _por_el_canal(self, a, giro, i, b, j) -> Trayectoria:
        ga, gb, via = self.accesos[a], self.accesos[b], self.accesos[a].via_canal
        (d, ancho), (fin, _) = ga.carriles[i], gb.salidas[j]
        entra, sale = ga.borde_entrada - d, fin - gb.borde_salida
        largo = abs(via.giro) * via.medio
        curva = [via.punto(s, entra + (sale - entra) * min(max(s / largo, 0), 1))
                 for s in np.linspace(via.s_parada, largo, 41)]
        lejos = max(gb.detencion + 12.0, float(curva[-1] @ gb.u) + 2.0)
        return Trayectoria(a, giro, i, b, j, ancho, np.array([*curva, gb.punto(lejos, fin)]),
                           via.radio + min(entra, sale) - ancho / 2, ga.tipos[i], gb.tipos_salida[j], por_canal=True)

    def salidas_controladas(self) -> list[Trayectoria]:
        """Tramo final de cada salida de una glorieta cuyos semáforos protegen las cebras."""
        if not self.inter.solo_cebras:
            return []
        return [
            Trayectoria(a, DIRECTO, j, a, j, ancho,
                        np.array([g.punto(g.banda_ini - self.inter.accesos[a].distancia_detencion, d),
                                  g.punto(g.detencion + 12.0, d)]),
                        tipo=g.tipos_salida[j], tipo_salida=g.tipos_salida[j], controlada=True)
            for a, g in self.accesos.items() if g.cebra_ini is not None
            for j, (d, ancho) in enumerate(g.salidas)]

    def _por_el_anillo(self, a, giro, i, b, j) -> Trayectoria:
        ga, gb, ancho = self.accesos[a], self.accesos[b], self.accesos[a].carriles[i][1]
        medio, arco, (m, n), radio = self.anillo.recorrido(a, giro, i, b, j)
        inicio = ga.punto(ga.detencion, ga.carriles[i][0])
        # Si la línea de detención queda dentro de la curva de entrada, el recorrido empieza en la curva.
        antes = 0
        while antes < m and medio[antes] @ ga.u > ga.detencion:
            antes += 1
        if antes:
            p, q = medio[antes - 1], medio[antes]
            tp, tq = p @ ga.u, q @ ga.u
            inicio = p + (q - p) * (tp - ga.detencion) / (tp - tq) if tp > tq else p
            medio, m, n = medio[antes:], m - antes, n - antes
        lejos = max(gb.detencion + 12.0, float(medio[-1] @ gb.u) + 2.0)
        puntos = np.array([inicio, *medio, gb.punto(lejos, gb.salidas[j][0])])
        t = Trayectoria(a, giro, i, b, j, ancho, puntos, radio - ancho / 2, ga.tipos[i],
                        gb.tipos_salida[j], arco)
        arco.s_ini, arco.s_fin = float(t.s[m + 1]), float(t.s[n + 1])
        return t

    def _por_la_senda(self, a, giro, i, b, j) -> Trayectoria:
        ga, gb, (d, ancho) = self.accesos[a], self.accesos[b], self.accesos[a].carriles[i]
        fin = gb.salidas[j][0]
        puntos = np.array([ga.punto(ga.detencion, d), *self.anillo.por_la_senda(a, d, b, fin),
                           gb.punto(gb.detencion + 12.0, fin)])
        return Trayectoria(a, giro, i, b, j, ancho, puntos, ANCHO_SENDA, BICI, gb.tipos_salida[j], senda=True)

    def _nacimientos(self, a: str) -> list[Nacimiento]:
        g, acc = self.accesos[a], self.inter.accesos[a]
        largos = [min(c.largo or acc.largo, acc.largo) for c in acc.carriles]
        lista = []
        for i, largo in enumerate(largos):
            mas_largos = [k for k in range(len(largos)) if largos[k] > largo + 1e-6]
            if not mas_largos:
                continue
            j = min(mas_largos, key=lambda k: (abs(k - i), k < i))
            (d, w), t0 = g.carriles[i], g.detencion + largo
            t1 = min(t0 + TRANSICION, g.lejos)
            lado = 1 if j > i else -1  # hacia dónde queda el carril de origen
            cerca, lejos = d + lado * w / 2, d - lado * w / 2
            nace = g.punto(t1, g.carriles[j][0])
            lista.append(Nacimiento(
                a, i, j, nace, np.array([nace, g.punto(t0, d), g.punto(g.detencion, d)]),
                np.array([g.punto(t0, lejos), g.punto(t1, cerca), g.punto(g.lejos, cerca),
                          g.punto(g.lejos, lejos)])))
        return lista

    def _trayectoria(self, a, giro, i, b, j) -> Trayectoria:
        ga, gb, clase = self.accesos[a], self.accesos[b], clase_giro(a, giro)
        desvio_a, ancho = ga.carriles[i]
        desvio_b, _ = gb.salidas[j]
        inicio = ga.punto(ga.detencion, desvio_a)
        fin = gb.punto(gb.detencion + 12.0, desvio_b)
        radio = math.inf
        if clase == GIRO_U:
            radio = abs(desvio_a - desvio_b) / 2
            centro = ga.punto(ga.esquina, (desvio_a + desvio_b) / 2)
            ang = np.linspace(0, math.pi, 25)
            medio = [centro + ga.r * radio * math.cos(x) - ga.u * radio * math.sin(x) for x in ang]
        else:
            deflexion = math.degrees(math.acos(np.clip(np.dot(-ga.u, gb.u), -1, 1)))
            if deflexion < 25:
                medio = [ga.punto(ga.esquina, desvio_a), gb.punto(gb.esquina, desvio_b)]
            else:
                medio, radio = self._curva(ga, desvio_a, gb, desvio_b, clase)
        if self.inter.complejo:  # si la curva empieza antes de la línea de detención, no se devuelve
            while len(medio) > 1 and medio[0] @ ga.u > ga.detencion:
                medio.pop(0)
        def recorrido(medio, radio):
            puntos = np.array([inicio, *medio, fin])
            distintos = np.r_[True, np.hypot(*np.diff(puntos, axis=0).T) > 1e-6]
            radio_int = radio - ancho / 2 if math.isfinite(radio) else math.inf
            return Trayectoria(a, giro, i, b, j, ancho, puntos[distintos], radio_int, ga.tipos[i], gb.tipos_salida[j])

        t = recorrido(medio, radio)
        if self.inter.complejo and clase == IZQUIERDA:
            # No corta por encima de un separador: gira después de pasar su nariz.
            narices = {x: min((float((np.array(k.vertices) @ self.accesos[x].u).min()) for k in self.islas
                               if x in (k.acceso, *(k.seleccion[1:2] if k.seleccion[:1] == ["acceso"] else ()))
                               and pisa(t, k.vertices, ancho)), default=math.inf) for x in (a, b)}
            if min(narices.values()) < math.inf:
                otra, r = self._curva(ga, desvio_a, gb, desvio_b, clase, (narices[a], narices[b]))
                otra = [p for k, p in enumerate(otra) if k or p @ ga.u < ga.detencion]
                if r > 3:
                    t = recorrido(otra, r)
        return t

    def _inicio_giro(self, g: GeoAcceso, clase: str, lado: int) -> float:
        """Distancia al centro donde el vehículo empieza (o termina) de girar.

        La derecha sigue la curva del bordillo. La izquierda se abre desde la mitad de la
        cebra, como en la práctica, para pasar por delante de la izquierda enfrentada. `lado` es 0 si
        el vehículo entra por este acceso y 1 si sale.
        """
        if clase == DERECHA:
            t, tangente, _ = g.curvas[lado]
            if self.inter.complejo and t:  # la curva de su propia esquina, no la mayor del acceso
                return t + tangente
            return g.tangente
        return (g.banda_ini + g.banda_fin) / 2 if g.cebra_ini is not None else g.esquina + 3.0

    def _curva(self, ga, desvio_a, gb, desvio_b, clase, narices=(math.inf, math.inf)):
        """Curva tangente al carril de entrada y al de salida, y su radio mínimo.

        Es un cuarto de elipse (Bézier cúbica), que se vuelve arco de círculo cuando las
        dos tangentes son iguales y los accesos son perpendiculares.
        """
        pa, pb = ga.r * desvio_a, gb.r * desvio_b
        ta, tb = _cruce_de_rectas(pa, ga.u, pb, gb.u)
        la = min(self._inicio_giro(ga, clase, 0), narices[0]) - ta
        lb = min(self._inicio_giro(gb, clase, 1), narices[1]) - tb
        vertice = pa + ga.u * ta
        if min(la, lb) < 0.5:
            return [vertice], 0.0
        if clase == DERECHA:
            la = lb = min(la, lb)
        k = 0.5523
        p0, p3 = vertice + ga.u * la, vertice + gb.u * lb
        p1, p2 = p0 + (vertice - p0) * k, p3 + (vertice - p3) * k
        x = np.linspace(0, 1, 25)[:, None]
        curva = (1 - x) ** 3 * p0 + 3 * (1 - x) ** 2 * x * p1 + 3 * (1 - x) * x**2 * p2 + x**3 * p3
        d1 = 3 * ((1 - x) ** 2 * (p1 - p0) + 2 * (1 - x) * x * (p2 - p1) + x**2 * (p3 - p2))
        d2 = 6 * ((1 - x) * (p2 - 2 * p1 + p0) + x * (p3 - 2 * p2 + p1))
        giro_local = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0])
        radios = np.linalg.norm(d1, axis=1) ** 3 / np.maximum(giro_local, 1e-9)
        return list(curva), float(radios.min())

    # --- contorno para dibujar ------------------------------------------------------
    def contorno(self, nucleo=False) -> np.ndarray:
        """Polígono de la calzada, en sentido horario.

        El núcleo llega en cada acceso hasta la línea de detención, o hasta donde termina la curva de la
        esquina si queda más lejos. Ahí deben quedar las cebras y los puntos de conflicto.
        """
        pts = []
        for a in self.orden:
            g = self.accesos[a]
            lejos = max(g.detencion, g.tangente) if nucleo else g.lejos
            pts += [g.punto(lejos, g.borde_entrada), g.punto(lejos, g.borde_salida)]
            if self.anillo:
                pts += self.anillo.contorno(a)
                continue
            t, tangente, radio = g.curvas[1]
            sig = self.accesos[self.siguiente(a)]
            if self.angulo_a_siguiente(a) > 165:
                pts += self._frente_recto(g, sig)
                continue
            vertice = g.punto(t, g.borde_salida)
            if radio < 0.05:
                pts.append(vertice)
                continue
            p0, p1 = vertice + g.u * tangente, vertice + sig.u * tangente
            bis = g.u + sig.u
            centro = vertice + bis / np.linalg.norm(bis) * math.hypot(radio, tangente)
            a0, a1 = (math.atan2(*(p - centro)[::-1]) for p in (p0, p1))
            dif = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
            for x in np.linspace(0, dif, 13):
                p = centro + radio * np.array([math.cos(a0 + x), math.sin(a0 + x)])
                pts.append(p)
        return np.array(pts)

    def _frente_recto(self, g: GeoAcceso, sig: GeoAcceso) -> list:
        """Bordillo que sigue derecho de un acceso al de enfrente. Si no están en línea, los une poco a poco."""
        lados = []
        for x, d in ((g, g.borde_salida), (sig, sig.borde_entrada)):
            cerca = x.esquina if x.cebra_ini is None else min(x.esquina, x.banda_ini)
            lados.append((x.punto(max(cerca, EMPALME_RECTO / 2), d), -x.u))
        (p, u), (q, v) = lados
        if abs(float((q - p) @ g.r)) < 0.05:
            return [p, q]
        return _bezier(p, u, q, v)

    def en_nucleo(self, p, margen=0.05) -> bool:
        return cerca_de_poligono(p, self.contorno(nucleo=True), margen)

    def en_la_interseccion(self, p) -> bool:
        """Calzada o esquina: el núcleo con sus andenes de esquina, y los accesos hasta donde terminan."""
        p = np.asarray(p, dtype=float)
        for g in self.accesos.values():
            t, d = float(p @ g.u), float(p @ g.r)
            if 0 <= t <= g.lejos and g.borde_salida <= d <= g.borde_entrada:
                return True
        return cerca_de_poligono(p, _envolvente(self.contorno(nucleo=True)))


def pisa(t, vertices, ancho) -> bool:
    """La franja de medio carril a cada lado de la línea media toca el polígono."""
    s = np.arange(0, t.s[-1], 0.25)
    p, v = t.en(s), np.array(vertices, dtype=float)
    q, w = v, np.roll(v, -1, axis=0) - v
    d = p[:, None] - q[None]
    largo = np.maximum((w**2).sum(1), 1e-12)
    k = np.clip((d * w).sum(-1) / largo, 0, 1)
    if np.linalg.norm(d - k[..., None] * w, axis=-1).min() < ancho / 2 - 0.05:
        return True
    # Punto dentro del polígono, por conteo de cortes con una horizontal.
    y0, y1 = q[:, 1], q[:, 1] + w[:, 1]
    cruza = (y0 > p[:, 1:]) != (y1 > p[:, 1:])
    with np.errstate(divide="ignore", invalid="ignore"):
        x = q[:, 0] + (p[:, 1:] - y0) * w[:, 0] / w[:, 1]
    return bool(((cruza & (p[:, :1] < x)).sum(1) % 2).any())


def _dibujada(puntos, nombre: str, clase: str, seleccion: list) -> Isla:
    """Isla que no está en el archivo: sale de las medidas de un carril, de un canal o del anillo."""
    v = np.array(puntos, dtype=float)
    centro = (v.min(axis=0) + v.max(axis=0)) / 2
    return Isla(float(centro[0]), float(centro[1]), forma="polygon", vertices=v.tolist(), clase=clase,
                nombre=nombre, seleccion=seleccion)


def corte_con_cebra(g: GeoAcceso, isla: Isla, holgura: float = 0.0) -> list[tuple[float, float]]:
    """Partes del eje de la cebra que ocupa una isla, medidas desde el extremo de la salida."""
    if g.cebra_ini is None:
        return []
    pts = np.array(isla.vertices)
    t, o = pts @ g.u - (g.cebra_ini + g.cebra_fin) / 2, pts @ g.r - g.lado_cebra[0]
    cortes = []
    for k in range(len(pts)):
        j = (k + 1) % len(pts)
        if (t[k] > 0) != (t[j] > 0):
            cortes.append(o[k] + (o[j] - o[k]) * t[k] / (t[k] - t[j]))
    cortes = np.clip(sorted(cortes), 0, g.longitud_cebra + holgura)
    return [(float(i), float(f)) for i, f in zip(cortes[::2], cortes[1::2]) if f - i > 0.01]


def _bordes_bici(g: GeoAcceso, sentido: str) -> tuple:
    """Borde exterior del carril bici central de un sentido, si lo hay."""
    lista, tipos, signo = (g.carriles, g.tipos, 1) if sentido == "in" else (g.salidas, g.tipos_salida, -1)
    return (lista[0][0] + signo * lista[0][1] / 2,) if tipos[0] == BICI else ()


def _eje_bici(g: GeoAcceso) -> float:
    """Línea entre los dos sentidos de la cicloruta central."""
    return g.carriles[0][0] - g.carriles[0][1] / 2


def _bezier(p, sale, q, llega, n=17) -> list[np.ndarray]:
    """Curva de `p`, en la dirección `sale`, hasta `q`, a donde llega en contra de la dirección `llega`."""
    k = np.linalg.norm(np.asarray(q) - p) * 0.42
    x = np.linspace(0, 1, n)[:, None]
    return list((1 - x) ** 3 * p + 3 * (1 - x) ** 2 * x * (p + sale * k) + 3 * (1 - x) * x**2 * (q + llega * k) + x**3 * q)


def redondear(puntos, recorte: float) -> list[np.ndarray]:
    """Polígono con sus puntas de menos de 150 grados cambiadas por curvas."""
    pts = [np.asarray(p, dtype=float) for p in puntos]
    pts = [p for k, p in enumerate(pts) if np.linalg.norm(p - pts[k - 1]) > 1e-6]
    fuera, n = [], len(pts)
    largo = np.cumsum([0.0] + [float(np.linalg.norm(pts[(k + 1) % n] - pts[k])) for k in range(n)])
    total = largo[-1]
    cerrado = np.array([*pts, pts[0]])

    def en(s):
        s %= total
        return np.array([np.interp(s, largo, cerrado[:, 0]), np.interp(s, largo, cerrado[:, 1])])

    esquinas = []
    for k in range(n):
        v, w = pts[k] - pts[k - 1], pts[(k + 1) % n] - pts[k]
        if math.degrees(math.acos(np.clip(v @ w / np.linalg.norm(v) / np.linalg.norm(w), -1, 1))) > 30:
            esquinas.append(largo[k])
    for k in range(n):
        s = largo[k]
        cerca = [e for e in esquinas if min((s - e) % total, (e - s) % total) < recorte]
        if s in esquinas:
            p, q = en(s - recorte), en(s + recorte)
            x = np.linspace(0, 1, 7)[:, None]
            fuera += list((1 - x) ** 2 * p + 2 * (1 - x) * x * pts[k] + x**2 * q)
        elif not cerca:
            fuera.append(pts[k])
    return fuera


def cortes_de_lineas(a, b) -> list[tuple[float, np.ndarray]]:
    """Puntos donde la línea `a` corta a `b`, con su posición (vértice y fracción) sobre `a`."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    salida = []
    for i in range(len(a) - 1):
        r = a[i + 1] - a[i]
        for j in range(len(b) - 1):
            s, d = b[j + 1] - b[j], b[j] - a[i]
            den = r[0] * s[1] - r[1] * s[0]
            if abs(den) < 1e-12:
                continue
            t, u = (d[0] * s[1] - d[1] * s[0]) / den, (d[0] * r[1] - d[1] * r[0]) / den
            if 0 <= t < 1 and 0 <= u < 1:
                salida.append((i + t, a[i] + r * t))
    return salida


def contorno_isla(forma: str, largo: float, ancho: float, radio: float = 0.0) -> np.ndarray:
    """Contorno centrado en el origen, con el largo sobre x. La punta de la ojiva mira hacia +x."""
    a, b = largo / 2, ancho / 2
    if forma == "circle":
        x = np.linspace(0, 2 * math.pi, 32, endpoint=False)
        return radio * np.stack([np.cos(x), np.sin(x)], -1)
    if forma == "triangle":
        return np.array([[-a, -b], [a, 0], [-a, b]])
    if forma == "ogive":  # dos arcos que se unen en la punta
        punta = min(largo, 1.5 * ancho)
        x = np.linspace(0, 1, 9)
        lado = np.stack([a - punta + punta * x, b * (1 - x**2)], -1)
        base = [] if punta == largo else [[-a, b], [-a, -b]]
        return np.array([*base, *(lado * [1, -1]), *lado[-2::-1]])
    r = min(radio, a, b)
    if r < 0.01:
        return np.array([[-a, -b], [a, -b], [a, b], [-a, b]])
    puntos = []
    for cx, cy, ini in ((a - r, -b + r, -90), (a - r, b - r, 0), (-a + r, b - r, 90),
                        (-a + r, -b + r, 180)):
        for x in np.radians(np.linspace(ini, ini + 90, 6)):
            puntos.append([cx + r * math.cos(x), cy + r * math.sin(x)])
    return np.array(puntos)


def recortar(poligono: np.ndarray, x0: float, x1: float, y0: float, y1: float) -> np.ndarray:
    """Parte de un polígono dentro de un rectángulo (Sutherland-Hodgman)."""
    pts = [np.asarray(p, dtype=float) for p in poligono]
    for eje, limite, signo in ((0, x0, 1), (0, x1, -1), (1, y0, 1), (1, y1, -1)):
        salida = []
        for p, q in zip(pts, pts[1:] + pts[:1]):
            dp, dq = signo * (p[eje] - limite), signo * (q[eje] - limite)
            if dp >= 0:
                salida.append(p)
            if (dp > 0 > dq) or (dp < 0 < dq):
                salida.append(p + (q - p) * dp / (dp - dq))
        pts = salida
    return np.array(pts).reshape(-1, 2)


def _cruce_de_rectas(p, u, q, v) -> tuple[float, float]:
    """Parámetros (t, s) donde p + t·u = q + s·v."""
    m = np.array([[u[0], -v[0]], [u[1], -v[1]]])
    if abs(np.linalg.det(m)) < 1e-9:
        return 0.0, 0.0
    t, s = np.linalg.solve(m, q - p)
    return float(t), float(s)


def cerca_de_poligono(p, vertices, margen=0.0) -> bool:
    """El punto está dentro del polígono o a no más de `margen` de su borde."""
    q = np.asarray(vertices, dtype=float)
    w = np.roll(q, -1, axis=0) - q
    d = np.asarray(p, dtype=float) - q
    k = np.clip((d * w).sum(1) / np.maximum((w**2).sum(1), 1e-12), 0, 1)
    if np.linalg.norm(d - k[:, None] * w, axis=1).min() <= margen:
        return True
    cruza = (d[:, 1] < 0) != (d[:, 1] < w[:, 1])
    with np.errstate(divide="ignore", invalid="ignore"):
        return bool((cruza & (d[:, 0] < d[:, 1] * w[:, 0] / w[:, 1])).sum() % 2)


def _envolvente(puntos) -> list:
    """Envolvente convexa, en sentido antihorario (Andrew)."""
    pts = sorted(map(tuple, np.asarray(puntos).tolist()))

    def mitad(lista):
        cadena = []
        for p in lista:
            while len(cadena) > 1 and (
                (cadena[-1][0] - cadena[-2][0]) * (p[1] - cadena[-2][1])
                <= (cadena[-1][1] - cadena[-2][1]) * (p[0] - cadena[-2][0])
            ):
                cadena.pop()
            cadena.append(p)
        return cadena[:-1]

    return mitad(pts) + mitad(pts[::-1])
