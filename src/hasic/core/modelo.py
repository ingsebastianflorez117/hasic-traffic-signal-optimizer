"""Modelo de datos de una intersección y su lectura y escritura en JSON.

Todas las longitudes van en metros, las velocidades en km/h, los tiempos en
segundos y los volúmenes en vehículos (o peatones) por hora.
"""

from __future__ import annotations

import json
import typing
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from pathlib import Path

from .codificacion import ACCESOS, GIROS, NOMBRE_GIRO, RUMBO_ESTANDAR, codigo, destino

VERSION_FORMATO = 2
PARAMETROS_RETIRADOS = ("v_entrada_peaton",)  # existían en la versión 1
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


@dataclass
class Cebra:
    existe: bool = True
    ancho: float = 4.0
    longitud: float | None = None  # None: se mide sobre el dibujo
    retranqueo: float = 2.0  # del borde de la intersección al inicio de la cebra
    volumen: float = 0  # peatones/h, ambos sentidos
    refugio: bool = False  # el separador sirve de refugio peatonal
    caras_peatonales: int = 2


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

    def giros_habilitados(self) -> set[str]:
        return {g for c in self.carriles for g in c.giros}


@dataclass
class Isla:
    """Isla o separador adicional. Se dibuja, pero no altera las trayectorias."""

    x: float = 0.0
    y: float = 0.0
    largo: float = 4.0
    ancho: float = 2.0
    rotacion: float = 0.0
    forma: str = "rectangular"  # o "triangular"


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

    def movimientos(self) -> list[tuple[str, str]]:
        """Pares (acceso, giro) que tienen al menos un carril."""
        return [
            (a, g)
            for a in ACCESOS
            if a in self.accesos
            for g in GIROS
            if g in self.accesos[a].giros_habilitados()
        ]

    def validar(self) -> None:
        """Lanza ErrorDeDatos con todos los problemas que impiden calcular."""
        errores = []
        if len(self.accesos) < 2:
            errores.append("Se necesitan al menos dos accesos.")
        for a, acc in self.accesos.items():
            if a not in ACCESOS:
                errores.append(f"Acceso desconocido: {a}.")
                continue
            if not acc.carriles and acc.carriles_salida < 1:
                errores.append(f"Acceso {a}: no tiene carriles.")
            if any(c.ancho <= 0 for c in acc.carriles) or acc.ancho_carril_salida <= 0:
                errores.append(f"Acceso {a}: los anchos de carril deben ser mayores que cero.")
            if acc.velocidad <= 0:
                errores.append(f"Acceso {a}: la velocidad debe ser mayor que cero.")
            if acc.cebra.existe and acc.cebra.ancho <= 0:
                errores.append(f"Acceso {a}: el ancho de la cebra debe ser mayor que cero.")
            for i, c in enumerate(acc.carriles, 1):
                if not c.giros:
                    errores.append(f"Acceso {a}, carril {i}: no tiene ningún movimiento.")
            for g in acc.giros_habilitados():
                if g not in GIROS:
                    errores.append(f"Acceso {a}: movimiento desconocido '{g}'.")
                    continue
                d = destino(a, g)
                if d not in self.accesos or self.accesos[d].carriles_salida < 1:
                    errores.append(
                        f"Movimiento {codigo(a, g)} ({NOMBRE_GIRO[g].lower()} desde {a}): "
                        f"no hay carril de salida por {d}."
                    )
            for g, v in acc.volumenes.items():
                if any(getattr(v, t) < 0 for t in TIPOS_VEHICULO):
                    errores.append(f"Acceso {a}: hay volúmenes negativos.")
                if v.total > 0 and g not in acc.giros_habilitados():
                    errores.append(
                        f"Movimiento {codigo(a, g)}: tiene volumen pero ningún carril lo permite."
                    )
                if not 0 < v.fhp <= 1:
                    errores.append(f"Movimiento {codigo(a, g)}: el FHP debe estar entre 0 y 1.")
        rumbos = sorted(acc.rumbo % 360 for acc in self.accesos.values())
        for r1, r2 in zip(rumbos, rumbos[1:] + [r + 360 for r in rumbos[:1]]):
            if len(rumbos) > 1 and r2 - r1 < 30:
                errores.append("Hay dos accesos separados por menos de 30 grados.")
        if self.accesos and not self.movimientos():
            errores.append("Ningún carril de entrada tiene movimientos.")
        if errores:
            raise ErrorDeDatos("\n".join(errores))

    # --- JSON -----------------------------------------------------------------
    def a_dict(self) -> dict:
        return asdict(self)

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
