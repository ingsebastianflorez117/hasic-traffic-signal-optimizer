"""Sesión del editor geométrico: el documento es el JSON 2.0 de core/esquema.py.

Toda edición, incluido arrastrar un vértice, escribe en el JSON. El dibujo (escena), los avisos y el
cálculo se obtienen después a partir de él.
"""

from __future__ import annotations

import copy
import json
import math
import zlib
from dataclasses import asdict

import numpy as np

from .. import __version__
from ..core import esquema
from ..core.codificacion import (
    ACCESOS,
    BICI,
    DERECHA,
    DIRECTO,
    GIRO_U,
    IZQUIERDA,
    MIXTO,
    NOMBRE_ACCESO,
    NOMBRE_TIPO,
    RUMBO_ESTANDAR,
    TIPOS_CARRIL,
    TODOS_LOS_ACCESOS,
    clase_giro,
    codigo,
    codigo_flujo,
    destino,
    giros_de,
    nombre_giro,
    opuesto,
)
from ..core.conflictos import puntos_de_conflicto
from ..core.demanda import asignar_demanda
from ..core.entretiempos import (
    despeje_peatonal,
    largos_de_tramos,
    longitud_cruce,
    verde_minimo_peatonal,
)
from ..core.geometria import REFUGIO_MINIMO, Geometria
from ..core.glorieta import CEBRA_MAS_CERCANA
from ..core.modelo import ErrorDeDatos, Interseccion
from ..core.normativa import ADVERTENCIA, Normativa, aviso_compartidos, carriles_compartidos
from ..gui.controles import Control, acceso_en, controles_de_acceso, mover_control
from ..utils import planta as gr
from .escena import Escena
from .sesion import MAX_HISTORIA, Sesion, _json, _tabla

SEPARACION_MINIMA = 30  # grados entre accesos vecinos
MAX_FASES = 8
VERDE_CENTRAL = 1.0  # m de verde a cada lado de una cicloruta central nueva
REFUGIO_USUAL = 2.0  # m de ancho al crear un refugio; el mínimo del Manual es 1,80 m
_DESTINO_JSON = {  # controlador del dibujo -> campo del JSON que escribe
    "retranqueo": ("crosswalk", "offset_m"), "cebra": ("crosswalk", "width_m"),
    "detencion": ("stop_line", "offset_m"),
}
ANILLO = 990  # índice del controlador de la isla central
SEPARADOR = 900  # los controladores del separador usan 900 más la posición de su acceso
CABEZAS = 700  # zonas de los semáforos: 700 más 25 por acceso y la posición de la cabeza
LINEAS = 600  # zonas de las líneas de parada: 600 más la posición del acceso
CABEZAS_POR_ACCESO = 25
USUARIOS = dict(zip(("vehicle", "brt", "bici"), TIPOS_CARRIL))
NORMA = Normativa()
_MEDIDAS_ISLA = ("largo_isla", "ancho_isla", "giro_isla")

class SesionCompleja(Sesion):
    def __init__(self, texto: str | None = None):
        self.doc = esquema.leer(texto) if texto else esquema.documento_nuevo()
        self._reiniciar_seleccion()
        self.ver_conflictos = False
        self.paso_angulo, self.paso = 15, 0.25  # ajuste al arrastrar, en grados y en metros
        self.resultado = None
        self._historia = [self._texto()]
        self._pos = 0

    # --- documento -------------------------------------------------------------------
    @property
    def inter(self) -> Interseccion:
        """Modelo de cálculo, derivado siempre del JSON."""
        return esquema.a_interseccion(self.doc)

    @property
    def _cruce(self) -> dict:
        return self.doc["intersections"][0]

    def _datos(self, a: str) -> dict:
        for x in self._cruce["accesses"]:
            if x["id"] == a:
                return x
        raise ErrorDeDatos(f"No existe el acceso {a}.")

    def _carriles(self, a: str, sentido: str) -> list[dict]:
        return [c for c in self._datos(a)["lanes"] if c["direction"] == sentido]

    def _texto(self) -> str:
        return _json(self.doc)

    def documento(self) -> str:
        """Archivo que se guarda. `conflicts` lleva los puntos calculados en este momento."""
        doc = copy.deepcopy(self.doc)
        geo = Geometria(self.inter)
        doc["intersections"][0]["conflicts"] = esquema.conflictos_a_json(
            geo, puntos_de_conflicto(geo))
        return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"

    def _firma(self) -> int:
        """Identifica el documento: los resultados de otra firma son de antes del último cambio."""
        return zlib.crc32(self._texto().encode())

    def estado(self) -> str:
        cruce, inter = self._cruce, self.inter
        self._revisar_seleccion()
        geo = Geometria(inter)
        escena = EscenaCompleja(geo, self.acceso, self.ver_conflictos, self.sel, self._pieza(),
                                len(cruce["islands"]))
        n = len(cruce["islands"])
        return _json({
            "version": __version__, "firma": self._firma(), "huerfanos": self._huerfanos(),
            "medidas": medidas(geo), "cabezas": {a: [[round(c.lateral, 2), c.lugar] for c in gr.cabezas(geo, a) if c.movible] for a in geo.accesos},
            "inter": self.doc, "acceso": self.acceso, "sel": self.sel,
            "indice": cruce["accesses"].index(self._datos(self.acceso)),
            "accesos": [[a, f"{NOMBRE_ACCESO[a]} ({a})"] for a in inter.accesos],
            "giros": {a: [[codigo(a, g), f"{codigo(a, g)}  {nombre_giro(a, g)}"
                           + ("" if g.startswith("hacia") else f" hacia {destino(a, g)}")]
                          for g in giros_de(a) if self._tiene_salida(a, g)] for a in inter.accesos},
            "demanda": self._filas_demanda(),
            "cebras": {a: round(g.longitud_cebra, 2) for a, g in geo.accesos.items()},
            "tramos": {a: [round(x, 2) for x in largos_de_tramos(geo, a)]
                       for a, g in geo.accesos.items() if g.cebra_ini is not None},
            "estaciones": {k if k < n else i.acceso: round(i.estacion, 2)
                           for k, i in enumerate(geo.islas) if i.estacion is not None},
            "anchos": {a: {s: round(sum(c["width_m"] for c in self._carriles(a, s)), 3)
                           for s in ("in", "out")} for a in inter.accesos},
            "compartidos": {f"{a}-{i}": aviso_compartidos({(a, i): m})
                            for (a, i), m in carriles_compartidos(geo, NORMA).items()},
            "partes": {a: [[p.codigo, p.clase, round(sum(largos_de_tramos(geo, a, p.codigo)), 2)] for p in g.partes]
                       for a, g in geo.accesos.items()},
            "canales": {a: g.via_canal is not None and any(x.seleccion == ["canal", a] for x in geo.islas)
                        for a, g in geo.accesos.items()},
            "distancias": _distancias(geo),
            "radios": {a: [round(c[2], 1) for c in g.curvas] for a, g in geo.accesos.items()},
            "parametros": asdict(inter.parametros), "pasos": [self.paso_angulo, self.paso],
            "formas": escena.formas, "controles": escena.controles, "radio": escena.radio,
            "deshacer": self._pos > 0, "rehacer": self._pos < len(self._historia) - 1,
        })

    def _tiene_salida(self, a: str, g: str) -> bool:
        b = destino(a, g)
        return any(x["id"] == b and any(c["direction"] == "out" for c in x["lanes"])
                   for x in self._cruce["accesses"])

    def _filas_demanda(self) -> list:
        """Movimientos con carril o con volumen, para la tabla de volúmenes."""
        filas = []
        circula = {(d.acceso, d.giro, d.origen): d.carril for d in asignar_demanda(self.inter)}
        for i, x in enumerate(self._cruce["accesses"]):
            for tipo, usuario in zip(TIPOS_CARRIL, ("vehicle", "brt", "bici")):
                con_carril = {m for c in x["lanes"] if c["type"] == tipo for m in c["movements"]}
                for g in giros_de(x["id"]):
                    m = codigo(x["id"], g)
                    if m not in con_carril and not any(
                            v for k, v in x["volumes"][usuario].get(m, {}).items() if k != "phf"):
                        continue
                    va_por = circula.get((x["id"], g, tipo), tipo)
                    nota = ("" if va_por == tipo else "sin carril" if va_por is None
                            else "por carril mixto")
                    filas.append([i, usuario, m,
                                  f"{codigo_flujo(x['id'], g, tipo)}  {x['id']}→{destino(x['id'], g)}",
                                  nota])
        return filas

    # --- historial ---------------------------------------------------------------------
    def _confirmar(self) -> str:
        """Valida el JSON editado y lo agrega al historial; si no es válido, lo deja como estaba."""
        try:
            self.doc = esquema.normalizar(self.doc)
        except ErrorDeDatos:
            self.doc = json.loads(self._historia[self._pos])
            raise
        actual = self._texto()
        if actual != self._historia[self._pos]:
            self._historia = [*self._historia[: self._pos + 1], actual][-MAX_HISTORIA:]
            self._pos = len(self._historia) - 1
        return self.estado()

    def historia(self, paso: int) -> str:
        if 0 <= self._pos + paso < len(self._historia):
            self._pos += paso
            self.doc = json.loads(self._historia[self._pos])
        return self.estado()

    def abrir(self, texto: str) -> str:
        """Reemplaza el documento. Deshacer recupera el anterior."""
        self.doc = esquema.leer(texto)
        self.sig = ("", "")
        self._reiniciar_seleccion()
        return self._confirmar()

    def nueva(self, tipo: str = "") -> str:
        """Cruce nuevo o, según `tipo`, "glorieta", "glorieta_basica" o "miniglorieta"."""
        self.doc = (esquema.documento_miniglorieta() if tipo == "miniglorieta"
                    else esquema.documento_glorieta(tipo == "glorieta_basica") if tipo.startswith("glorieta")
                    else esquema.documento_nuevo())
        self.sig = ("", "")
        self._reiniciar_seleccion()
        return self._confirmar()

    def _reiniciar_seleccion(self) -> None:
        self.acceso = self._cruce["accesses"][0]["id"]
        self.sel: list = ["acceso", self.acceso]

    def validar(self, texto: str) -> str:
        """Revisa un JSON sin aplicarlo y resume lo que contiene."""
        doc = esquema.leer(texto)
        cruce = doc["intersections"][0]
        problema = ""
        try:
            esquema.a_interseccion(doc).validar()
        except ErrorDeDatos as e:
            problema = str(e)
        return _json({
            "accesos": len(cruce["accesses"]), "islas": len(cruce["islands"]),
            "carriles": sum(len(a["lanes"]) for a in cruce["accesses"]),
            "intersecciones": len(doc["intersections"]), "conexiones": len(doc["connections"]),
            "problema": problema,
        })

    # --- selección ------------------------------------------------------------------------
    # Una selección es ["acceso", "N"], ["carril", "N", "in", 0], ["cebra", "N"],
    # ["separador", "N"], ["linea", "N"], ["semaforos", "N"], ["isla", 0] o ["anillo"].
    def seleccionar(self, *sel) -> str:
        self.sel = list(sel)
        if sel[0] != "isla":
            self.acceso = sel[1] if len(sel) > 1 else self.acceso
        return self.estado()

    def _revisar_seleccion(self) -> None:
        """Vuelve al acceso si el elemento elegido ya no existe."""
        ids = [x["id"] for x in self._cruce["accesses"]]
        if self.acceso not in ids:
            self.acceso = ids[0]
        que, *resto = self.sel
        existe = {
            "acceso": lambda: resto[0] in ids, "cebra": lambda: resto[0] in ids,
            "linea": lambda: resto[0] in ids, "semaforos": lambda: resto[0] in ids,
            "separador": lambda: resto[0] in ids,
            "carril": lambda: resto[0] in ids and resto[2] < len(self._carriles(*resto[:2])),
            "isla": lambda: resto[0] < len(self._cruce["islands"]),
            "anillo": lambda: "roundabout" in self._cruce,
        }[que]()
        if not existe:
            self.sel = ["acceso", self.acceso]
        if self.sel[0] == "isla":  # el resto de la página sigue al acceso de la isla
            self.acceso = self._cruce["islands"][self.sel[1]].get("access") or self.acceso

    def ajuste(self, angulo: float, paso: float) -> str:
        """Pasos del arrastre, en grados y en metros."""
        self.paso_angulo, self.paso = max(1, angulo), max(0.05, paso)
        return self.estado()

    def bajo(self, x: float, y: float) -> str:
        """Selección que corresponde a un punto del dibujo, o null."""
        geo, p = Geometria(self.inter), np.array([x, -y])
        for a in geo.accesos:
            if any(np.hypot(*(p - c.punto)) <= 1.2 for c in gr.cabezas(geo, a)):
                return _json(["semaforos", a])
        for i in reversed(range(len(geo.islas))):
            if _dentro(p, geo.islas[i].vertices):
                n = len(self._cruce["islands"])
                if propia := geo.islas[i].seleccion:
                    return _json(["acceso", propia[1]] if propia[0] == "canal" else propia)
                if i >= n and not geo.islas[i].acceso:
                    return _json(["anillo"])
                return _json(["isla", i] if i < n else ["separador", geo.islas[i].acceso])
        for a, g in geo.accesos.items():
            t, d = float(p @ g.u), float(p @ g.r)
            if (g.cebra_ini is not None and g.banda_ini - 0.2 <= t <= g.banda_fin + 0.2
                    and g.lado_cebra[0] <= d <= g.lado_cebra[1]):
                return _json(["cebra", a])
            if g.carriles and _dentro(p, _zona_linea(g, geo.inter.accesos[a]).tolist()):
                return _json(["linea", a])
        if geo.anillo and np.hypot(*p) <= geo.anillo.exterior:
            return _json(["anillo"])
        donde = acceso_en(geo, p)
        if donde is None:
            return _json(None)
        a = donde[0]
        g, d = geo.accesos[a], float(p @ geo.accesos[a].r)
        if float(p @ g.u) > g.lejos + 1:
            return _json(None)
        for sentido, carriles in (("in", g.carriles), ("out", g.salidas)):
            for i, (desvio, ancho) in enumerate(carriles):
                if abs(d - desvio) <= ancho / 2:
                    return _json(["carril", a, sentido, i])
        return _json(["acceso", a])

    # --- edición -----------------------------------------------------------------------------
    def _fijar(self, ruta, valor) -> None:
        """Escribe un valor en el JSON; crea los volúmenes que aún no existan."""
        if ruta[:1] != ["project"] and ruta[:2] != ["intersections", 0]:
            raise ErrorDeDatos("Solo se edita la primera intersección.")
        objeto = self.doc
        try:
            for i, clave in enumerate(ruta[:-1]):
                if isinstance(objeto, dict) and i > 1 and ruta[i - 2] == "volumes":
                    objeto = objeto.setdefault(clave, {})
                else:
                    objeto = objeto[clave]
            objeto[ruta[-1]] = valor
        except (KeyError, IndexError, TypeError) as e:
            raise ErrorDeDatos(f"No existe el dato {ruta[-1]}.") from e

    def _op_girar(self, a, angulo):
        """Ángulo exacto escrito en el inspector."""
        self._validar_angulo(a, angulo)
        self._datos(a)["angle_deg"] = angulo % 360

    def _op_girar_todo(self, grados):
        """Gira el cruce completo en sentido antihorario: no cambian los ángulos entre accesos ni los códigos."""
        for x in self._cruce["accesses"]:
            x["angle_deg"] = round((x["angle_deg"] + grados) % 360, 2)
        giro = math.radians(grados)
        cos, sen = math.cos(giro), math.sin(giro)

        def girado(x, y):
            return [round(x * cos - y * sen, 2), round(x * sen + y * cos, 2)]

        for i in self._cruce["islands"]:
            if i["shape"] == "polygon":
                i["vertices"] = [girado(*v) for v in i["vertices"]]
            elif not i.get("access"):  # las de un acceso giran con él
                i["x_m"], i["y_m"] = girado(i["x_m"], i["y_m"])
                i["angle_deg"] = round((i["angle_deg"] + grados + 180) % 360 - 180, 2)

    def _validar_angulo(self, a: str, angulo: float) -> None:
        otros = {x["id"]: x["angle_deg"] for x in self._cruce["accesses"] if x["id"] != a}
        for b, ang in otros.items():
            if abs((angulo - ang + 180) % 360 - 180) < SEPARACION_MINIMA:
                raise ErrorDeDatos(f"Debe haber al menos {SEPARACION_MINIMA}° hasta el acceso {b}.")
        if not esquema.orden_valido({**otros, a: angulo}):
            raise ErrorDeDatos("El acceso no puede pasar al otro lado de un vecino, porque "
                               "cambiarían los códigos de los giros.")

    def _op_agregar_acceso(self, angulo):
        """Agrega el acceso que falta y que mejor corresponde al ángulo.

        Prefiere N, S, E u O, que conservan los códigos de movimiento 1 a 10, si están a menos de 45°.
        """
        presentes = {x["id"] for x in self._cruce["accesses"]}
        if len(presentes) >= self._cruce["max_accesses"]:
            raise ErrorDeDatos(f"La intersección ya tiene {len(presentes)} accesos, el máximo "
                               "configurado. Amplíelo en Parámetros, hasta 8.")

        def lejania(a):
            d = abs((esquema.angulo_de(RUMBO_ESTANDAR[a]) - angulo + 180) % 360 - 180)
            return (0 if a in ACCESOS and d < 45 else 1, d)

        error = None
        for a in sorted((a for a in TODOS_LOS_ACCESOS if a not in presentes), key=lejania):
            try:
                self._validar_angulo(a, angulo)
            except ErrorDeDatos as e:
                error = error or e
                continue
            self._cruce["accesses"].append(esquema.acceso_nuevo(a, angulo % 360))
            self._cruce["accesses"].sort(key=lambda x: TODOS_LOS_ACCESOS.index(x["id"]))
            self._conectar(a)
            self.acceso, self.sel = a, ["acceso", a]
            # Cada acceso adicional suele necesitar su propia fase.
            par, n = self._cruce["parameters"], len(self._cruce["accesses"])
            if n > len(ACCESOS):
                usual = esquema.USUALES.max_fases
                par["max_fases"] = max(par.get("max_fases", usual), min(MAX_FASES, usual + n - 4))
            return
        raise error

    def _conectar(self, nuevo: str) -> None:
        """Ajusta los movimientos de los carriles mixtos al acceso que se acaba de agregar."""
        propios = self._carriles(nuevo, "in")[0]
        propios["movements"] = [codigo(nuevo, g) for g in giros_de(nuevo)
                                if clase_giro(nuevo, g) != GIRO_U and self._tiene_salida(nuevo, g)]
        for x in self._cruce["accesses"]:
            mixtos = [c for c in self._carriles(x["id"], "in") if c["type"] == MIXTO]
            if x["id"] == nuevo or not mixtos:
                continue
            giro = esquema.movimiento_hacia(x["id"], nuevo)
            clase = clase_giro(x["id"], giro)
            for c in {IZQUIERDA: mixtos[:1], DERECHA: mixtos[-1:]}.get(clase, mixtos):
                c["movements"].append(codigo(x["id"], giro))

    def _op_quitar_acceso(self, a):
        if len(self._cruce["accesses"]) <= 1:
            raise ErrorDeDatos("Debe quedar al menos un acceso.")
        self._cruce["accesses"].remove(self._datos(a))
        self._cruce["islands"] = [i for i in self._cruce["islands"] if i.get("access") != a]
        if g := self._cruce.get("roundabout"):
            g["signalized_accesses"] = [x for x in g["signalized_accesses"] if x != a]
            if g["signal_mode"] == "partial" and not g["signalized_accesses"]:
                g["signal_mode"] = "per_access"
            if a in g["through_axis"]:
                g["through_axis"] = []
        self._quitar_movimientos_sin_salida()

    def _quitar_movimientos_sin_salida(self) -> None:
        """Borra de los carriles los movimientos hacia un acceso eliminado o sin carriles de salida."""
        salidas = {x["id"]: {c["type"] for c in x["lanes"] if c["direction"] == "out"}
                   for x in self._cruce["accesses"]}
        for x in self._cruce["accesses"]:
            de = {codigo(x["id"], g): destino(x["id"], g) for g in giros_de(x["id"])}
            for c in x["lanes"]:
                quedan = [m for m in c["movements"] if {c["type"], MIXTO} & salidas.get(de[m], set())]
                if quedan != c["movements"]:
                    c["movements"] = quedan or self._movimiento_usual(x["id"])

    def _op_agregar_carril(self, a, sentido, tipo):
        """El BRT entra junto al separador, la bicicleta junto al andén y el mixto entre los dos."""
        carriles = self._carriles(a, sentido)
        orden = {"brt": 0, MIXTO: 1, "bici": 2}
        pos = sum(orden[c["type"]] <= orden[tipo] for c in carriles)
        movimientos = []
        if sentido == "in":
            movimientos = self._movimiento_usual(a)
        carriles.insert(pos, esquema.carril(tipo, sentido, movimientos=movimientos))
        self._reemplazar_carriles(a, sentido, carriles)
        self.acceso, self.sel = a, ["carril", a, sentido, pos]

    # --- efecto de eliminar carriles y accesos ---------------------------------------------------
    def _corrientes(self) -> dict[tuple[str, str, str], dict]:
        """Cada movimiento y usuario con carril o con volumen: por dónde entra, por dónde sale y cuánto."""
        inter = self.inter
        lista = {}
        for x in self._cruce["accesses"]:
            a = x["id"]
            acc = inter.accesos[a]
            for u, tipo in USUARIOS.items():
                for g in giros_de(a):
                    m = codigo(a, g)
                    v = x["volumes"][u].get(m, {})
                    volumen = sum(n for k, n in v.items() if k != "phf")
                    propios = [i for i, c in enumerate(acc.carriles) if c.tipo == tipo and g in c.giros]
                    if not volumen and not propios:
                        continue
                    entra = next((t for t in (tipo, MIXTO) if g in acc.giros_habilitados(t)), None)
                    b = inter.accesos.get(destino(a, g))
                    tipos = {c.tipo for c in b.salidas} if b else set()
                    sale = next((t for t in (entra, MIXTO) if t in tipos), None)
                    lista[a, u, m] = {"volumen": volumen, "entra": entra, "sale": sale, "carriles": propios,
                                      "nombre": f"{codigo_flujo(a, g, tipo)}  {a}→{destino(a, g)}"}
        return lista

    def _huerfanos(self) -> list[list]:
        """Movimientos con volumen que ningún carril atiende. Su demanda no entra en el cálculo."""
        return [[a, u, m, x["nombre"], x["volumen"]] for (a, u, m), x in self._corrientes().items()
                if x["volumen"] and not (x["entra"] and x["sale"])]

    def impacto(self, nombre: str = "", *args) -> str:
        """Qué movimientos pierden su carril con una operación, sin aplicarla, y qué se puede hacer.

        Sin operación, revisa los movimientos que ya están sin carril.
        """
        doc, sel, acceso = copy.deepcopy(self.doc), self.sel, self.acceso
        antes = self._corrientes()
        try:
            if nombre:
                getattr(self, f"_op_{nombre}")(*args)
                self.doc = esquema.normalizar(self.doc)
            filas = self._filas_de_impacto(antes, self._corrientes(), not nombre)
            if nombre == "movimiento":  # se quitó de ese carril a propósito: no se ofrece devolverlo a él
                for f in filas:
                    f["opciones"] = [o for o in f["opciones"] if o[0] != f"carril:{args[1]}"]
                    f["elegida"] = f["elegida"] and "eliminar"
            return _json(filas)
        finally:
            self.doc, self.sel, self.acceso = doc, sel, acceso

    def _filas_de_impacto(self, antes, despues, revision) -> list[dict]:
        ids, filas = {x["id"] for x in self._cruce["accesses"]}, []
        for (a, u, m), x in antes.items():
            y = despues.get((a, u, m))
            fila = {"acceso": a, "usuario": u, "movimiento": m, "nombre": x["nombre"],
                    "volumen": x["volumen"], "opciones": [], "elegida": ""}
            if a not in ids:
                filas.append(fila | {"efecto": "Se elimina con el acceso"})
                continue
            entra, sale = (y["entra"], y["sale"]) if y else (None, None)
            # De carril mixto a carril propio gana, no pierde: el directo de bicicletas cuando su salida pasa a ser de bici.
            valor = {None: 0, MIXTO: 1}
            pierde = any(valor.get(n, 2) < valor.get(v, 2) for n, v in ((entra, x["entra"]), (sale, x["sale"])))
            if not pierde and not (revision and x["volumen"] and not (entra and sale)):
                if y["carriles"] != x["carriles"] and len(y["carriles"]) < len(x["carriles"]):
                    cuales = ", ".join(f"{a}{i + 1}" for i in y["carriles"])
                    filas.append(fila | {"efecto": f"Sigue por el carril {cuales}"})
                continue
            filas.append(fila | self._opciones(a, u, m, x, entra, sale, despues))
        return filas

    def _opciones(self, a, u, m, x, entra, sale, despues) -> dict:
        tipo, opciones, elegida = USUARIOS[u], [], "eliminar"
        solo = [c for c in self._carriles(a, "in") if c["type"] == tipo and c["movements"] == [m]]
        opciones.append(["eliminar", "Eliminar el movimiento" + (" y su volumen" if x["volumen"] else "")
                         + (" y el carril que queda vacío" if solo and tipo != MIXTO else "")])
        if entra and sale:
            efecto = (f"Pierde el carril de salida {NOMBRE_TIPO[x['sale']]}" if entra == x["entra"]
                      else f"Pierde el carril {NOMBRE_TIPO[tipo]}")
            opciones.append(["mantener", "Conservarlo por carril mixto"])
        else:
            destino_vivo = any(codigo(a, g) == m and self._tiene_salida(a, g) for g in giros_de(a))
            efecto = "Queda sin carril" if destino_vivo else "Queda sin salida"
            if destino_vivo:
                carriles = [c for c in self._carriles(a, "in") if c["type"] in (tipo, MIXTO)]
                carriles.sort(key=lambda c: c["type"] != tipo)
                opciones += [[f"carril:{c['index']}", f"Pasarlo al carril {a}{c['index'] + 1} ({NOMBRE_TIPO[c['type']]})"]
                             for c in carriles]
                if carriles and u == "vehicle":
                    elegida = f"carril:{min(carriles, key=lambda c: abs(c['index'] - min(x['carriles'], default=0)))['index']}"
        if x["volumen"]:
            opciones += [[f"movimiento:{m2}", f"Sumar su volumen a {y['nombre'].split('  ')[0]}"]
                         for (b, v, m2), y in despues.items()
                         if (b, v) == (a, u) and m2 != m and y["entra"] and y["sale"]]
        return {"efecto": efecto, "opciones": opciones, "elegida": elegida}

    def operar_con(self, decisiones: str, nombre: str = "", *args) -> str:
        """Aplica una operación junto con lo decidido para cada movimiento, en un solo paso del historial.

        `decisiones` es una lista de [acceso, usuario, movimiento, opción], con las opciones de `impacto`.
        """
        try:
            if nombre:
                getattr(self, f"_op_{nombre}")(*args)
            for a, u, m, opcion in json.loads(decisiones):
                self._decidir(a, u, m, *opcion.split(":", 1))
        except (ErrorDeDatos, KeyError, IndexError, ValueError):
            self.doc = json.loads(self._historia[self._pos])
            raise
        return self._confirmar()

    def _decidir(self, a, u, m, opcion, valor="") -> None:
        dato, tipo = self._datos(a), USUARIOS[u]
        volumenes = dato["volumes"][u]
        if opcion == "carril":
            c = self._carriles(a, "in")[int(valor)]
            if m not in c["movements"]:
                c["movements"].append(m)
        elif opcion in ("eliminar", "movimiento"):
            v = volumenes.pop(m, None)
            if opcion == "movimiento" and v:
                suma = volumenes.setdefault(valor, dict.fromkeys(v, 0) | {"phf": v.get("phf", 1)})
                for k in v:
                    if k != "phf":
                        suma[k] = suma.get(k, 0) + v[k]
            for c in [c for c in self._carriles(a, "in") if c["type"] == tipo and m in c["movements"]]:
                if len(c["movements"]) > 1:
                    c["movements"].remove(m)
                elif tipo != MIXTO and len(dato["lanes"]) > 1:  # un carril exclusivo sin movimientos sobra
                    self._reemplazar_carriles(a, "in", [x for x in self._carriles(a, "in") if x is not c])

    def _movimiento_usual(self, a) -> list[str]:
        """El directo o, si no hay salida por el frente, el primer giro que la tenga."""
        orden = (DIRECTO, IZQUIERDA, DERECHA)
        posibles = [g for g in giros_de(a) if clase_giro(a, g) != GIRO_U and self._tiene_salida(a, g)]
        return [codigo(a, g) for g in sorted(posibles, key=lambda g: orden.index(clase_giro(a, g)))[:1]]

    def _reemplazar_carriles(self, a, sentido, carriles):
        for i, c in enumerate(carriles):
            c["index"] = i
        otro = "out" if sentido == "in" else "in"
        partes = {sentido: carriles, otro: self._carriles(a, otro)}
        self._datos(a)["lanes"] = partes["in"] + partes["out"]

    def _op_quitar_carril(self, a, sentido, i):
        carriles = self._carriles(a, sentido)
        if len(self._datos(a)["lanes"]) <= 1:
            raise ErrorDeDatos("El acceso debe tener al menos un carril.")
        carriles.pop(i)
        self._reemplazar_carriles(a, sentido, carriles)
        if sentido == "out":
            self._quitar_movimientos_sin_salida()
        self.sel = ["acceso", a]

    def _op_mover_carril(self, a, sentido, i, paso):
        carriles = self._carriles(a, sentido)
        j = i + paso
        if 0 <= j < len(carriles):
            carriles[i], carriles[j] = carriles[j], carriles[i]
            self._reemplazar_carriles(a, sentido, carriles)
            self.sel = ["carril", a, sentido, j]

    def _op_tipo_carril(self, a, sentido, i, tipo):
        """Cambia el tipo. El ancho solo cambia si aún era el usual del tipo anterior."""
        c = self._carriles(a, sentido)[i]
        if c["width_m"] == esquema.ANCHO_USUAL[c["type"]]:
            c["width_m"] = esquema.ANCHO_USUAL[tipo]
        c["type"] = tipo
        if sentido == "out":
            self._quitar_movimientos_sin_salida()

    def _op_sentido_carril(self, a, sentido, i):
        """Invierte el sentido; queda junto al separador, en el otro lado."""
        nuevo = "out" if sentido == "in" else "in"
        carriles = self._carriles(a, sentido)
        c = carriles.pop(i)
        self._reemplazar_carriles(a, sentido, carriles)
        c |= {"direction": nuevo, "movements": self._movimiento_usual(a) if nuevo == "in" else []}
        self._reemplazar_carriles(a, nuevo, [c, *self._carriles(a, nuevo)])
        if sentido == "out":
            self._quitar_movimientos_sin_salida()
        self.sel = ["carril", a, nuevo, 0]

    def _op_movimiento(self, a, i, m):
        movimientos = self._carriles(a, "in")[i]["movements"]
        if m in movimientos:
            movimientos.remove(m)
        else:
            movimientos.append(m)

    def _op_izquierda(self, a, valor):
        """Izquierda de un acceso: con fase propia, cediendo el paso al directo de enfrente, o la general."""
        self._datos(a)["left_turn"] = valor or ""

    def _op_canal_derecha(self, a, existe):
        """Pone o quita el canal de la derecha. Si hace falta, le abre un carril solo para ese giro."""
        dato = self._datos(a)
        dato["right_turn_channel"] = {} if existe else None
        self.acceso, self.sel = a, ["acceso", a]
        if not existe:
            return
        giro = {codigo(a, g): clase_giro(a, g) for g in giros_de(a)}
        carriles = self._carriles(a, "in")
        ultimo = carriles[-1]
        derechas = [m for m in ultimo["movements"] if giro[m] == DERECHA]
        if ultimo["type"] != MIXTO or not derechas:
            raise ErrorDeDatos("El carril de entrada junto al andén debe ser mixto y tener derecha.")
        if len(derechas) < len(ultimo["movements"]) or len(carriles) == 1:
            if len(derechas) == len(ultimo["movements"]):
                raise ErrorDeDatos("La entrada necesita otro carril, además del de derecha.")
            ultimo["movements"] = [m for m in ultimo["movements"] if m not in derechas]
            self._reemplazar_carriles(a, "in", [*carriles, esquema.carril(movimientos=derechas, ancho=ultimo["width_m"])])

    def _op_mitades(self, a, existe):
        """Semáforos distintos en la entrada y en la salida. Necesita un refugio entre las dos."""
        dato = self._datos(a)
        s = dato["splitter_island"]
        central = Geometria(self.inter).accesos[a].ciclo_central  # su plataforma ya sirve de refugio
        if existe and not central and not (s["enabled"] and s["refuge"] and s["width_m"] >= REFUGIO_MINIMO):
            self._op_agregar_separador(a, True)
        dato["crosswalk"]["split"] = existe
        self.acceso, self.sel = a, ["cebra", a]

    def _op_cicloruta(self, a, existe):
        """Cruce de bicicletas en los dos sentidos, junto a la cebra."""
        self._datos(a)["crosswalk"]["bike_crossing"] = {} if existe else None
        self.acceso, self.sel = a, ["cebra", a]

    def _op_cicloruta_central(self, a, existe):
        """Cicloruta de doble sentido por el separador: un carril bici por sentido, juntos, con verde a cada lado."""
        dato, b = self._datos(a), opuesto(a)
        partes = {s: self._carriles(a, s) for s in ("in", "out")}
        if existe and not all(partes.values()):
            raise ErrorDeDatos("La cicloruta central necesita carriles de entrada y de salida.")
        central = all(p and p[0]["type"] == BICI for p in partes.values())
        sep = dato["splitter_island"]
        if existe and not central:
            usual = esquema.ANCHO_CICLO_CENTRAL
            verde = round(max(VERDE_CENTRAL, (sep["width_m"] - 2 * usual) / 2 if sep["enabled"] else 0), 2)
            for s, p in partes.items():
                p[0]["gap_m"] = verde
                self._reemplazar_carriles(a, s, [{**esquema.carril("bici", s, ancho=usual), "movements": []}, *p])
            sep["enabled"] = False
        elif not existe and central:
            verde = sum(p[1]["gap_m"] for p in partes.values() if len(p) > 1)
            ancho = sum(p[0]["width_m"] for p in partes.values())
            for s, p in partes.items():
                if len(p) < 2:
                    raise ErrorDeDatos("El acceso debe conservar otro carril en cada sentido.")
                p[1]["gap_m"] = 0
                self._reemplazar_carriles(a, s, p[1:])
            # El espacio queda como separador, y como refugio si la cebra se cruza por mitades.
            self._op_agregar_separador(a, dato["crosswalk"]["split"])
            sep["width_m"] = round(verde + ancho, 2)
            sep["radius_m"] = round(min(sep["width_m"], sep["length_m"]) / 2, 2)
            geo = Geometria(self.inter)  # de la cebra hasta el final del acceso
            x, g = next(x for x in geo.islas if x.acceso == a and not x.seleccion), geo.accesos[a]
            sep["length_m"] = round(g.lejos - (g.esquina + x.estacion - x.largo / 2), 2)
        # Las bicicletas siguen derecho solo si la cicloruta continúa al otro lado del cruce.
        if b in {x["id"] for x in self._cruce["accesses"]}:
            lados = {x: self._carriles(x, "in")[:1] for x in (a, b)}
            sigue = existe and all(c and c[0]["type"] == BICI for c in lados.values()) and all(
                self._carriles(x, "out")[:1] and self._carriles(x, "out")[0]["type"] == BICI for x in (a, b))
            for x, c in lados.items():
                if sigue and not c[0]["movements"]:
                    c[0]["movements"] = [codigo(x, DIRECTO)]
                elif not existe and x == b and c and c[0]["type"] == BICI:
                    c[0]["movements"] = [m for m in c[0]["movements"] if m != codigo(x, DIRECTO)]
        self.acceso, self.sel = a, ["acceso", a]

    def _op_cicloruta_lateral(self, a, lado, existe):
        """Cicloruta de doble sentido junto al andén de la entrada o de la salida. No cambia el cálculo."""
        dato = self._datos(a)
        otras = [x for x in dato["side_paths"] if x["side"] != lado]
        dato["side_paths"] = sorted([*otras, *([{"side": lado}] if existe else [])], key=lambda x: x["side"])
        self.acceso, self.sel = a, ["acceso", a]

    def _op_avenida(self, eje):
        """Avenida que pasa por el centro de la glorieta: "N-S", "O-E"... o nada."""
        self._cruce["roundabout"]["through_axis"] = eje.split("-") if eje else []

    def _op_ancho_total(self, a, sentido, ancho):
        """Reparte el ancho de la calzada entre sus carriles, en proporción al que tienen."""
        carriles = self._carriles(a, sentido)
        factor = ancho / sum(c["width_m"] for c in carriles)
        for c in carriles:
            c["width_m"] = round(c["width_m"] * factor, 3)

    def _op_agregar_separador(self, a, refugio):
        """Abre un espacio entre las dos calzadas y pone ahí el separador, o un refugio en la cebra."""
        dato = self._datos(a)
        if len({c["direction"] for c in dato["lanes"]}) < 2:
            raise ErrorDeDatos("El separador necesita carriles de entrada y de salida. En una vía de "
                               "un solo sentido agregue una isla.")
        s, cebra = dato["splitter_island"], dato["crosswalk"]
        nuevo = not s["enabled"]
        s |= {"enabled": True, "refuge": refugio, "station_m": None, "lateral_m": 0, "angle_deg": 0,
              "median_width_m": None}
        if refugio:
            cebra["enabled"] = True
            s["width_m"] = max(s["width_m"], REFUGIO_USUAL)
            s["length_m"] = max(s["length_m"], cebra["width_m"] + 2)
        if nuevo and not s["radius_m"]:
            s["radius_m"] = round(min(s["width_m"], s["length_m"]) / 2, 2)  # punta redondeada
        self.acceso, self.sel = a, ["separador", a]

    def _op_quitar_separador(self, a):
        self._datos(a)["splitter_island"]["enabled"] = False
        self.sel = ["acceso", a]

    def _op_separador_usual(self, a):
        self._datos(a)["splitter_island"] |= {"station_m": None, "lateral_m": 0, "angle_deg": 0}

    # --- glorieta ----------------------------------------------------------------------------
    def _op_tipo_interseccion(self, tipo):
        """Pasa de cruce a glorieta, o al revés, con los mismos accesos, carriles y volúmenes."""
        self._cruce["type"] = tipo
        for x in self._cruce["accesses"]:
            cebra, sep = x["crosswalk"], x["splitter_island"]
            usual = esquema.RETRANQUEO_GLORIETA
            if tipo == esquema.GLORIETA:
                cebra["offset_m"] = max(cebra["offset_m"], usual)
            elif cebra["offset_m"] == usual:
                cebra["offset_m"] = 2
            sep["station_m"] = None  # el borde del cruce queda en otro sitio
            x |= esquema.RADIOS_USUALES if tipo == esquema.GLORIETA else dict.fromkeys(esquema.RADIOS_USUALES)
        if tipo == esquema.GLORIETA:
            self._cruce["roundabout"] = json.loads(_json(esquema.ANILLO_USUAL))
        self.sel = ["anillo"] if tipo == esquema.GLORIETA else ["acceso", self.acceso]

    def _op_carriles_anillo(self, n):
        carriles = self._cruce["roundabout"]["ring_lanes"]
        n = min(3, max(1, int(n)))
        del carriles[n:]
        while len(carriles) < n:
            carriles.append({**carriles[-1], "index": len(carriles)})

    def _op_dato_glorieta(self, campo, valor):
        """Clase de glorieta, tratamiento ciclista o modelo de capacidad."""
        if campo not in ("kind", "bike_treatment", "capacity_model"):
            raise ErrorDeDatos(f"No existe el dato {campo}.")
        self._cruce["roundabout"][campo] = valor

    def _op_modo_semaforos(self, modo):
        dato = self._cruce["roundabout"]
        dato["signal_mode"] = modo
        if modo == "partial" and not dato["signalized_accesses"]:
            dato["signalized_accesses"] = [x["id"] for x in self._cruce["accesses"]]

    def _op_semaforo_acceso(self, a):
        lista = self._cruce["roundabout"]["signalized_accesses"]
        if a not in lista:
            lista.append(a)
        else:
            lista.remove(a)
            if not lista:
                self._cruce["roundabout"]["signal_mode"] = "yield"

    def _op_quitar_semaforo(self, a):
        """Deja la entrada cediendo el paso. Solo en una glorieta: un cruce se calcula con todos sus semáforos."""
        dato = self._cruce.get("roundabout")
        if dato is None:
            raise ErrorDeDatos("En un cruce todos los accesos llevan semáforo. Se pueden quitar en una glorieta.")
        if dato["signal_mode"] in ("per_access", "per_lane", "crosswalk"):
            dato |= {"signal_mode": "partial", "signalized_accesses": [x["id"] for x in self._cruce["accesses"]]}
        if a in dato["signalized_accesses"]:
            self._op_semaforo_acceso(a)
        self.acceso, self.sel = a, ["acceso", a]

    def _op_poner_semaforo(self, a):
        dato = self._cruce["roundabout"]
        if dato["signal_mode"] == "yield":
            dato["signal_mode"] = "partial"
        if a not in dato["signalized_accesses"]:
            dato["signalized_accesses"].append(a)
        self.acceso, self.sel = a, ["semaforos", a]

    def _op_lateral_semaforo(self, a, j, lateral):
        laterales, n = self._datos(a)["signals"]["lateral_m"], sum(c.movible for c in gr.cabezas(Geometria(self.inter), a))
        self._datos(a)["signals"]["lateral_m"] = nuevos = [*laterales, *[None] * n][:n]
        nuevos[j] = lateral

    def _op_semaforos_usuales(self, a):
        self._datos(a)["signals"] |= {"ahead_m": 0, "lateral_m": []}

    def _op_igualar_distancia(self, a):
        """Lleva a todos los accesos de la glorieta la distancia al anillo que tiene `a`."""
        origen = self._datos(a)
        for x in self._cruce["accesses"]:
            if x["crosswalk"]["enabled"] == origen["crosswalk"]["enabled"]:
                parte = "crosswalk" if x["crosswalk"]["enabled"] else "stop_line"
                x[parte]["offset_m"] = origen[parte]["offset_m"]

    def _op_cebra(self, a, existe):
        self._datos(a)["crosswalk"]["enabled"] = existe
        self.acceso, self.sel = a, ["cebra" if existe else "acceso", a]

    def _op_agregar_isla(self, x, y, clase, forma="rectangle", acceso=None):
        """Isla en un punto del dibujo, o en la esquina del acceso elegido si no se da el punto.

        Si cae en un acceso, queda asociada a él.
        """
        geo = Geometria(self.inter)
        if x is None:
            g = geo.accesos[self.acceso]
            p = g.punto(g.esquina + 2.5, g.borde_entrada + 2)
        else:
            p = np.array([x, -y])
        if x is not None and not geo.en_la_interseccion(p):
            raise ErrorDeDatos("Ese punto está fuera de la intersección. Elija la calzada de un "
                               "acceso, el centro o una esquina.")
        largo, ancho = {"separator": (8, 0.6), "refuge": (3, 2)}.get(clase, (5, 3))
        usados = {i["id"] for i in self._cruce["islands"]}
        n = next(k for k in range(1, 1000) if f"IS{k}" not in usados)
        isla = {"id": f"IS{n}", "kind": clase, "shape": forma, "length_m": largo, "width_m": ancho}
        if forma == "circle":
            isla["radius_m"] = ancho / 2
        sobre = acceso_en(geo, p)
        self._ubicar(isla, geo, acceso or (sobre and sobre[0]), p)
        self._cruce["islands"].append(isla)
        self.sel = ["isla", len(self._cruce["islands"]) - 1]

    def _ubicar(self, isla: dict, geo: Geometria, a: str | None, p) -> None:
        """Escribe la posición de la isla en los ejes del acceso `a` o, sin acceso, en el plano."""
        for campo in ("x_m", "y_m", "station_m", "lateral_m"):
            isla.pop(campo, None)
        isla["access"] = a
        if a:
            g = geo.accesos[a]
            isla |= {"station_m": round(float(p @ g.u) - g.esquina, 2),
                     "lateral_m": round(float(p @ g.r), 2)}
        else:
            isla |= {"x_m": round(float(p[0]), 2), "y_m": round(float(p[1]), 2)}

    def _op_isla_acceso(self, i, a):
        """Cambia el acceso asociado sin mover la isla de donde está."""
        geo, isla = Geometria(self.inter), self._cruce["islands"][i]
        real, antes = geo.islas[i], isla.get("access")
        giro = isla["angle_deg"] + (esquema.angulo_de(self.inter.accesos[antes].rumbo) if antes else 0)
        self._ubicar(isla, geo, a or None, np.array([real.x, real.y]))
        giro -= esquema.angulo_de(self.inter.accesos[a].rumbo) if a else 0
        isla["angle_deg"] = round((giro + 180) % 360 - 180, 2)

    def _op_isla_forma(self, i, forma):
        """Cambia la forma. A polígono pasa con los vértices que tiene, para editarlos uno a uno."""
        geo, isla = Geometria(self.inter), self._cruce["islands"][i]
        real = geo.islas[i]
        if forma == "polygon":
            vertices = np.round(real.vertices, 2).tolist()
            self._cruce["islands"][i] = {"id": isla["id"], "kind": isla["kind"], "shape": forma,
                                         "vertices": vertices}
            return
        if isla["shape"] == "polygon":
            v = np.array(isla.pop("vertices"))
            centro = (v.min(axis=0) + v.max(axis=0)) / 2
            sobre = acceso_en(geo, centro)
            a = sobre and sobre[0]
            ejes = (geo.accesos[a].u, geo.accesos[a].r) if a else (np.eye(2)[0], np.eye(2)[1])
            isla |= {k: round(max(0.3, float(np.ptp(v @ e))), 2)
                     for k, e in zip(("length_m", "width_m"), ejes)}
            isla |= {"angle_deg": 0, "radius_m": 0}
            self._ubicar(isla, geo, a, centro)
        if forma == "circle":
            isla["radius_m"] = round(max(0.3, min(isla["length_m"], isla["width_m"]) / 2), 2)
        elif isla["shape"] == "circle":
            isla |= {"length_m": 2 * isla["radius_m"], "width_m": 2 * isla["radius_m"], "radius_m": 0}
        isla["shape"] = forma

    def _op_quitar_isla(self, i):
        self._cruce["islands"].pop(i)
        self.sel = ["acceso", self.acceso]

    def _op_agregar_vertice(self, i, k):
        """Parte en dos el lado que sigue al vértice k."""
        v = self._cruce["islands"][i]["vertices"]
        (x0, y0), (x1, y1) = v[k], v[(k + 1) % len(v)]
        v.insert(k + 1, [round((x0 + x1) / 2, 2), round((y0 + y1) / 2, 2)])

    def _op_quitar_vertice(self, i, k):
        v = self._cruce["islands"][i]["vertices"]
        if len(v) <= 3:
            raise ErrorDeDatos("Una isla necesita al menos tres vértices.")
        v.pop(k)

    # --- arrastre ---------------------------------------------------------------------------
    def mover(self, tipo: str, indice: int, x: float, y: float) -> str:
        """Paso de un arrastre: escribe la posición en el JSON. Entra al historial al soltar."""
        p = np.array([x, -y])
        inter = self.inter
        geo = Geometria(inter)
        if geo.anillo:
            # Un arrastre no puede dejar accesos que no quepan alrededor del anillo.
            antes = copy.deepcopy(self.doc)
            try:
                self._arrastrar(tipo, indice, p, inter, geo)
                Geometria(self.inter)
            except ErrorDeDatos:
                self.doc = antes
        else:
            self._arrastrar(tipo, indice, p, inter, geo)
        return self.estado()

    def _arrastrar(self, tipo, indice, p, inter, geo) -> None:
        if tipo == "radio_anillo":
            self.sel = ["anillo"]
            self._cruce["roundabout"]["central_island_radius_m"] = _medida(np.hypot(*p), self.paso, 3, 100)
            return
        if tipo in ("isla", "vertice", *_MEDIDAS_ISLA):
            self._mover_isla(tipo, indice, p, geo)
            return
        if tipo in ("semaforo", "linea"):
            self._mover_linea(tipo, indice, p, geo)
            return
        a = self.acceso
        dato, g = self._datos(a), geo.accesos[a]
        t, d = float(p @ g.u), float(p @ g.r)
        if tipo == "rumbo":
            paso = self.paso_angulo
            angulo = round(math.degrees(math.atan2(p[1], p[0])) / paso) * paso % 360
            try:
                self._validar_angulo(a, angulo)
                dato["angle_deg"] = angulo
            except ErrorDeDatos:
                pass  # sigue en el último ángulo válido
        elif tipo == "largo":
            dato["length_m"] = min(500, max(15, round(t - g.detencion)))
        elif tipo == "salida":
            desvio, ancho = g.salidas[indice]
            factor = 1 if g.carriles else 2
            nuevo = ancho + (-d - (ancho / 2 - desvio)) * factor
            self._carriles(a, "out")[indice]["width_m"] = _medida(nuevo, 0.05, 1, 7)
        elif tipo == "carril":
            desvio, ancho = g.carriles[indice]
            factor = 1 if g.salidas else 2  # calzada centrada: crece a ambos lados
            nuevo = ancho + (d - desvio - ancho / 2) * factor
            self._carriles(a, "in")[indice]["width_m"] = _medida(nuevo, 0.05, 1, 7)
        elif tipo == "largo_cebra":
            centro = sum(g.lado_cebra) / 2
            dato["crosswalk"]["length_m"] = _medida(2 * (d - centro), 0.1, 1, 120)
        elif tipo == "retranqueo" and geo.anillo:
            dato["crosswalk"]["offset_m"] = _medida(t - g.esquina, self.paso, CEBRA_MAS_CERCANA, esquema.LEJOS_CEBRA)
        else:
            mover_control(inter, geo, a, Control(tipo, *p, indice), p)
            acc = inter.accesos[a]
            parte, campo = _DESTINO_JSON[tipo]
            dato[parte][campo] = {"retranqueo": acc.cebra.retranqueo, "cebra": acc.cebra.ancho,
                                  "detencion": acc.distancia_detencion}[tipo]

    def _mover_linea(self, tipo, indice, p, geo) -> None:
        """Mueve la línea de parada. Los semáforos van con ella; cada uno, además, se corre a los lados.

        En una glorieta también va la cebra, que conserva su distancia a la línea: lo que cambia es la
        distancia de todo el conjunto al anillo.
        """
        k, j = divmod(indice - CABEZAS, CABEZAS_POR_ACCESO) if tipo == "semaforo" else (indice - LINEAS, 0)
        a = TODOS_LOS_ACCESOS[k]
        self.acceso, self.sel = a, ["semaforos" if tipo == "semaforo" else "linea", a]
        dato, g, acc = self._datos(a), geo.accesos[a], geo.inter.accesos[a]
        t = float(p @ g.u) - acc.ancho_linea_detencion / 2
        if tipo == "semaforo":
            t += acc.avance_semaforo
            lista = [c for c in gr.cabezas(geo, a) if c.movible]
            d = float(p @ g.r) - g.eje
            if abs(d - lista[j].lateral) >= self.paso / 2:
                laterales = [*acc.laterales_semaforo, *[None] * len(lista)][:len(lista)]
                laterales[j] = _medida(d, self.paso, -60, 60)
                dato["signals"]["lateral_m"] = laterales
        base = g.banda_fin if g.cebra_fin is not None else g.esquina
        if abs(t - g.detencion) < self.paso / 2:
            return
        if geo.anillo and g.cebra_ini is not None:
            nueva = t - (g.detencion - g.banda_ini) - g.esquina
            dato["crosswalk"]["offset_m"] = _medida(nueva, self.paso, CEBRA_MAS_CERCANA, esquema.LEJOS_CEBRA)
        else:
            dato["stop_line"]["offset_m"] = _medida(t - base, min(self.paso, 0.1), 0, 30)

    def _pieza(self) -> int | None:
        """Índice de la isla o el separador elegido, como lo usan sus controladores."""
        if self.sel[0] == "isla":
            return self.sel[1]
        if self.sel[0] == "anillo":
            return ANILLO
        a = self.sel[1]
        if self.sel[0] == "separador" and esquema.tiene_separador(self._datos(a)):
            return SEPARADOR + TODOS_LOS_ACCESOS.index(a)
        return None

    def _mover_isla(self, tipo, indice, p, geo) -> None:
        paso = self.paso
        if tipo == "vertice":
            i, k = divmod(indice, 100)
            self.sel = ["isla", i]
            self._cruce["islands"][i]["vertices"][k] = [_medida(v, paso, -500, 500) for v in p]
            return
        if indice >= SEPARADOR:
            a = TODOS_LOS_ACCESOS[indice - SEPARADOR]
            self.acceso, self.sel = a, ["separador", a]
            dato = self._datos(a)["splitter_island"]
            real = next(i for i in geo.islas[len(self._cruce["islands"]):] if i.acceso == a)
        else:
            self.sel = ["isla", indice]
            dato, real = self._cruce["islands"][indice], geo.islas[indice]
        if dato["shape"] == "polygon":
            if not geo.en_la_interseccion(p):
                return
            dx, dy = (_medida(p[k] - c, paso, -500, 500) for k, c in enumerate((real.x, real.y)))
            dato["vertices"] = [[round(a + dx, 2), round(b + dy, 2)] for a, b in dato["vertices"]]
            return
        g = geo.accesos.get(real.acceso)
        u, v = (g.u, g.r) if g else (np.eye(2)[0], np.eye(2)[1])
        if tipo == "isla":
            if not geo.en_la_interseccion(p):
                return  # sigue en el último lugar válido
            if g:
                dato["station_m"] = _medida(p @ u - g.esquina, paso, -100, 500)
                dato["lateral_m"] = _medida(p @ v - g.eje, paso, -50, 50)
            else:
                dato["x_m"], dato["y_m"] = (_medida(x, paso, -500, 500) for x in p)
            return
        q = p - np.array([real.x, real.y])
        x, y = float(q @ u), float(q @ v)
        if tipo == "giro_isla":
            grados = math.degrees(math.atan2(y, x))
            dato["angle_deg"] = round(grados / self.paso_angulo) * self.paso_angulo
            return
        giro = math.radians(real.rotacion)
        x, y = x * math.cos(giro) + y * math.sin(giro), y * math.cos(giro) - x * math.sin(giro)
        if dato["shape"] == "circle":
            dato["radius_m"] = _medida(math.hypot(x, y), paso, 0.25, 60)
        elif tipo == "largo_isla":
            dato["length_m"] = _medida(2 * abs(x), paso, 0.5, 500)
        else:
            dato["width_m"] = _medida(2 * abs(y), min(paso, 0.1), 0.2, 30)

    # --- resultados -----------------------------------------------------------------------------
    def calcular(self) -> str:
        from ..utils import tablas as t

        firma = self._firma()
        datos = json.loads(super().calcular()) | {"firma": firma}
        if self.resultado:
            res = self.resultado
            datos |= {
                "cruces": t.contar(res, "cruce"), "convergencias": t.contar(res, "convergencia"),
                "divergencias": t.contar(res, "divergencia"), "nota_puntos": t.nota_puntos(res),
                "resumen_puntos": _tabla(t.resumen_puntos(res)),
                "entre_grupos": _tabla(t.puntos_entre_grupos(res), True),
                "rotacionales": _tabla(t.movimientos_rotacionales(res)) if res.geo.anillo else None,
                "nota_matriz": t.nota_matriz(res), "nota_bici": t.NOTA_BICI,
                "puntos": _tabla(t.puntos_conflicto(res)),
                "otros_puntos": _tabla(t.puntos_conflicto(res, ("peatonal", "proximidad"))),
                "por_usuario": _tabla(t.conflictos_por_usuario(res)),
                "demanda": _tabla(t.volumenes(res)),
                "aviso": aviso_compartidos(carriles_compartidos(res.geo, NORMA)),
                "brt": sum(v.total for acc in res.inter.accesos.values() for v in acc.volumenes_brt.values()),
                "distancias": _distancias(res.geo), "peatonal": _peatonal(res),
                "semaforos": _tabla(t.semaforos(res)), "nota_demora": t.nota_demora(res),
                "entrecruzamiento": _tabla(t.entrecruzamiento(res)) if res.geo.anillo else None,
                "nota_secciones": t.NOTA_SECCIONES,
            }
            for p, (_, ev) in zip(datos["planes"], self._planes()):
                p |= {"advierte": sum(h.estado == ADVERTENCIA for h in res.geometria + ev.hallazgos),
                      "por_grupo": _tabla(t.hallazgos_por_grupo(res.geometria + ev.hallazgos)),
                      "perdido": round(ev.plan.tiempo_perdido) if ev.plan.fases else 0,
                      "seguridad": [[f.amarillo, f.todo_rojo] for f in ev.plan.fases],
                      "desglose": _tabla(t.desglose_demora(res, ev)), "por_fase": _tabla(t.demora_por_fase(res, ev)),
                      "ceden": _tabla(t.entradas_cediendo(res, ev)) if any(c.cede for c in res.carriles) else None,
                      "por_movimiento": _tabla(t.demora_por_movimiento(res, ev)),
                      "explicacion": t.explicar_nivel(res, ev), "malo": p["malo"] or ev.nivel == "F"}
        return _json(datos)


class EscenaCompleja(Escena):
    """El dibujo del editor, con sus controladores. Se rehace completo en cada cambio del JSON.

    `pieza` es el índice de la isla o el separador elegido y `libres` el número de islas que no son
    el separador de un acceso. Un controlador con "zona" es la superficie de
    una isla, que también se puede arrastrar.
    """

    def __init__(self, geo, elegido, ver_conflictos, sel, pieza, libres):
        que = sel[0]
        super().__init__(geo, elegido if que not in ("isla", "anillo") else "", ver_conflictos)
        g = geo.accesos[elegido]
        if que == "carril":
            d, w = (g.carriles if sel[2] == "in" else g.salidas)[sel[3]]
            largo = geo.inter.accesos[elegido].carriles[sel[3]].largo if sel[2] == "in" else None
            fin = min(g.lejos, g.detencion + (largo or g.largo))
            self._resaltar(gr.esquinas_rectangulo(g, g.detencion, fin, d - w / 2, d + w / 2))
        elif que == "cebra" and g.cebra_ini is not None:
            ini, fin = gr.extremos_cebra(g, geo.inter.accesos[elegido].cebra)
            self._resaltar(gr.esquinas_rectangulo(g, g.cebra_ini, g.cebra_fin, ini, fin))
        elif que == "linea" and g.carriles:
            self._resaltar(gr.linea_de_detencion(g, geo.inter.accesos[elegido]))
        self.controles = []
        self._zonas_de_semaforos(geo, sel)
        for i, x in enumerate(geo.islas):
            if x.seleccion:  # sale de un carril, de un canal o de la avenida: se cambia en su elemento
                if x.seleccion == list(sel):
                    self._resaltar(x.vertices)
                continue
            if i >= libres and not x.acceso:  # la isla central no se mueve; cambia de radio
                if pieza == ANILLO:
                    self._resaltar(x.vertices)
                self._control("radio_anillo", (x.radio * 0.7071, x.radio * 0.7071),
                              f"Radio de la isla central: {x.radio:.2f} m", ANILLO)
                continue
            k = i if i < libres else SEPARADOR + TODOS_LOS_ACCESOS.index(x.acceso)
            if k == pieza:
                self._resaltar(x.vertices)
            self._control("isla", (x.x, x.y), _donde(x), k)
            self.controles[-1]["zona"] = _al_dibujo(np.array(x.vertices))
            if k == pieza:
                self.controles[-1]["elegida"] = True
                self._controles_de_isla(geo, x, k)
        if geo.avenida:
            r = geo.inter.glorieta.radio_isla
            self._control("radio_anillo", (r * 0.7071, r * 0.7071), f"Radio de la isla central: {r:.2f} m", ANILLO)
        if que in ("acceso", "carril", "cebra"):
            self._controles_de_acceso(geo, elegido)
        self.radio = max([*(min(x.lejos + 6, x.detencion + 36) for x in geo.accesos.values()),
                          *(float(np.abs(n.punto).max()) + 4 for n in geo.nacimientos)])

    def _zonas_de_semaforos(self, geo, sel) -> None:
        """Las líneas de parada y los semáforos se arrastran desde su superficie, sin elegirlos antes."""
        for k, a in enumerate(TODOS_LOS_ACCESOS):
            g = geo.accesos.get(a)
            if g is None or not g.carriles:
                continue
            acc = geo.inter.accesos[a]
            base = "la cebra" if g.cebra_fin is not None else "el borde del cruce"
            ayuda = f"Línea de parada {a} a {acc.distancia_detencion:.2f} m de {base}"
            if geo.anillo and g.cebra_ini is not None:
                ayuda = f"Cebra {a} a {g.cebra_ini - g.esquina:.2f} m del anillo; {ayuda[0].lower()}{ayuda[1:]}"
            medio = (g.carriles[0][0] + g.borde_entrada) / 2
            t = g.detencion + acc.ancho_linea_detencion / 2
            self._control("linea", g.punto(t, medio), ayuda, LINEAS + k)
            if sel != ["linea", a]:
                self.controles[-1]["zona"] = _al_dibujo(_zona_linea(g, acc))
            for j, c in enumerate(c for c in gr.cabezas(geo, a) if c.movible):
                self._control("semaforo", c.punto, f"Semáforo {a}-{j + 1}, a {c.lateral:.2f} m del eje. {ayuda}",
                              CABEZAS + CABEZAS_POR_ACCESO * k + j)
                x, y = c.punto
                self.controles[-1]["zona"] = _al_dibujo(
                    np.array([[x - 1.2, y - 1.2], [x + 1.2, y - 1.2], [x + 1.2, y + 1.2], [x - 1.2, y + 1.2]]))
                if sel == ["semaforos", a]:
                    self.formas.append(["c", round(float(x), 3), round(-float(y), 3), 1.6, "none", "#ffc20e"])

    def _resaltar(self, puntos) -> None:
        puntos = list(puntos)
        self._linea([*puntos, puntos[0]], "#ffc20e", 0.35)

    def _controles_de_isla(self, geo, x, k) -> None:
        if x.forma == "polygon":
            for j, v in enumerate(x.vertices):
                self._control("vertice", v, f"Vértice {j + 1}: {v[0]:.2f}, {v[1]:.2f}", 100 * k + j)
            return
        g = geo.accesos.get(x.acceso)
        u, r = (g.u, g.r) if g else np.eye(2)
        a = math.radians(x.rotacion)
        u, r = u * math.cos(a) + r * math.sin(a), r * math.cos(a) - u * math.sin(a)
        c = np.array([x.x, x.y])
        if x.forma == "circle":
            self._control("ancho_isla", c + r * x.radio, f"Radio: {x.radio:.2f} m", k)
            return
        self._control("largo_isla", c + u * x.largo / 2, f"Longitud: {x.largo:.2f} m", k)
        self._control("ancho_isla", c + r * x.ancho / 2, f"Ancho: {x.ancho:.2f} m", k)
        self._control("giro_isla", c + u * (x.largo / 2 + 2.5), f"Ángulo: {x.rotacion:.0f}°", k)

    def _controles_de_acceso(self, geo, a) -> None:
        g, acc = geo.accesos[a], geo.inter.accesos[a]
        angulo = esquema.angulo_de(acc.rumbo)
        for c in controles_de_acceso(geo, a):
            if c.tipo == "rumbo":
                t = min(max(g.detencion + 12, g.lejos - 6), g.detencion + 30)
                self._control("rumbo", g.punto(t, g.eje), f"Ángulo: {angulo:.0f}°")
            elif c.tipo == "carril":  # escalonados, para que no se tapen en carriles angostos
                d, w = g.carriles[c.indice]
                self._control("carril", g.punto(g.detencion + 9 + 3 * (c.indice % 3), d + w / 2),
                              f"{c.ayuda} ({NOMBRE_TIPO[g.tipos[c.indice]]})", c.indice)
            elif c.tipo == "cebra":
                self._control("cebra", (c.x, c.y) + g.r * g.borde_salida / 4, c.ayuda)
            elif c.tipo == "detencion" and geo.anillo and g.cebra_ini is not None:
                continue  # la línea se arrastra con la cebra, desde su superficie
            elif c.tipo == "retranqueo" and geo.anillo:
                self._control(c.tipo, (c.x, c.y), f"Cebra {a} a {g.cebra_ini - g.esquina:.2f} m del anillo")
            elif c.tipo not in ("salida", "separador"):
                self._control(c.tipo, (c.x, c.y), c.ayuda, c.indice)
        for i, (d, w) in enumerate(g.salidas):
            tipo = NOMBRE_TIPO[g.tipos_salida[i]]
            self._control("salida", g.punto(g.detencion + 9 + 3 * (i % 3), d - w / 2),
                          f"Carril de salida {i + 1} ({tipo}): {w:.2f} m", i)
        self._control("largo", g.punto(g.lejos, g.eje), f"Longitud del acceso: {acc.largo:.0f} m")
        if g.cebra_ini is not None:
            fin = gr.extremos_cebra(g, acc.cebra)[1]
            self._control("largo_cebra", g.punto((g.cebra_ini + g.cebra_fin) / 2, fin),
                          f"Longitud de la cebra: {acc.cebra.longitud or g.longitud_cebra:.1f} m")

    def _control(self, tipo, p, ayuda, indice=0) -> None:
        self.controles.append({"tipo": tipo, "indice": indice, "x": round(float(p[0]), 3),
                               "y": round(-float(p[1]), 3), "ayuda": ayuda})


def _al_dibujo(puntos, dec=2) -> list[list[float]]:
    return [[round(float(x), dec), round(-float(y), dec)] for x, y in puntos]


def _peatonal(res) -> dict:
    """Longitud de cruce (m), verde mínimo y despeje (s) de cada cebra o de cada parte con semáforo propio."""
    salida = {}
    for a, g in res.geo.accesos.items():
        for p in g.partes:
            sola = len(g.partes) == 1
            largo = longitud_cruce(res.geo, a) if sola else sum(largos_de_tramos(res.geo, a, p.codigo))
            salida[a if sola else p.codigo] = [
                round(largo, 1), verde_minimo_peatonal(res.geo, a, p.codigo), despeje_peatonal(res.geo, a, p.codigo)]
    return salida


def _distancias(geo) -> dict:
    """Distancia al anillo de la cebra, la línea de parada y los semáforos de cada acceso de una glorieta."""
    if not geo.anillo:
        return {}
    return {a: {"cebra": None if g.cebra_ini is None else round(g.cebra_ini - g.esquina, 2),
                "linea": round(g.detencion - g.esquina, 2),
                "semaforos": round(g.detencion - g.esquina - geo.inter.accesos[a].avance_semaforo, 2)}
            for a, g in geo.accesos.items()}


def _zona_linea(g, acc) -> np.ndarray:
    """Superficie de la línea de parada, con 0,3 m más a cada lado para poder tomarla."""
    v = gr.linea_de_detencion(g, acc)
    d = v @ g.r
    return gr.esquinas_rectangulo(g, g.detencion - 0.3, g.detencion + acc.ancho_linea_detencion + 0.3, d.min(), d.max())


def medidas(geo: Geometria) -> list[list]:
    """Medidas usuales del dibujo para la regla: [grupo, nombre, punto A, punto B]."""
    lista = []

    def poner(grupo, nombre, p, q):
        lista.append([grupo, nombre, *_al_dibujo([p, q], 4)])

    def isla(grupo, nombre, x):
        v, c, a = np.array(x.vertices), np.array([x.x, x.y]), math.radians(x.rotacion)
        g = geo.accesos.get(x.acceso)
        u, r = (g.u, g.r) if g else np.eye(2)
        u, r = u * math.cos(a) + r * math.sin(a), r * math.cos(a) - u * math.sin(a)
        for que, e in (("longitud", u), ("ancho", r)):
            s = (v - c) @ e
            poner(grupo, f"{nombre}, {que}", c + e * s.min(), c + e * s.max())

    if geo.anillo:
        e = np.array([math.cos(math.pi / 4), math.sin(math.pi / 4)])
        r0 = geo.inter.glorieta.radio_isla
        poner("Glorieta", "Radio de la isla central", 0 * e, r0 * e)
        poner("Glorieta", "Ancho del anillo", r0 * e, geo.anillo.exterior * e)
        for i, (r, c) in enumerate(zip(geo.anillo.radios, geo.inter.glorieta.carriles), 1):
            poner("Glorieta", f"Ancho del carril {i} del anillo", (r - c.ancho / 2) * e, (r + c.ancho / 2) * e)
    separadores = {x.acceso: x for x in geo.islas if x.acceso and x.nombre.startswith("Separador ")}
    for a, g in geo.accesos.items():
        grupo, acc = NOMBRE_ACCESO[a], geo.inter.accesos[a]
        for sentido, carriles in (("entrada", g.carriles), ("salida", g.salidas)):
            for i, (d, w) in enumerate(carriles):
                poner(grupo, f"Ancho del carril de {sentido} {a}{i + 1}", g.punto(g.detencion + 6, d - w / 2),
                      g.punto(g.detencion + 6, d + w / 2))
        if g.cebra_ini is not None:
            ini, fin = gr.extremos_cebra(g, acc.cebra)
            medio = (g.cebra_ini + g.cebra_fin) / 2
            poner(grupo, f"Cebra {a}, longitud de borde a borde", g.punto(medio, ini), g.punto(medio, fin))
            poner(grupo, f"Cebra {a}, ancho", g.punto(g.cebra_ini, fin), g.punto(g.cebra_fin, fin))
            if g.carriles:
                poner(grupo, f"Cebra {a} a línea de parada", g.punto(g.cebra_fin, g.borde_entrada),
                      g.punto(g.detencion, g.borde_entrada))
        if a in separadores:
            isla(grupo, f"Separador {a}", separadores[a])
        puntos = gr.cabezas(geo, a)
        for i, (p, q) in enumerate(zip(puntos, puntos[1:]), 1):
            poner(grupo, f"Entre los semáforos {a}-{i} y {a}-{i + 1}", p.punto, q.punto)
    for x in geo.islas:
        if x.vertices and x.nombre != esquema.ISLA_CENTRAL and separadores.get(x.acceso) is not x:
            isla("Islas", x.nombre, x)
    return lista


def _donde(isla) -> str:
    if not isla.acceso:
        return f"{isla.nombre}: {isla.x:.2f}, {isla.y:.2f}"
    return f"{isla.nombre}: a {isla.estacion:.2f} m del cruce y {isla.lateral:.2f} m del eje"


def _medida(v: float, paso: float, minimo: float, maximo: float) -> float:
    return round(min(maximo, max(minimo, round(float(v) / paso) * paso)), 3)


def _dentro(p, vertices) -> bool:
    dentro = False
    for (x0, y0), (x1, y1) in zip(vertices, [*vertices[1:], vertices[0]]):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < x0 + (p[1] - y0) * (x1 - x0) / (y1 - y0):
            dentro = not dentro
    return dentro
