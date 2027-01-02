"""Documento abierto en el navegador: edición, historial, cálculo y exportación.

La página llama estos métodos y recibe JSON. No hay cálculo en JavaScript.
"""

from __future__ import annotations

import io
import json
import math
from dataclasses import is_dataclass

import numpy as np

from .. import __version__
from ..core.codificacion import ACCESOS, NOMBRE_ACCESO, codigo, destino
from ..core.geometria import Geometria
from ..core.modelo import ErrorDeDatos, FaseManual, Interseccion, Isla, Volumen, interseccion_nueva
from ..core.motor import Resultado, calcular
from ..gui import edicion
from ..gui.controles import Control, acceso_en, mover_control
from .escena import Escena

MAX_HISTORIA = 100


class Sesion:
    sig = ("", "")  # nombre y texto del .sig de Vissim que se revisa. No se guarda en el documento.

    def __init__(self, texto: str | None = None):
        self.inter = _leer(texto) if texto else interseccion_nueva()
        self.acceso = next(iter(self.inter.accesos), "")
        self.ver_conflictos = False
        self.resultado: Resultado | None = None
        self._historia = [self.inter.a_dict()]
        self._pos = 0

    # --- estado ----------------------------------------------------------------------
    def estado(self) -> str:
        inter = self.inter
        if self.acceso not in inter.accesos:
            self.acceso = next(iter(inter.accesos))
        geo = Geometria(inter)
        escena = Escena(geo, self.acceso, self.ver_conflictos)
        return _json({
            "version": __version__,
            "inter": inter.a_dict(completo=True),
            "acceso": self.acceso,
            "accesos": [[a, NOMBRE_ACCESO[a]] for a in inter.accesos],
            "faltan": [[a, NOMBRE_ACCESO[a]] for a in ACCESOS if a not in inter.accesos],
            "giros": {a: [[g, edicion.rotulo_giro(a, g)] for g in edicion.giros_posibles(inter, a)]
                      for a in inter.accesos},
            "movimientos": [[a, g, f"{codigo(a, g)}  {a}→{destino(a, g)}"]
                            for a, g in inter.movimientos()],
            "cebras": {a: round(g.longitud_cebra, 2) for a, g in geo.accesos.items()},
            "formas": escena.formas, "controles": escena.controles, "radio": escena.radio,
            "deshacer": self._pos > 0, "rehacer": self._pos < len(self._historia) - 1,
        })

    def documento(self) -> str:
        """El mismo archivo .json que guarda la versión de escritorio."""
        return json.dumps(self.inter.a_dict(), ensure_ascii=False, indent=2) + "\n"

    def _confirmar(self) -> str:
        actual = self.inter.a_dict()
        if actual != self._historia[self._pos]:
            self._historia = [*self._historia[: self._pos + 1], actual][-MAX_HISTORIA:]
            self._pos = len(self._historia) - 1
        return self.estado()

    def historia(self, paso: int) -> str:
        if 0 <= self._pos + paso < len(self._historia):
            self._pos += paso
            self.inter = Interseccion.de_dict(self._historia[self._pos])
        return self.estado()

    # --- edición ---------------------------------------------------------------------
    def abrir(self, texto: str) -> str:
        """Reemplaza el documento. Deshacer recupera el anterior."""
        self.inter = _leer(texto)
        self.acceso = next(iter(self.inter.accesos))
        self.sig = ("", "")
        return self._confirmar()

    def nueva(self) -> str:
        self.inter = interseccion_nueva()
        self.acceso = next(iter(self.inter.accesos))
        self.sig = ("", "")
        return self._confirmar()

    def seleccionar(self, a: str) -> str:
        self.acceso = a
        return self.estado()

    def conflictos(self, ver: bool) -> str:
        self.ver_conflictos = ver
        return self.estado()

    def fijar(self, cambios: str) -> str:
        """Escribe varios valores: [[ruta, valor], ...], p. ej. [["accesos","N","velocidad"], 40]."""
        for ruta, valor in json.loads(cambios):
            self._fijar(ruta, valor)
        return self._confirmar()

    def _fijar(self, ruta, valor) -> None:
        objeto = self.inter
        for i, clave in enumerate(ruta[:-1]):
            if isinstance(objeto, dict):
                if clave not in objeto and ruta[i - 1] == "volumenes":
                    objeto[clave] = Volumen()
                objeto = objeto[clave]
            else:
                objeto = objeto[clave] if isinstance(objeto, list) else getattr(objeto, clave)
        campo = ruta[-1]
        if not is_dataclass(objeto) or not hasattr(objeto, campo):
            raise ErrorDeDatos(f"No existe el dato {campo}.")
        previo = getattr(objeto, campo)
        if isinstance(valor, (int, float)) and not isinstance(valor, bool):
            if not math.isfinite(valor):
                raise ErrorDeDatos("El valor no es un número válido.")
            valor = int(valor) if type(previo) is int else float(valor)
        setattr(objeto, campo, valor)

    def operar(self, nombre: str, *args) -> str:
        """Operaciones que cambian la estructura de la intersección."""
        getattr(self, f"_op_{nombre}")(*args)
        return self._confirmar()

    def _op_agregar_carril(self, a):
        if not edicion.agregar_carril(self.inter, a):
            raise ErrorDeDatos("Ningún otro acceso tiene carriles de salida.")

    def _op_quitar_carril(self, a):
        edicion.quitar_carril(self.inter, a)

    def _op_salidas(self, a, n):
        edicion.cambiar_salidas(self.inter, a, n)

    def _op_giro(self, a, i, g):
        edicion.alternar_giro(self.inter, a, i, g)

    def _op_quitar_acceso(self, a):
        if len(self.inter.accesos) <= 2:
            raise ErrorDeDatos("Se necesitan al menos dos accesos.")
        edicion.quitar_acceso(self.inter, a)

    def _op_agregar_acceso(self, a):
        antes = self.inter.a_dict()
        edicion.agregar_acceso(self.inter, a)
        try:
            self.inter.validar()
        except ErrorDeDatos as e:
            if "30 grados" in str(e):
                self.inter = Interseccion.de_dict(antes)
                raise ErrorDeDatos("No hay espacio: gire antes otro acceso.") from e
        self.acceso = a

    def _op_agregar_isla(self, x, y, forma):
        isla = Isla(round(x, 1), round(-y, 1))
        if forma == "triangular":
            isla.largo, isla.forma = 4.0, forma
            isla.ancho = 4.0
        self.inter.islas.append(isla)

    def _op_quitar_isla(self, i):
        self.inter.islas.pop(i)

    def _op_agregar_fase(self):
        a, g = self.inter.movimientos()[0]
        giros = next(c.giros for c in self.inter.accesos[a].carriles if g in c.giros)
        self.inter.plan_existente.append(FaseManual([codigo(a, x) for x in giros]))

    def _op_quitar_fase(self, i):
        self.inter.plan_existente.pop(i)

    # --- dibujo ----------------------------------------------------------------------
    def bajo(self, x: float, y: float) -> str:
        """Acceso y carril bajo un punto del dibujo."""
        return _json(acceso_en(Geometria(self.inter), np.array([x, -y])))

    def mover(self, tipo: str, indice: int, x: float, y: float) -> str:
        """Paso de un arrastre. No entra al historial hasta llamar a soltar."""
        control = Control(tipo, x, -y, indice)
        mover_control(self.inter, Geometria(self.inter), self.acceso, control, np.array([x, -y]))
        return self.estado()

    def soltar(self) -> str:
        return self._confirmar()

    # --- resultados ------------------------------------------------------------------
    def calcular(self) -> str:
        from ..utils import tablas as t

        self.resultado = None
        try:
            res = self.resultado = calcular(Interseccion.de_dict(self.inter.a_dict()))
        except ErrorDeDatos as e:
            return _json({"error": str(e), "planes": []})
        orden = {"No cumple": 0, "Advertencia": 1, "Cumple": 2}

        def hallazgos(ev):
            lista = res.geometria + (ev.hallazgos if ev else [])
            return _tabla(t.hallazgos(sorted(lista, key=lambda h: orden[h.estado])))

        planes = [{
            "nombre": nombre, "ciclo": round(ev.plan.ciclo), "fases": len(ev.plan.fases),
            "sin_semaforos": ev.sin_semaforos,
            "saturacion": f"{ev.saturacion:.2f}", "demora": f"{ev.demora:.0f}", "nivel": ev.nivel,
            "incumple": sum(h.estado == "No cumple" for h in res.geometria + ev.hallazgos),
            "malo": bool(ev.fallas or ev.saturacion > 1),
            "hallazgos": hallazgos(ev),
            "planeamiento": _tabla(t.planeamiento(res, ev)), "grupos": _tabla(t.grupos(res, ev)),
            "desempeno": _tabla(t.desempeno(res, ev)),
            "contraste": [[s.titulo, s.nota, _tabla(s.tabla)] for s in t.contraste(res, ev)],
            "vissim": _tabla(t.vissim_grupos(res, ev)) if ev.plan.fases else None,
        } for nombre, ev in self._planes()]
        return _json({
            "error": "", "aviso": res.error_existente, "planes": planes,
            "hallazgos": hallazgos(None),
            "conflictos": _tabla(t.matriz_conflictos(res), True),
            "entretiempos": _tabla(t.matriz_entretiempos(res), True),
            "detalle": _tabla(t.detalle_entretiempos(res)),
            "carriles": _tabla(t.carriles(res)), "alternativas": _tabla(t.alternativas(res)),
            "sig": self._revision(),
        })

    def _planes(self):
        from ..utils.tablas import NOMBRE_SIN_SEMAFOROS

        res = self.resultado
        if res.optimo and res.optimo.sin_semaforos:
            return [(NOMBRE_SIN_SEMAFOROS, res.optimo)]
        lista = [(f"Alternativa {i}" + (" (recomendado)" if i == 1 else ""), ev)
                 for i, ev in enumerate(res.planes, 1)]
        return lista + ([("Plan existente", res.existente)] if res.existente else [])

    def _plan(self, i: int):
        planes = self._planes()
        return planes[i][1] if 0 <= i < len(planes) else None

    def figura(self, nombre: str, plan: int) -> bytes:
        from ..utils import graficos as gr

        res = self.resultado
        if nombre == "planta":
            fig = gr.figura_planta(res.geo, res.puntos)
        else:
            fig = {"fases": gr.figura_fases, "tiempos": gr.figura_tiempos}[nombre](
                res, self._plan(plan))
        memoria = io.BytesIO()
        fig.savefig(memoria, format="png", dpi=180)
        return memoria.getvalue()

    def cargar_sig(self, nombre: str = "", texto: str = "") -> None:
        """Recibe un .sig existente para revisarlo y completarlo. Sin argumentos, lo quita."""
        from ..utils.vissim import leer_sig

        if texto:
            leer_sig(texto)
        self.sig = (nombre, texto)

    def _revision(self) -> dict | None:
        from ..utils import tablas as t
        from ..utils import vissim as v

        nombre, texto = self.sig
        if not texto:
            return None
        res = self.resultado
        revision = v.revisar(res, v.leer_sig(texto))
        parejas, filas = t.vissim_revision(res, revision)
        return {
            "nombre": nombre, "parejas": _tabla(parejas), "filas": _tabla(filas) if revision.filas else None,
            "ajenos": revision.ajenos, "sueltos": [res.grupos[i].nombre for i in revision.sueltos],
            "con_pareja": any(g.grupos for g in revision.grupos),
            "con_plan": v.admite_plan(revision.grupos, revision.sueltos),
        }

    def exportar_sig(self, plan: int, completar: bool = False) -> str:
        """El .sig nuevo o, si `completar`, el existente con la matriz de HASIC."""
        from ..utils.vissim import sig_completado, sig_nuevo

        planes = self._planes()
        if completar:
            return sig_completado(self.resultado, self.sig[1], planes, plan)
        return sig_nuevo(self.resultado, planes, plan)

    def exportar(self, tipo: str, plan: int) -> bytes:
        ruta = f"/tmp/informe.{tipo}"
        if tipo == "planeamiento":
            from ..utils.planeamiento import exportar_planeamiento as exportar
        elif tipo == "pdf":
            from ..utils.pdf import exportar_pdf as exportar
        else:
            from ..utils.excel import exportar_excel as exportar
        exportar(self.resultado, ruta, self._plan(plan))
        with open(ruta, "rb") as f:
            return f.read()


def _leer(texto: str) -> Interseccion:
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as e:
        raise ErrorDeDatos(f"El archivo no es un JSON válido: {e}") from e
    if not isinstance(datos, dict):
        raise ErrorDeDatos("El archivo no tiene el formato de HASIC.")
    inter = Interseccion.de_dict(datos)
    inter.validar()
    return inter


def _tabla(df, indice: bool = False) -> dict:
    return {
        "columnas": [str(c) for c in df.columns],
        "filas": [[str(v) for v in f] for f in df.itertuples(index=False)],
        "indice": [str(i) for i in df.index] if indice else None,
    }


def _json(datos) -> str:
    return json.dumps(datos, ensure_ascii=False)
