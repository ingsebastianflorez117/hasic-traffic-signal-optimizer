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
from .modelo import LARGO_TRAMO, Interseccion, Isla

TRANSICION = 10.0  # m en los que un carril que nace en el acceso toma su ancho
REFUGIO_MINIMO = 1.8  # m, Manual 4.5.3 y 4.6.8.4
SEPARACION_CICLO = 0.3  # m entre la cebra y el cruce de bicicletas
HOLGURA_ISLA = 0.3  # m entre los carriles y la isla que canaliza la derecha
ESQUINA_CERRADA = 75  # grados: por debajo, la cebra se corre hasta donde empieza el andén


@dataclass
class Parte:
    """Parte de un cruce peatonal o ciclista con código propio. `ini` y `fin` se miden como los tramos."""

    codigo: str
    clase: str  # ENTRADA, SALIDA, CANAL o CICLO
    ini: float
    fin: float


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
    canal: bool = False  # el último carril de entrada gira a la derecha por detrás de una isla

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
        return self.detencion + self.largo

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
        self.anillo = Anillo(self) if inter.glorieta else None
        if self.anillo:
            self.anillo.ajustar()
        else:
            self._esquinas()
        self._cebras()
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
        x = acc.separador / 2 if ancho_ent and ancho_sal else -ancho_ent / 2
        carriles, huecos = [], []
        for i, c in enumerate(acc.carriles):
            if i and c.separacion:
                huecos.append(("in", i, x, x + c.separacion))
                x += c.separacion
            carriles.append((x + c.ancho / 2, c.ancho))
            x += c.ancho
        borde_ent = x
        x = -acc.separador / 2 if ancho_ent and ancho_sal else ancho_sal / 2
        salidas = []
        for i, c in enumerate(lista_salidas):
            if i and c.separacion:
                huecos.append(("out", i, x - c.separacion, x))
                x -= c.separacion
            salidas.append((x - c.ancho / 2, c.ancho))
            x -= c.ancho
        borde_sal = x
        if not ancho_ent:
            borde_ent = ancho_sal / 2
        if not ancho_sal:
            borde_sal = -ancho_ent / 2
        return GeoAcceso(
            a, u, r, carriles, salidas, borde_ent, borde_sal, largo=acc.largo,
            tipos=[c.tipo for c in acc.carriles], tipos_salida=[c.tipo for c in lista_salidas],
            huecos=huecos, canal=self.inter.canaliza(a),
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
            if not acc.cebra.existe:
                g.detencion = g.esquina + acc.distancia_detencion
                continue
            g.cebra_ini = max(g.esquina + acc.cebra.retranqueo, g.anden)
            ciclo = acc.cebra.ciclo
            if ciclo and ciclo.lado == "inner":
                g.ciclo_ini, g.ciclo_fin = g.cebra_ini, g.cebra_ini + ciclo.ancho
                g.cebra_ini = g.ciclo_fin + SEPARACION_CICLO
            g.cebra_fin = g.cebra_ini + acc.cebra.ancho
            if ciclo and ciclo.lado == "outer":
                g.ciclo_ini = g.cebra_fin + SEPARACION_CICLO
                g.ciclo_fin = g.ciclo_ini + ciclo.ancho
            g.detencion = g.banda_fin + acc.distancia_detencion
            t = (g.cebra_ini + g.cebra_fin) / 2
            ent, sal = (ensanche(t, *c) for c in g.curvas)
            if not self.anillo and self.accesos[self.siguiente(a)].canal:
                sal = 0.0  # termina en la isla: el canal solo se cruza en el acceso del que sale
            g.lado_cebra = (g.borde_salida - sal, g.borde_entrada + ent)

    def _partes(self) -> None:
        """Divide cada cebra en los cruces que tienen código y semáforo propios."""
        for a, g in self.accesos.items():
            if g.cebra_ini is None:
                continue
            acc, largo = self.inter.accesos[a], g.longitud_cebra
            fin, canal = largo, None
            if g.canal:
                d, ancho = g.carriles[-1]
                ini = fin = d - ancho / 2 - g.lado_cebra[0]
                for isla in self.islas:
                    if isla.seleccion == ["canal", a]:
                        cortes = corte_con_cebra(g, isla)
                        ini = cortes[-1][1] if cortes else ini
                canal = Parte(codigo_peatonal(a, CANAL), CANAL, ini, largo)
            doble = bool(g.carriles and g.salidas)
            if doble and self.por_mitades(a):
                medio = acc.separador / 2
                b = opuesto(a)
                # En un paso peatonal a mitad de cuadra, la otra calzada es la entrada del acceso de enfrente.
                paso = set(self.accesos) == {a, b} and self.accesos[b].cebra_ini is None
                g.partes = [Parte(codigo_peatonal(b) if paso else codigo_peatonal(a, SALIDA), SALIDA, 0.0, -medio - g.lado_cebra[0]),
                            Parte(codigo_peatonal(a), ENTRADA, medio - g.lado_cebra[0], fin)]
            else:
                # En una vía que solo sale del cruce la cebra lleva el código de la salida.
                clase = SALIDA if self.inter.complejo and not g.carriles else ENTRADA
                g.partes = [Parte(codigo_peatonal(a, clase), clase, 0.0, fin)]
            g.partes += [canal] if canal else []
            if acc.cebra.ciclo and acc.cebra.ciclo.propio:
                g.partes.append(Parte(codigo_peatonal(a, CICLO), CICLO, 0.0, largo))

    def por_mitades(self, a: str) -> bool:
        """La entrada y la salida se cruzan con semáforos distintos, parando en el separador."""
        acc = self.inter.accesos[a]
        return (acc.cebra.por_mitades or self.inter.solo_cebras) and acc.separador > 0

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
            centro = g.punto(g.esquina + estacion, isla.lateral)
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
            for sentido, i, d0, d1 in g.huecos:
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
        """Isla triangular entre el canal de la derecha y los demás carriles."""
        lista = []
        for a, g in self.accesos.items():
            if not g.canal:
                continue
            b = self.orden[self.orden.index(a) - 1]  # por donde sale la derecha
            gb = self.accesos[b]
            t, tangente, radio = g.curvas[0]
            if self.angulo_a_siguiente(b) > 165 or not radio:
                continue
            d, ancho = g.carriles[-1]
            ancho = max(ancho, gb.salidas[-1][1])
            izquierda, abajo = d - g.carriles[-1][1] / 2 + HOLGURA_ISLA, gb.borde_salida - HOLGURA_ISLA
            ta, _ = _cruce_de_rectas(g.r * izquierda, g.u, gb.r * abajo, gb.u)
            vertice = g.punto(t, g.borde_entrada)
            bis = g.u + gb.u
            centro = vertice + bis / np.linalg.norm(bis) * math.hypot(radio, tangente)
            p0, p1 = vertice + g.u * tangente, vertice + gb.u * tangente
            a0, a1 = (math.atan2(*(p - centro)[::-1]) for p in (p0, p1))
            dif = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
            x = a0 + np.linspace(0, dif, 61)
            arco = centro + (radio + ancho + HOLGURA_ISLA) * np.stack([np.cos(x), np.sin(x)], -1)
            arco = [p for p in arco if p @ g.r > izquierda and p @ gb.r < abajo]
            if len(arco) >= 3:
                lista.append(_dibujada([g.punto(ta, izquierda), *arco], f"Isla de la derecha {a}", "island",
                                       ["canal", a]))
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
                antes = medio.pop(0)
                if ga.canal and i == len(ga.carriles) - 1 and medio[0] @ ga.u <= ga.detencion:
                    # La línea de detención del canal queda dentro de la curva.
                    tp, tq = antes @ ga.u, medio[0] @ ga.u
                    inicio = antes + (medio[0] - antes) * (tp - ga.detencion) / (tp - tq)
        puntos = np.array([inicio, *medio, fin])
        distintos = np.r_[True, np.hypot(*np.diff(puntos, axis=0).T) > 1e-6]
        radio_int = radio - ancho / 2 if math.isfinite(radio) else math.inf
        return Trayectoria(
            a, giro, i, b, j, ancho, puntos[distintos], radio_int, ga.tipos[i], gb.tipos_salida[j]
        )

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

    def _curva(self, ga, desvio_a, gb, desvio_b, clase):
        """Curva tangente al carril de entrada y al de salida, y su radio mínimo.

        Es un cuarto de elipse (Bézier cúbica), que se vuelve arco de círculo cuando las
        dos tangentes son iguales y los accesos son perpendiculares.
        """
        pa, pb = ga.r * desvio_a, gb.r * desvio_b
        ta, tb = _cruce_de_rectas(pa, ga.u, pb, gb.u)
        la, lb = self._inicio_giro(ga, clase, 0) - ta, self._inicio_giro(gb, clase, 1) - tb
        vertice = pa + ga.u * ta
        if min(la, lb) < 0.5:
            return [vertice], 0.0
        if clase == DERECHA:
            la = lb = min(la, lb)
        k = 0.5523
        if clase == DERECHA and ga.canal:  # un arco de círculo, para que siga el borde de su isla
            x = math.acos(np.clip(-ga.u @ gb.u, -1, 1))
            k = 4 / 3 * math.tan(x / 4) / math.tan(x / 2)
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
                pts += [g.punto(0, g.borde_salida), sig.punto(0, sig.borde_entrada)]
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


def _dibujada(puntos, nombre: str, clase: str, seleccion: list) -> Isla:
    """Isla que no está en el archivo: sale de las medidas de un carril, de un canal o del anillo."""
    v = np.array(puntos, dtype=float)
    centro = (v.min(axis=0) + v.max(axis=0)) / 2
    return Isla(float(centro[0]), float(centro[1]), forma="polygon", vertices=v.tolist(), clase=clase,
                nombre=nombre, seleccion=seleccion)


def corte_con_cebra(g: GeoAcceso, isla: Isla) -> list[tuple[float, float]]:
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
    cortes = np.clip(sorted(cortes), 0, g.longitud_cebra)
    return [(float(i), float(f)) for i, f in zip(cortes[::2], cortes[1::2]) if f - i > 0.01]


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
