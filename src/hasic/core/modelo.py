"""Modelo de datos de una intersección y su lectura y escritura en JSON.

Todas las longitudes van en metros, las velocidades en km/h, los tiempos en
segundos y los volúmenes en vehículos (o peatones) por hora.
"""

from __future__ import annotations

import json
import typing
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from pathlib import Path

from .codificacion import (
    ACCESOS,
    BICI,
    BRT,
    CANAL,
    DERECHA,
    GIROS,
    MIXTO,
    NOMBRE_GIRO,
    RUMBO_ESTANDAR,
    TODOS_LOS_ACCESOS,
    clase_giro,
    codigo_flujo,
    codigo_peatonal,
    destino,
    giros_de,
)

VERSION_FORMATO = 2
PARAMETROS_RETIRADOS = ("v_entrada_peaton",)  # existían en la versión 1
LARGO_TRAMO = 45.0  # largo dibujado de cada acceso, desde la línea de detención
# Datos que solo usa el editor geométrico. No se escriben en los archivos del modo sencillo, para
# que las versiones anteriores los sigan abriendo.
SOLO_COMPLEJO = {
    "interseccion": ("complejo", "glorieta"),
    "acceso": ("salidas", "volumenes_brt", "volumenes_bici", "largo", "separador_dibujado",
               "avance_semaforo", "laterales_semaforo", "radio_entrada", "radio_salida",
               "izquierda", "canal_derecha", "corrimiento", "ciclorutas"),
    "carril": ("tipo", "largo", "separacion"),
    "cebra": ("por_mitades", "ciclo"),
    "isla": ("vertices", "clase", "nombre", "acceso", "estacion", "lateral", "radio", "seleccion"),
    "parametros": ("longitud_brt", "eq_brt", "saturacion_bici", "v_entrada_bicicleta",
                   "giro_con_bicicletas"),
}
# Datos agregados en la 0.11.0. Se escriben solo si se usan, por la misma razón.
SI_SE_USA = {
    "accesos": ("estacionamiento", "maniobras", "buses_paradero", "tipo_llegada", "cola_inicial",
                "saturacion_aguas_arriba"),
    "parametros": ("metodo_capacidad",),
}
TIPOS_VEHICULO = ("livianos", "buses", "camiones", "motos", "bicicletas")


class ErrorDeDatos(ValueError):
    """La definición de la intersección no permite hacer el cálculo."""


@dataclass
class Volumen:
    """Volumen horario de un movimiento por tipo de vehículo y su factor de hora pico."""

    livianos: float = 0
    buses: float = 0
    camiones: float = 0
    motos: float = 0
    bicicletas: float = 0
    fhp: float = 1.0

    @property
    def total(self) -> float:
        return sum(getattr(self, t) for t in TIPOS_VEHICULO)


@dataclass
class Carril:
    """Carril de entrada. Se listan desde el separador hacia el andén."""

    ancho: float = 3.5
    giros: list[str] = field(default_factory=lambda: ["directo"])
    tipo: str = MIXTO
    largo: float | None = None  # m desde la línea de detención; None: todo el acceso
    separacion: float = 0.0  # m de separador entre el carril anterior y este: aquí empieza una calzada lateral


@dataclass
class Glorieta:
    """Anillo alrededor de una isla central, con semáforos en las entradas o sin ellos."""

    radio_isla: float = 15.0
    carriles: list[Carril] = field(default_factory=lambda: [Carril(4.0, []), Carril(4.0, [])])
    # "per_access": una señal por acceso; "per_lane": una por carril; "partial": solo los accesos de
    # `semaforizados`, y los demás ceden el paso al anillo; "yield": ninguno tiene semáforo;
    # "crosswalk": los semáforos solo protegen las cebras, en la entrada y en la salida, y el anillo cede.
    modo: str = "per_access"
    semaforizados: list[str] = field(default_factory=list)
    clase: str = "conventional"  # o "mini", que admite radios menores que los del INVIAS
    bicicletas: str = "mixed"  # por el anillo, con el tráfico; "segregated": por una senda exterior
    capacidad: str = "hcm2010"  # entradas que ceden: "hcm2010" (el del NCHRP 672) o "hcm6"
    avenida: list[str] = field(default_factory=list)  # dos accesos opuestos cuyo directo atraviesa la isla

    @property
    def senda_bici(self) -> bool:
        return self.bicicletas == "segregated"


@dataclass
class Ciclo:
    """Cicloruta de doble sentido que cruza el acceso junto a la cebra."""

    ancho: float = 2.4
    lado: str = "inner"  # del lado del cruce; "outer": del lado de la línea de detención
    propio: bool = False  # semáforo propio; si no, las bicicletas pasan con los peatones


@dataclass
class Canal:
    """Derecha canalizada: los últimos carriles, si solo giran a la derecha, pasan por detrás de una isla."""

    radio: float = 15.0  # del bordillo
    cede: bool = False  # sin semáforo: cede el paso al peatón y a la vía a la que entra
    cruce: float = 0.5  # dónde se cruza a pie, como fracción de la curva
    cebra: bool = True


@dataclass
class Cicloruta:
    """Cicloruta de doble sentido junto a un acceso, por fuera del bordillo. Solo se dibuja."""

    lado: str = "in"  # del lado de la entrada; "out": del lado de la salida
    ancho: float = 2.4
    separacion: float = 1.5  # del bordillo


@dataclass
class Cebra:
    existe: bool = True
    ancho: float = 4.0
    longitud: float | None = None  # None: se mide sobre el dibujo
    retranqueo: float = 2.0  # del borde de la intersección al inicio de la cebra
    volumen: float = 0  # peatones/h, ambos sentidos
    refugio: bool = False  # el separador sirve de refugio peatonal
    caras_peatonales: int = 2
    por_mitades: bool = False  # la entrada y la salida se cruzan con semáforos distintos
    ciclo: Ciclo | None = None


@dataclass
class Acceso:
    rumbo: float = 0.0  # grados desde el norte, en sentido horario
    carriles: list[Carril] = field(default_factory=list)
    carriles_salida: int = 1
    ancho_carril_salida: float = 3.5
    separador: float = 0.0
    radio_esquina: float = 6.0  # esquina a la derecha de quien entra por este acceso
    velocidad: float = 50.0
    pendiente: float = 0.0  # %, positiva si el vehículo sube al llegar
    volumenes: dict[str, Volumen] = field(default_factory=dict)
    cebra: Cebra = field(default_factory=Cebra)
    distancia_detencion: float = 1.2  # de la línea de detención a la cebra
    ancho_linea_detencion: float = 0.5
    caras_semaforo: int = 2
    distancia_sp23: float | None = 80.0  # None: no hay señal SP-23
    salidas: list[Carril] = field(default_factory=list)  # si está vacía: carriles_salida iguales
    volumenes_brt: dict[str, Volumen] = field(default_factory=dict)
    volumenes_bici: dict[str, Volumen] = field(default_factory=dict)
    largo: float = LARGO_TRAMO
    separador_dibujado: bool = False  # el separador se dibuja aparte, como isla
    avance_semaforo: float = 0.0  # m de la línea de detención a los semáforos, hacia el cruce
    # Distancia de cada cabeza al eje del acceso; None o lista corta: la ubicación usual
    laterales_semaforo: list[float | None] = field(default_factory=list)
    # Solo en una glorieta: bordillos de la entrada y la salida. None: el radio de esquina
    radio_entrada: float | None = None
    radio_salida: float | None = None
    izquierda: str = ""  # "permissive" o "protected"; vacío: la del parámetro izquierda_permisiva
    canal_derecha: Canal | None = None
    corrimiento: float = 0.0  # m del eje del acceso respecto al centro del cruce, positivos hacia la entrada
    ciclorutas: list[Cicloruta] = field(default_factory=list)
    # Estos dos solo cambian la capacidad con el método "ajustada"
    estacionamiento: bool = False  # se estaciona junto al último carril, a menos de 76 m de la línea
    maniobras: float = 0.0  # de estacionamiento por hora
    buses_paradero: float = 0.0  # buses por hora que paran junto al último carril, a menos de 76 m
    # Demora con semáforos vecinos y colas previas (ingenieria.py)
    tipo_llegada: int = 3  # de 1, en rojo, a 6, progresión excepcional; 3: al azar
    cola_inicial: float = 0.0  # ADE por carril al empezar el periodo
    saturacion_aguas_arriba: float = 0.0  # Xu de la intersección anterior; 0: aislada

    def giros_habilitados(self, tipo: str | None = None) -> set[str]:
        return {g for c in self.carriles if tipo in (None, c.tipo) for g in c.giros}

    def lista_salidas(self) -> list[Carril]:
        return self.salidas or [
            Carril(self.ancho_carril_salida, []) for _ in range(self.carriles_salida)
        ]

    def salidas_para(self, tipo: str) -> list[int]:
        """Carriles de salida que usa una corriente: los de su tipo o, si no hay, los mixtos."""
        tipos = [c.tipo for c in self.lista_salidas()]
        return [i for i, t in enumerate(tipos) if t == (tipo if tipo in tipos else MIXTO)]

    def volumenes_de(self, tipo: str) -> dict[str, Volumen]:
        return {MIXTO: self.volumenes, BRT: self.volumenes_brt, BICI: self.volumenes_bici}[tipo]


@dataclass
class Isla:
    """Isla o separador adicional. No altera las trayectorias.

    En el editor geométrico divide el cruce peatonal que la atraviesa y el diagnóstico revisa que
    ningún vehículo la pise. Geometria calcula ahí sus vértices, salvo los de forma libre.
    """

    x: float = 0.0
    y: float = 0.0
    largo: float = 4.0
    ancho: float = 2.0
    rotacion: float = 0.0
    forma: str = "rectangular"  # o "triangular"; en el editor, las de esquema.FORMAS_ISLA
    vertices: list[list[float]] = field(default_factory=list)
    clase: str = "island"  # "island", "separator" o "refuge"
    nombre: str = ""
    acceso: str = ""  # si está vacío, la posición es (x, y)
    estacion: float | None = None  # m del centro al borde del cruce; None: la usual
    lateral: float = 0.0  # m al eje del acceso, positivo hacia la entrada
    radio: float = 0.0  # del círculo o de las esquinas
    seleccion: list = field(default_factory=list)  # si la dibuja Geometria: el elemento del que sale


@dataclass
class Parametros:
    """Supuestos de cálculo. El origen de cada valor está en docs/documentacion_tecnica.md."""

    # Equivalencias en automóviles directos (Webster, en Valencia 2000, tabla A.2)
    eq_livianos: float = 1.0
    eq_buses: float = 2.25
    eq_camiones: float = 2.5
    eq_motos: float = 0.33
    eq_bicicletas: float = 0.2
    eq_izquierda_opuesta: float = 1.75
    # Flujo de saturación por carril (Cañas y Carmona 1993, en Valencia 2000)
    saturacion_base: float = 1650.0
    # "webster": radios de giro y pendiente; "ajustada": ancho de carril, peatones, flujo opuesto,
    # estacionamiento y paraderos, de Ingeniería de Tránsito (ingenieria.py)
    metodo_capacidad: str = "webster"
    factor_sitio: float = 1.0
    # Entretiempos, Manual 2024 (4.4.4) y RILSA 2.5
    longitud_vehiculo: float = 6.0
    sobrepaso_directo: float = 3.0
    sobrepaso_giro: float = 2.0
    sobrepaso_bicicleta: float = 1.0
    sobrepaso_peaton: float = 1.0
    v_despeje_directo: float = 10.0  # m/s
    v_despeje_giro: float = 7.0
    v_despeje_giro_cerrado: float = 7.0  # radio interior < 10 m; el Manual fija 5 m/s
    v_despeje_bicicleta: float = 4.0
    v_entrada_vehiculo: float = 25.2  # km/h (7 m/s)
    v_peaton: float = 1.2  # m/s
    despeje_bicicletas: bool = True  # False si los ciclistas tienen semáforo propio
    # Amarillo: "rilsa" (por velocidad) o "cinematico" (reacción y frenado)
    metodo_amarillo: str = "rilsa"
    tiempo_reaccion: float = 1.0
    desaceleracion: float = 2.5
    rojo_amarillo: float = 0.0
    # Verdes y ciclo
    verde_minimo_vehicular: float = 6.0
    verde_minimo_peatonal: float = 7.0
    perdida_arranque: float = 2.0
    ganancia_amarillo: float = 2.0
    metodo_ciclo: str = "webster"  # "webster", "rilsa" o "fijo"
    ciclo_fijo: float = 90.0
    ciclo_minimo: float = 60.0
    ciclo_maximo: float = 200.0
    multiplo_ciclo: int = 5
    saturacion_objetivo: float = 0.90
    # Organización de fases
    izquierda_permisiva: bool = False
    giro_con_peatones: bool = True
    fase_peatonal_exclusiva: bool = False
    max_fases: int = 5
    # Carriles BRT y bici del editor geométrico
    longitud_brt: float = 27.0  # biarticulado
    eq_brt: float = 4.5  # longitud_brt / 6 m por automóvil en cola
    saturacion_bici: float = 2000.0  # bicicletas por hora de verde y carril (FHWA-RD-98-108)
    v_entrada_bicicleta: float = 5.0  # m/s, RILSA 2.5.3
    giro_con_bicicletas: bool = True  # la derecha cede el paso a la bicicleta que sigue derecho


@dataclass
class FaseManual:
    """Fase de un plan existente que se quiere diagnosticar."""

    movimientos: list[str] = field(default_factory=list)
    verde: float = 20.0
    amarillo: float = 3.0
    todo_rojo: float = 2.0


@dataclass
class Interseccion:
    nombre: str = "Intersección sin nombre"
    ciudad: str = ""
    analista: str = ""
    fecha: str = ""
    periodo: str = ""
    notas: str = ""
    demarcacion_no_bloquear: bool = False
    senal_sr47: bool = False
    accesos: dict[str, Acceso] = field(default_factory=dict)
    islas: list[Isla] = field(default_factory=list)
    parametros: Parametros = field(default_factory=Parametros)
    plan_existente: list[FaseManual] = field(default_factory=list)
    version: int = VERSION_FORMATO
    complejo: bool = False  # viene del editor geométrico
    glorieta: Glorieta | None = None

    def sin_semaforo(self, a: str) -> bool:
        """Accesos de una glorieta que solo ceden el paso."""
        g = self.glorieta
        return g is not None and (
            g.modo == "yield" or g.modo == "partial" and a not in g.semaforizados
            or g.modo == "crosswalk" and not self.accesos[a].cebra.existe)

    @property
    def solo_cebras(self) -> bool:
        """Glorieta donde los semáforos detienen el tráfico ante las cebras, no ante el anillo."""
        return self.glorieta is not None and self.glorieta.modo == "crosswalk"

    def carriles_de_canal(self, a: str) -> int:
        """Cuántos carriles van por el canal de la derecha: los últimos, si solo tienen ese giro."""
        acc = self.accesos[a]
        if not acc.canal_derecha:
            return 0
        # El canal lleva al acceso que sigue por la derecha, no a uno que esté más allá.
        junto = min((b for b in self.accesos if b != a), key=lambda b: (acc.rumbo - self.accesos[b].rumbo) % 360, default="")
        n = 0
        for c in reversed(acc.carriles[1:]):  # al menos uno se queda en la calzada
            if not c.giros or any(clase_giro(a, g) != DERECHA or destino(a, g) != junto for g in c.giros):
                break
            n += 1
        return n

    def por_el_canal(self, a: str, carril: int) -> bool:
        return carril >= len(self.accesos[a].carriles) - self.carriles_de_canal(a)

    def cede(self, a: str, carril: int) -> bool:
        """Carril de entrada sin semáforo."""
        return self.sin_semaforo(a) or self.por_el_canal(a, carril) and self.accesos[a].canal_derecha.cede

    def cruce_sin_semaforo(self, a: str, cod: str) -> bool:
        """Parte de la cebra de un acceso que no tiene semáforo."""
        return self.sin_semaforo(a) or cod == codigo_peatonal(a, CANAL) and self.accesos[a].canal_derecha.cede

    def izquierda_cede(self, a: str) -> bool:
        """La izquierda avanza con el directo de enfrente y le cede el paso."""
        propia = self.accesos[a].izquierda
        return propia == "permissive" if propia else self.parametros.izquierda_permisiva

    def movimientos(self) -> list[tuple[str, str]]:
        """Pares (acceso, giro) que tienen al menos un carril."""
        return [
            (a, g)
            for a in TODOS_LOS_ACCESOS
            if a in self.accesos
            for g in giros_de(a)
            if g in self.accesos[a].giros_habilitados()
        ]

    def validar(self) -> None:
        """Lanza ErrorDeDatos con todos los problemas que impiden calcular."""
        errores = []
        if self.parametros.metodo_capacidad not in ("webster", "ajustada"):
            errores.append("El método de capacidad debe ser webster o ajustada.")
        if len(self.accesos) < 2:
            errores.append("Se necesitan al menos dos accesos.")
        for a, acc in self.accesos.items():
            if a not in (TODOS_LOS_ACCESOS if self.complejo else ACCESOS):
                errores.append(f"Acceso desconocido: {a}.")
                continue
            if not acc.carriles and acc.carriles_salida < 1:
                errores.append(f"Acceso {a}: no tiene carriles.")
            if any(c.ancho <= 0 for c in acc.carriles) or acc.ancho_carril_salida <= 0:
                errores.append(f"Acceso {a}: los anchos de carril deben ser mayores que cero.")
            if acc.velocidad <= 0:
                errores.append(f"Acceso {a}: la velocidad debe ser mayor que cero.")
            if acc.tipo_llegada not in range(1, 7):
                errores.append(f"Acceso {a}: el tipo de llegada va de 1 a 6.")
            if min(acc.maniobras, acc.buses_paradero, acc.cola_inicial, acc.saturacion_aguas_arriba) < 0:
                errores.append(f"Acceso {a}: hay datos de operación negativos.")
            if acc.cebra.existe and acc.cebra.ancho <= 0:
                errores.append(f"Acceso {a}: el ancho de la cebra debe ser mayor que cero.")
            for i, c in enumerate(acc.carriles, 1):
                if not c.giros and not (self.complejo and c.tipo == BICI):  # la cicloruta que termina aquí solo se dibuja
                    errores.append(f"Acceso {a}, carril {i}: no tiene ningún movimiento.")
            for g in acc.giros_habilitados():
                if g not in (giros_de(a) if self.complejo else GIROS):
                    errores.append(f"Acceso {a}: movimiento desconocido '{g}'.")
                    continue
                d = destino(a, g)
                for t in dict.fromkeys(c.tipo for c in acc.carriles if g in c.giros):
                    if d not in self.accesos or not self.accesos[d].salidas_para(t):
                        errores.append(
                            f"Movimiento {codigo_flujo(a, g, t)} ({NOMBRE_GIRO[clase_giro(a, g)].lower()} "
                            f"desde {a}): no hay carril de salida por {d}."
                        )
            todos = [(g, t, v) for t in (MIXTO, BRT, BICI) for g, v in acc.volumenes_de(t).items()]
            for g, t, v in todos:
                if any(getattr(v, t) < 0 for t in TIPOS_VEHICULO):
                    errores.append(f"Acceso {a}: hay volúmenes negativos.")
                # En el editor geométrico esa demanda queda como hallazgo del diagnóstico.
                if not self.complejo and v.total > 0 and g not in acc.giros_habilitados():
                    errores.append(
                        f"Movimiento {codigo_flujo(a, g, t)}: tiene volumen pero ningún carril lo permite."
                    )
                if not 0 < v.fhp <= 1:
                    errores.append(f"Movimiento {codigo_flujo(a, g, t)}: el FHP debe estar entre 0 y 1.")
        rumbos = sorted(acc.rumbo % 360 for acc in self.accesos.values())
        for r1, r2 in zip(rumbos, rumbos[1:] + [r + 360 for r in rumbos[:1]]):
            if len(rumbos) > 1 and r2 - r1 < 30:
                errores.append("Hay dos accesos separados por menos de 30 grados.")
        if self.accesos and not self.movimientos():
            errores.append("Ningún carril de entrada tiene movimientos.")
        parcial = self.glorieta is not None and self.glorieta.modo == "partial"
        if parcial and all(self.sin_semaforo(a) for a, x in self.accesos.items() if x.carriles):
            errores.append("En una glorieta parcialmente semaforizada, al menos un acceso debe tener semáforo.")
        if errores:
            raise ErrorDeDatos("\n".join(errores))

    # --- JSON -----------------------------------------------------------------
    def a_dict(self, completo: bool = False) -> dict:
        """Contenido del archivo. Con `completo`, también los datos nuevos que no se usan."""
        d = asdict(self)
        if not completo:
            usual, par = Acceso(), Parametros()
            for x, base, clave in [*((a, usual, "accesos") for a in d["accesos"].values()),
                                   (d["parametros"], par, "parametros")]:
                for k in SI_SE_USA[clave]:
                    if x[k] == getattr(base, k):
                        del x[k]
        if not self.complejo:
            partes = {
                "interseccion": [d], "acceso": d["accesos"].values(), "isla": d["islas"],
                "carril": [c for a in d["accesos"].values() for c in a["carriles"]],
                "parametros": [d["parametros"]], "cebra": [a["cebra"] for a in d["accesos"].values()],
            }
            for parte, lista in partes.items():
                for x in lista:
                    for clave in SOLO_COMPLEJO[parte]:
                        del x[clave]
        return d

    @classmethod
    def de_dict(cls, datos: dict) -> Interseccion:
        if datos.get("version", VERSION_FORMATO) > VERSION_FORMATO:
            raise ErrorDeDatos("El archivo fue creado con una versión más nueva de HASIC.")
        try:
            if datos.get("version", 1) == 1:
                quedan = {k: v for k, v in datos.get("parametros", {}).items()
                          if k not in PARAMETROS_RETIRADOS}
                datos = {**datos, "parametros": quedan, "version": VERSION_FORMATO}
            return _construir(cls, datos)
        except (TypeError, AttributeError) as e:
            raise ErrorDeDatos(f"El archivo no tiene el formato de HASIC: {e}") from e

    def guardar(self, ruta) -> None:
        texto = json.dumps(self.a_dict(), ensure_ascii=False, indent=2)
        Path(ruta).write_text(texto + "\n", encoding="utf-8")

    @classmethod
    def abrir(cls, ruta) -> Interseccion:
        try:
            datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            raise ErrorDeDatos(f"El archivo no es un JSON válido: {e}") from e
        if not isinstance(datos, dict):
            raise ErrorDeDatos("El archivo no tiene el formato de HASIC.")
        return cls.de_dict(datos)


def _construir(tipo, valor):
    """Reconstruye dataclasses anidadas a partir de diccionarios y listas."""
    if is_dataclass(tipo):
        tipos = typing.get_type_hints(tipo)
        conocidos = {f.name for f in fields(tipo)}
        sobrantes = set(valor) - conocidos
        if sobrantes:
            raise ErrorDeDatos(f"Campos desconocidos: {', '.join(sorted(sobrantes))}.")
        return tipo(**{k: _construir(tipos[k], v) for k, v in valor.items()})
    origen, args = typing.get_origin(tipo), typing.get_args(tipo)
    if origen is list:
        return [_construir(args[0], v) for v in valor]
    if origen is dict:
        return {k: _construir(args[1], v) for k, v in valor.items()}
    if tipo is float:
        return float(valor)
    if type(None) in args and valor is not None and is_dataclass(args[0]):
        return _construir(args[0], valor)
    return valor


def interseccion_nueva() -> Interseccion:
    """Cruce de cuatro accesos con el que arranca la interfaz."""

    def acceso(rumbo):
        return Acceso(
            rumbo=rumbo,
            carriles=[Carril(3.25, ["izquierda"]), Carril(3.25, ["directo", "derecha"])],
            carriles_salida=2,
            ancho_carril_salida=3.25,
            separador=2.0,
            volumenes={g: Volumen() for g in ("izquierda", "directo", "derecha")},
        )

    return Interseccion(accesos={a: acceso(RUMBO_ESTANDAR[a]) for a in ACCESOS})
