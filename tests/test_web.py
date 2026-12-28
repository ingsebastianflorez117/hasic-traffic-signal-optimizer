"""La versión web debe dar lo mismo que la de escritorio."""

import io
import json
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from hasic.core.modelo import ErrorDeDatos, Interseccion, interseccion_nueva
from hasic.core.motor import calcular
from hasic.utils import tablas
from hasic.web import tabla
from hasic.web.sesion import Sesion

DATOS = Path(__file__).parent.parent / "data"
CASOS = sorted(DATOS.glob("*.json"))


@pytest.fixture
def sesion():
    return Sesion((DATOS / "interseccion_tipo.json").read_text(encoding="utf-8"))


def todas(res):
    yield tablas.volumenes(res)
    yield tablas.peatones(res)
    yield tablas.matriz_conflictos(res).reset_index(names="Grupo")
    yield tablas.matriz_entretiempos(res).reset_index(names="Grupo")
    yield tablas.detalle_entretiempos(res, todos=True)
    yield tablas.carriles(res)
    yield tablas.alternativas(res)
    yield tablas.hallazgos(res.geometria)
    yield tablas.hallazgos([])
    for ev in [*res.planes, *([res.existente] if res.existente else [])]:
        yield tablas.planeamiento(res, ev)
        yield tablas.grupos(res, ev)
        yield tablas.desempeno(res, ev)


def textos(df):
    return ([str(c) for c in df.columns], df.empty,
            [[str(v) for v in f] for f in df.itertuples(index=False)])


@pytest.mark.parametrize("caso", [*CASOS, None], ids=lambda c: c.stem if c else "nueva")
def test_tablas_iguales_a_pandas(caso, monkeypatch):
    res = calcular(Interseccion.abrir(caso) if caso else interseccion_nueva())
    con_pandas = [textos(t) for t in todas(res)]
    monkeypatch.setattr(tablas, "pd", tabla)
    assert [textos(t) for t in todas(res)] == con_pandas
    assert pd.DataFrame is not tabla.DataFrame


def test_editar_deshacer_y_guardar(sesion):
    antes = sesion.documento()
    e = json.loads(sesion.fijar(json.dumps([
        [["accesos", "N", "velocidad"], 40], [["parametros", "max_fases"], 4],
        [["accesos", "N", "volumenes", "directo", "livianos"], 321],
    ])))
    assert e["inter"]["accesos"]["N"]["velocidad"] == 40 and e["deshacer"]
    assert e["inter"]["parametros"]["max_fases"] == 4
    assert e["inter"]["accesos"]["N"]["volumenes"]["directo"]["livianos"] == 321
    sesion.historia(-1)
    assert sesion.documento() == antes
    assert Interseccion.de_dict(json.loads(antes)).a_dict() == sesion.inter.a_dict()


def test_volumen_de_un_movimiento_nuevo():
    s = Sesion()
    s.operar("giro", "N", 0, "giro_u")
    s.fijar(json.dumps([[["accesos", "N", "volumenes", "giro_u", "motos"], 12]]))
    assert s.inter.accesos["N"].volumenes["giro_u"].motos == 12


def test_arrastre_entra_una_vez_al_historial(sesion):
    e = json.loads(sesion.estado())
    c = next(c for c in e["controles"] if c["tipo"] == "cebra")
    for d in (0.5, 1, 2):
        sesion.mover("cebra", 0, c["x"], c["y"] - d)
    sesion.soltar()
    assert sesion.inter.accesos["N"].cebra.ancho == pytest.approx(6, abs=0.06)
    sesion.historia(-1)
    assert sesion.inter.accesos["N"].cebra.ancho == 4


def test_operaciones(sesion):
    sesion.operar("quitar_acceso", "S")
    assert [f[0] for f in json.loads(sesion.estado())["faltan"]] == ["S"]
    sesion.operar("agregar_acceso", "S")
    assert sesion.acceso == "S"
    sesion.operar("agregar_carril", "S")
    sesion.operar("salidas", "S", 2)
    sesion.operar("agregar_isla", 10.0, -12.0, "triangular")
    assert (sesion.inter.islas[-1].x, sesion.inter.islas[-1].y) == (10, 12)
    n = len(sesion.inter.plan_existente)
    sesion.operar("agregar_fase")
    sesion.operar("quitar_fase", n)
    assert len(sesion.inter.plan_existente) == n
    assert json.loads(sesion.bajo(300, 400)) is None


@pytest.mark.parametrize("texto", ["", "[]", "{", '{"accesos": {}}', '{"raro": 1}'])
def test_archivo_invalido_no_cambia_el_documento(sesion, texto):
    antes = sesion.documento()
    with pytest.raises(ErrorDeDatos):
        sesion.abrir(texto)
    assert sesion.documento() == antes


def test_calcular_y_exportar(sesion):
    r = json.loads(sesion.calcular())
    assert r["planes"][0]["nombre"] == "Alternativa 1 (recomendado)"
    assert r["planes"][-1]["nombre"] == "Plan existente"
    assert sesion.figura("tiempos", 0).startswith(b"\x89PNG")
    assert sesion.exportar("pdf", 0).startswith(b"%PDF")
    libro = openpyxl.load_workbook(io.BytesIO(sesion.exportar("xlsx", 0)))
    assert "Planeamiento" in libro.sheetnames


def test_error_de_datos_se_informa(sesion):
    sesion.fijar(json.dumps([[["accesos", "N", "rumbo"], 80]]))
    assert "30 grados" in json.loads(sesion.calcular())["error"]
