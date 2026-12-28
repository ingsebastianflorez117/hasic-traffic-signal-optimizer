"""Sesión del editor geométrico: el documento es el JSON 2.0 de core/esquema.py.

Toda edición, incluido arrastrar un vértice, escribe en el JSON. El dibujo (escena), los avisos y el
cálculo se obtienen después a partir de él.
"""

from __future__ import annotations

import copy
import json
import math
from dataclasses import asdict

import numpy as np

from .. import __version__
from ..core import esquema
from ..core.codificacion import (
    ACCESOS,
    DERECHA,
    DIRECTO,
    GIROS,
    IZQUIERDA,
    MIXTO,
    NOMBRE_ACCESO,
    NOMBRE_GIRO,
    NOMBRE_TIPO,
    RUMBO_ESTANDAR,
    TIPOS_CARRIL,
    codigo,
    codigo_flujo,
    destino,
)
from ..core.conflictos import puntos_de_conflicto
from ..core.demanda import asignar_demanda
from ..core.geometria import Geometria
from ..core.modelo import ErrorDeDatos, Interseccion
from ..gui.controles import Control, acceso_en, controles_de_acceso, mover_control
from ..utils import planta as gr
from .escena import Escena
from .sesion import MAX_HISTORIA, Sesion, _json, _tabla

SEPARACION_MINIMA = 30  # grados entre accesos vecinos
PASO_ANGULO = 15
_DESTINO_JSON = {  # controlador del dibujo -> campo del JSON que escribe
    "separador": ("splitter_island", "width_m"), "retranqueo": ("crosswalk", "offset_m"),
    "cebra": ("crosswalk", "width_m"), "detencion": ("stop_line", "offset_m"),
}


class SesionCompleja(Sesion):
    def __init__(self, texto: str | None = None):
        self.doc = esquema.leer(texto) if texto else esquema.documento_nuevo()
        self.acceso = self._cruce["accesses"][0]["id"]
        self.isla: int | None = None
        self.carril: list | None = None  # [sentido, índice] resaltado en el dibujo
        self.ver_conflictos = False
        self.ajustar = True  # ángulos a múltiplos de 15°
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

    def estado(self) -> str:
        cruce, inter = self._cruce, self.inter
        if self.acceso not in inter.accesos:
            self.acceso, self.carril = next(iter(inter.accesos)), None
        if self.isla is not None and self.isla >= len(cruce["islands"]):
            self.isla = None
        geo = Geometria(inter)
        escena = EscenaCompleja(geo, self.acceso, self.ver_conflictos, self.isla, self.carril)
        return _json({
            "version": __version__, "inter": self.doc, "acceso": self.acceso, "isla": self.isla,
            "carril": self.carril, "indice": self._cruce["accesses"].index(self._datos(self.acceso)),
            "accesos": [[a, f"{NOMBRE_ACCESO[a]} ({a})"] for a in inter.accesos],
            "faltan": [[a, NOMBRE_ACCESO[a]] for a in ACCESOS if a not in inter.accesos],
            "giros": {a: [[codigo(a, g), f"{codigo(a, g)}  {NOMBRE_GIRO[g]} hacia {destino(a, g)}"]
                          for g in GIROS if self._tiene_salida(a, g)] for a in inter.accesos},
            "demanda": self._filas_demanda(),
            "cebras": {a: round(g.longitud_cebra, 2) for a, g in geo.accesos.items()},
            "anchos": {a: {s: round(sum(c["width_m"] for c in self._carriles(a, s)), 3)
                           for s in ("in", "out")} for a in inter.accesos},
            "parametros": asdict(inter.parametros), "ajustar": self.ajustar,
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
                for g in GIROS:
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
        self._reiniciar_seleccion()
        return self._confirmar()

    def nueva(self) -> str:
        self.doc = esquema.documento_nuevo()
        self._reiniciar_seleccion()
        return self._confirmar()

    def _reiniciar_seleccion(self) -> None:
        self.acceso, self.isla, self.carril = self._cruce["accesses"][0]["id"], None, None

    # --- selección ------------------------------------------------------------------------
    def seleccionar(self, que: str, sentido: str | None = None, indice: int | None = None) -> str:
        """`que` es el id de un acceso o "isla:<índice>"."""
        if que.startswith("isla:"):
            self.isla, self.carril = int(que[5:]), None
        else:
            self.acceso, self.isla = que, None
            self.carril = [sentido, indice] if sentido else None
        return self.estado()

    def ajuste(self, activo: bool) -> str:
        self.ajustar = activo
        return self.estado()

    def bajo(self, x: float, y: float) -> str:
        """Lo que hay bajo un punto: ["isla:0"], ["N", "in", 1], ["N"] o null."""
        inter, p = self.inter, np.array([x, -y])
        for i in reversed(range(len(inter.islas))):
            if _dentro(p, inter.islas[i].vertices):
                return _json([f"isla:{i}"])
        geo = Geometria(inter)
        donde = acceso_en(geo, p)
        if donde is None:
            return _json(None)
        g = geo.accesos[donde[0]]
        d = float(p @ g.r)
        for sentido, carriles in (("in", g.carriles), ("out", g.salidas)):
            for i, (desvio, ancho) in enumerate(carriles):
                if abs(d - desvio) <= ancho / 2:
                    return _json([donde[0], sentido, i])
        return _json([donde[0]])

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

    def _validar_angulo(self, a: str, angulo: float) -> None:
        otros = {x["id"]: x["angle_deg"] for x in self._cruce["accesses"] if x["id"] != a}
        for b, ang in otros.items():
            if abs((angulo - ang + 180) % 360 - 180) < SEPARACION_MINIMA:
                raise ErrorDeDatos(f"Debe haber al menos {SEPARACION_MINIMA}° hasta el acceso {b}.")
        if not esquema.orden_valido({**otros, a: angulo}):
            raise ErrorDeDatos("El acceso no puede pasar al otro lado de un vecino, porque "
                               "cambiarían los códigos de los giros.")

    def _op_agregar_acceso(self, angulo):
        """Agrega el acceso que falta y que mejor corresponde al ángulo."""
        presentes = {x["id"] for x in self._cruce["accesses"]}
        faltan = [a for a in ACCESOS if a not in presentes]
        if not faltan:
            raise ErrorDeDatos("La intersección ya tiene cuatro accesos, el máximo de los códigos "
                               "de movimiento 1 a 10.")

        def lejania(a):
            return abs((esquema.angulo_de(RUMBO_ESTANDAR[a]) - angulo + 180) % 360 - 180)

        error = None
        for a in sorted(faltan, key=lejania):
            try:
                self._validar_angulo(a, angulo)
            except ErrorDeDatos as e:
                error = error or e
                continue
            self._cruce["accesses"].append(esquema.acceso_nuevo(a, angulo % 360))
            self._cruce["accesses"].sort(key=lambda x: ACCESOS.index(x["id"]))
            self._conectar(a)
            self.acceso, self.isla, self.carril = a, None, None
            return
        raise error

    def _conectar(self, nuevo: str) -> None:
        """Ajusta los movimientos de los carriles mixtos al acceso que se acaba de agregar."""
        propios = self._carriles(nuevo, "in")[0]
        propios["movements"] = [m for m in propios["movements"]
                                if any(codigo(nuevo, g) == m and self._tiene_salida(nuevo, g)
                                       for g in GIROS)]
        for x in self._cruce["accesses"]:
            giro = esquema.movimiento_hacia(x["id"], nuevo)
            mixtos = [c for c in self._carriles(x["id"], "in") if c["type"] == MIXTO]
            if x["id"] == nuevo or not mixtos:
                continue
            for c in {IZQUIERDA: mixtos[:1], DERECHA: mixtos[-1:]}.get(giro, mixtos):
                c["movements"].append(codigo(x["id"], giro))

    def _op_quitar_acceso(self, a):
        if len(self._cruce["accesses"]) <= 1:
            raise ErrorDeDatos("Debe quedar al menos un acceso.")
        self._cruce["accesses"].remove(self._datos(a))
        for x in self._cruce["accesses"]:
            sobra = codigo(x["id"], esquema.movimiento_hacia(x["id"], a))
            for c in x["lanes"]:
                c["movements"] = [m for m in c["movements"] if m != sobra]

    def _op_agregar_carril(self, a, sentido, tipo):
        """El BRT entra junto al separador, la bicicleta junto al andén y el mixto entre los dos."""
        carriles = self._carriles(a, sentido)
        orden = {"brt": 0, MIXTO: 1, "bici": 2}
        pos = sum(orden[c["type"]] <= orden[tipo] for c in carriles)
        movimientos = []
        if sentido == "in":
            posibles = [g for g in (DIRECTO, IZQUIERDA, DERECHA) if self._tiene_salida(a, g)]
            movimientos = [codigo(a, g) for g in posibles[:1]]
        carriles.insert(pos, esquema.carril(tipo, sentido, movimientos=movimientos))
        self._reemplazar_carriles(a, sentido, carriles)
        self.isla, self.acceso, self.carril = None, a, [sentido, pos]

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
        self.carril = None

    def _op_mover_carril(self, a, sentido, i, paso):
        carriles = self._carriles(a, sentido)
        j = i + paso
        if 0 <= j < len(carriles):
            carriles[i], carriles[j] = carriles[j], carriles[i]
            self._reemplazar_carriles(a, sentido, carriles)
            self.carril = [sentido, j]

    def _op_tipo_carril(self, a, sentido, i, tipo):
        """Cambia el tipo. El ancho solo cambia si aún era el usual del tipo anterior."""
        c = self._carriles(a, sentido)[i]
        if c["width_m"] == esquema.ANCHO_USUAL[c["type"]]:
            c["width_m"] = esquema.ANCHO_USUAL[tipo]
        c["type"] = tipo

    def _op_sentido_carril(self, a, sentido, i):
        """Invierte el sentido; queda junto al separador, en el otro lado."""
        nuevo = "out" if sentido == "in" else "in"
        carriles = self._carriles(a, sentido)
        c = carriles.pop(i)
        self._reemplazar_carriles(a, sentido, carriles)
        posibles = [g for g in (DIRECTO, IZQUIERDA, DERECHA) if self._tiene_salida(a, g)]
        c |= {"direction": nuevo,
              "movements": [codigo(a, g) for g in posibles[:1]] if nuevo == "in" else []}
        self._reemplazar_carriles(a, nuevo, [c, *self._carriles(a, nuevo)])
        self.carril = [nuevo, 0]

    def _op_movimiento(self, a, i, m):
        movimientos = self._carriles(a, "in")[i]["movements"]
        if m in movimientos:
            movimientos.remove(m)
        else:
            movimientos.append(m)

    def _op_ancho_total(self, a, sentido, ancho):
        """Reparte el ancho de la calzada entre sus carriles, en proporción al que tienen."""
        carriles = self._carriles(a, sentido)
        factor = ancho / sum(c["width_m"] for c in carriles)
        for c in carriles:
            c["width_m"] = round(c["width_m"] * factor, 3)

    def _op_agregar_isla(self, x, y, forma):
        x, y = round(x, 1), round(-y, 1)
        clase, puntos = {
            "rectangular": ("island", [(-2.5, -1.5), (2.5, -1.5), (2.5, 1.5), (-2.5, 1.5)]),
            "triangular": ("island", [(-2, -2), (2, -2), (-2, 2)]),
            "refugio": ("refuge", [(-1.5, -1.5), (1.5, -1.5), (1.5, 1.5), (-1.5, 1.5)]),
            "separador": ("separator", [(-5, -0.3), (5, -0.3), (5, 0.3), (-5, 0.3)]),
        }[forma]
        usados = {i["id"] for i in self._cruce["islands"]}
        n = next(k for k in range(1, 1000) if f"IS{k}" not in usados)
        self._cruce["islands"].append({
            "id": f"IS{n}", "kind": clase,
            "vertices": [[round(x + a, 2), round(y + b, 2)] for a, b in puntos]})
        self.isla = len(self._cruce["islands"]) - 1

    def _op_quitar_isla(self, i):
        self._cruce["islands"].pop(i)
        self.isla = None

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

    def _op_girar_isla(self, i, grados):
        v = np.array(self._cruce["islands"][i]["vertices"], dtype=float)
        c, r = v.mean(axis=0), math.radians(grados)
        giro = np.array([[math.cos(r), math.sin(r)], [-math.sin(r), math.cos(r)]])
        self._cruce["islands"][i]["vertices"] = np.round((v - c) @ giro + c, 2).tolist()

    # --- arrastre ---------------------------------------------------------------------------
    def mover(self, tipo: str, indice: int, x: float, y: float) -> str:
        """Paso de un arrastre: escribe la posición en el JSON. Entra al historial al soltar."""
        p = np.array([x, -y])
        if tipo in ("isla", "vertice"):
            self._mover_isla(tipo, indice, p)
            return self.estado()
        a, inter = self.acceso, self.inter
        dato, geo = self._datos(a), Geometria(inter)
        g = geo.accesos[a]
        t, d = float(p @ g.u), float(p @ g.r)
        if tipo == "rumbo":
            paso = PASO_ANGULO if self.ajustar else 1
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
        else:
            mover_control(inter, geo, a, Control(tipo, x, -y, indice), p)
            acc = inter.accesos[a]
            parte, campo = _DESTINO_JSON[tipo]
            dato[parte][campo] = {
                "separador": max(0.2, acc.separador), "retranqueo": acc.cebra.retranqueo,
                "cebra": acc.cebra.ancho, "detencion": acc.distancia_detencion}[tipo]
        return self.estado()

    def _mover_isla(self, tipo, indice, p) -> None:
        x, y = (_medida(v, 0.25, -200, 200) for v in p)
        if tipo == "vertice":
            self._cruce["islands"][indice // 100]["vertices"][indice % 100] = [x, y]
            return
        vertices = self._cruce["islands"][indice]["vertices"]
        cx, cy = np.mean(vertices, axis=0)
        dx, dy = x - cx, y - cy
        self._cruce["islands"][indice]["vertices"] = [
            [round(a + dx, 2), round(b + dy, 2)] for a, b in vertices]

    # --- resultados -----------------------------------------------------------------------------
    def calcular(self) -> str:
        from ..utils import tablas as t

        datos = json.loads(super().calcular())
        if self.resultado:
            res = self.resultado
            datos |= {
                "cruces": t.contar(res, "cruce"), "convergencias": t.contar(res, "convergencia"),
                "nota_matriz": t.nota_matriz(res), "nota_bici": t.NOTA_BICI,
                "puntos": _tabla(t.puntos_conflicto(res)),
                "otros_puntos": _tabla(t.puntos_conflicto(res, ("peatonal", "proximidad"))),
                "por_usuario": _tabla(t.conflictos_por_usuario(res)),
                "demanda": _tabla(t.volumenes(res)),
            }
        return _json(datos)


class EscenaCompleja(Escena):
    """El dibujo del editor, con sus controladores. Se rehace completo en cada cambio del JSON."""

    def __init__(self, geo, elegido, ver_conflictos, isla, carril):
        super().__init__(geo, elegido if isla is None else "", ver_conflictos)
        g = geo.accesos[elegido]
        if carril and isla is None:
            lista = g.carriles if carril[0] == "in" else g.salidas
            if carril[1] < len(lista):
                d, w = lista[carril[1]]
                zona = gr.esquinas_rectangulo(g, g.detencion, g.lejos, d - w / 2, d + w / 2)
                self._linea([*zona, zona[0]], "#ffc20e", 0.35)
        self.controles = []
        for i, x in enumerate(geo.inter.islas):
            self._control("isla", (x.x, x.y), f"{x.nombre}: arrastre para mover", i)
            if i == isla:
                for k, v in enumerate(x.vertices):
                    self._control("vertice", v, f"Vértice {k + 1}: {v[0]:.2f}, {v[1]:.2f}",
                                  100 * i + k)
        if isla is None:
            self._controles_de_acceso(geo, elegido)
        self.radio = max(min(x.lejos + 6, x.detencion + 36) for x in geo.accesos.values())

    def _controles_de_acceso(self, geo, a) -> None:
        g, acc = geo.accesos[a], geo.inter.accesos[a]
        angulo = esquema.angulo_de(acc.rumbo)
        for c in controles_de_acceso(geo, a):
            if c.tipo == "rumbo":
                t = min(max(g.detencion + 12, g.lejos - 6), g.detencion + 30)
                self._control("rumbo", g.punto(t, 0), f"Ángulo: {angulo:.0f}°")
            elif c.tipo == "carril":  # escalonados, para que no se tapen en carriles angostos
                d, w = g.carriles[c.indice]
                self._control("carril", g.punto(g.detencion + 9 + 3 * (c.indice % 3), d + w / 2),
                              f"{c.ayuda} ({NOMBRE_TIPO[g.tipos[c.indice]]})", c.indice)
            elif c.tipo == "cebra":
                self._control("cebra", (c.x, c.y) + g.r * g.borde_salida / 4, c.ayuda)
            elif c.tipo != "salida" and (c.tipo != "separador" or acc.separador):
                self._control(c.tipo, (c.x, c.y), c.ayuda, c.indice)
        for i, (d, w) in enumerate(g.salidas):
            tipo = NOMBRE_TIPO[g.tipos_salida[i]]
            self._control("salida", g.punto(g.detencion + 9 + 3 * (i % 3), d - w / 2),
                          f"Carril de salida {i + 1} ({tipo}): {w:.2f} m", i)
        self._control("largo", g.punto(g.lejos, 0), f"Longitud del acceso: {acc.largo:.0f} m")
        if g.cebra_ini is not None:
            fin = gr.extremos_cebra(g, acc.cebra)[1]
            self._control("largo_cebra", g.punto((g.cebra_ini + g.cebra_fin) / 2, fin),
                          f"Longitud de la cebra: {acc.cebra.longitud or g.longitud_cebra:.1f} m")

    def _control(self, tipo, p, ayuda, indice=0) -> None:
        self.controles.append({"tipo": tipo, "indice": indice, "x": round(float(p[0]), 3),
                               "y": round(-float(p[1]), 3), "ayuda": ayuda})


def _medida(v: float, paso: float, minimo: float, maximo: float) -> float:
    return round(min(maximo, max(minimo, round(float(v) / paso) * paso)), 3)


def _dentro(p, vertices) -> bool:
    dentro = False
    for (x0, y0), (x1, y1) in zip(vertices, [*vertices[1:], vertices[0]]):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < x0 + (p[1] - y0) * (x1 - x0) / (y1 - y0):
            dentro = not dentro
    return dentro
