"""Fase 1B: glorieta semaforizada y divergencias (D)."""

import copy
import io
import json
import random
from collections import Counter
from pathlib import Path

import numpy as np
import openpyxl
import pytest

from hasic.core import esquema
from hasic.core.conflictos import INCOMPATIBLE, PERMITIDO, lugares, puntos_de_conflicto
from hasic.core.geometria import Geometria
from hasic.core.modelo import ErrorDeDatos
from hasic.core.motor import calcular
from hasic.utils import tablas
from hasic.web.sesion_compleja import SesionCompleja

DATOS = Path(__file__).parent.parent / "data/v2"
GLORIETA = (DATOS / "glorieta_semaforizada.json").read_text(encoding="utf-8")
CRUCE = (DATOS / "cruce_brt_bici.json").read_text(encoding="utf-8")
VEHICULARES = ("cruce", "convergencia", "divergencia")


@pytest.fixture
def sesion():
    return SesionCompleja(GLORIETA)


def resultado(doc):
    return calcular(esquema.a_interseccion(esquema.normalizar(copy.deepcopy(doc))))


def anillo(doc):
    return doc["intersections"][0]["roundabout"]


def test_glorieta_simetrica_tiene_los_puntos_conocidos():
    """Dos carriles en el anillo, en las entradas y en las salidas: 8 X, 8 M y 8 D, 24 lugares."""
    puntos = puntos_de_conflicto(Geometria(esquema.a_interseccion(esquema.documento_glorieta())))
    assert [lugares(puntos, t) for t in VEHICULARES] == [8, 8, 8]
    assert Counter(p.tipo for p in puntos) == {
        "cruce": 16, "convergencia": 32, "divergencia": 32, "peatonal": 32}


def test_glorieta_de_un_carril():
    """El caso de los manuales: 4 convergencias y 4 divergencias, sin cruces."""
    doc = esquema.documento_glorieta()
    anillo(doc)["ring_lanes"] = anillo(doc)["ring_lanes"][:1]
    for a in doc["intersections"][0]["accesses"]:
        entrada, _, salida, _ = a["lanes"]
        entrada["movements"] = sorted({m for c in a["lanes"] for m in c["movements"]})
        a["lanes"] = [entrada, salida]
    puntos = puntos_de_conflicto(Geometria(esquema.a_interseccion(esquema.normalizar(doc))))
    assert [lugares(puntos, t) for t in VEHICULARES] == [0, 4, 4]


def test_aceptacion(sesion):
    res = resultado(sesion.doc)
    assert len(res.geo.accesos) == 4 and len(res.geo.anillo.radios) == 2
    assert all(g.carriles and g.salidas for g in res.geo.accesos.values())
    # Una señal por acceso, más la del carril BRT.
    assert [g.nombre for g in res.grupos if not g.peatonal] == [
        "1-5-9(1)", "1 BRT", "2-6-9(2)", "3-7-9(3)", "4-8-9(4)"]
    assert min(tablas.contar(res, t) for t in VEHICULARES) > 0
    ev = res.optimo
    assert not ev.fallas and 60 <= ev.plan.ciclo <= 150 and ev.saturacion < 0.9
    # Todo queda en el núcleo, salvo la divergencia donde nace el carril BRT, que está en su acceso.
    afuera = [p for p in res.puntos if not res.geo.en_nucleo((p.x, p.y))]
    assert [(p.a, p.b, p.en_acceso) for p in afuera] == [("1 BRT", "1", True)]
    assert all(res.geo.en_la_interseccion((p.x, p.y)) for p in res.puntos)

    copia = SesionCompleja(sesion.documento())
    antes, despues = json.loads(sesion.estado()), json.loads(copia.estado())
    assert antes["formas"] == despues["formas"] and antes["inter"] == despues["inter"]
    assert sesion.calcular() == copia.calcular()


def test_las_tres_divergencias_pedidas(sesion):
    puntos = [p for p in resultado(sesion.doc).puntos if p.tipo == "divergencia"]
    salida = [p for p in puntos if not p.en_acceso and p.tray_a.acceso != p.tray_b.acceso]
    derecha = [p for p in puntos if {p.tray_a.clase, p.tray_b.clase} == {"derecha", "directo"}
               and p.tray_a.clave == p.tray_b.clave]
    brt = [p for p in puntos if p.en_acceso]
    assert salida and len(derecha) == 4 and len(brt) == 1
    assert brt[0].usuarios == ("brt", "vehicle")
    tipos = Counter(c["type"] for c in json.loads(sesion.documento())["intersections"][0]["conflicts"])
    assert tipos["D"] == len(puntos)


def test_divergencia_no_exige_fases(sesion):
    res = resultado(sesion.doc)
    m = tablas.matriz_conflictos(res)
    assert m.loc["1-5-9(1)", "1-5-9(1)"] == "D"
    assert not any(d.tipo == "divergencia" for d in res.detalles)


def test_divergencia_en_un_cruce():
    puntos = puntos_de_conflicto(Geometria(esquema.a_interseccion(esquema.leer(CRUCE))))
    d = [p for p in puntos if p.tipo == "divergencia"]
    assert d and all(p.tray_a.clave == p.tray_b.clave for p in d)
    assert any({p.a, p.b} == {"1", "9(1)"} for p in d)


def test_circula_en_sentido_antihorario(sesion):
    for t in Geometria(sesion.inter).trayectorias:
        x = np.unwrap(np.arctan2(*t.en(np.linspace(t.arco.s_ini, t.arco.s_fin, 30)).T[::-1]))
        assert (np.diff(x) > 0).all()
        orden = {"derecha": 1, "directo": 2, "izquierda": 3}[t.clase]
        assert t.arco.giro < 90 * orden + 1


def test_senal_por_carril(sesion):
    por_acceso = resultado(sesion.doc)
    sesion.operar("modo_semaforos", "per_lane")
    res = resultado(sesion.doc)
    vehiculares = [g for g in res.grupos if not g.peatonal]
    assert len(vehiculares) == 9 and len({g.nombre for g in res.grupos}) == len(res.grupos)
    assert all(len(g.carriles) == 1 for g in vehiculares)
    assert res.optimo and not res.optimo.fallas
    assert Counter(p.tipo for p in res.puntos) == Counter(p.tipo for p in por_acceso.puntos)


def test_semaforizacion_parcial(sesion):
    sesion.operar("modo_semaforos", "partial")
    sesion.operar("semaforo_acceso", "O")
    assert anillo(sesion.doc)["signalized_accesses"] == ["N", "S", "E"]
    res = resultado(sesion.doc)
    libres = [i for i, g in enumerate(res.grupos) if not g.semaforo]
    assert [res.grupos[i].nombre for i in libres] == ["3-7-9(3)", "23"]
    assert not (res.conflictos[libres] == INCOMPATIBLE).any()
    assert (res.conflictos[libres[0]] == PERMITIDO).any()
    assert np.isnan(res.entretiempos[libres]).all()
    assert not res.optimo.fallas
    assert not any("3-7-9(3)" in f for f in tablas.planeamiento(res, res.optimo)["Grupos con verde"])
    # La capacidad de la entrada baja con el flujo que circula frente a ella.
    capacidad = {c.acceso: c.saturacion for c in res.carriles}["O"]
    doc = copy.deepcopy(sesion.doc)
    doc["intersections"][0]["accesses"][0]["volumes"]["vehicle"]["1"]["cars"] += 300
    assert {c.acceso: c.saturacion for c in resultado(doc).carriles}["O"] < capacidad
    for a in "NSE"[:2]:
        sesion.operar("semaforo_acceso", a)
    sesion.operar("semaforo_acceso", "E")  # sin el último, toda la glorieta cede el paso
    assert anillo(sesion.doc)["signal_mode"] == "yield"
    sesion.operar("poner_semaforo", "E")
    assert anillo(sesion.doc)["signal_mode"] == "partial"


@pytest.mark.parametrize("semilla", range(12))
def test_geometrias_al_azar(semilla):
    """Todo queda en el núcleo y ningún recorrido pisa la isla central."""
    azar = random.Random(semilla)
    s = SesionCompleja()
    s.nueva("glorieta")
    cruce = s.doc["intersections"][0]
    anillo(s.doc)["central_island_radius_m"] = azar.choice([15, 20, 30])
    s.operar("carriles_anillo", azar.choice([1, 2, 3]))
    for x in cruce["accesses"]:
        x["corner_radius_m"] = azar.choice([0, 6, 12, 25])
        x["angle_deg"] += azar.choice([-15, 0, 15])
        x["crosswalk"] |= {"offset_m": azar.choice([0, 5, 20]), "enabled": azar.random() < 0.8}
        for c in x["lanes"]:
            c["width_m"] = round(azar.uniform(2.8, 4), 2)
    geo = Geometria(s.inter)
    assert not [p for p in puntos_de_conflicto(geo) if not geo.en_nucleo((p.x, p.y))]
    radio = anillo(s.doc)["central_island_radius_m"]
    assert all(np.hypot(*t.puntos.T).min() > radio + 1 for t in geo.trayectorias)
    # Donde hay un cruce, las dos trayectorias pasan por el mismo punto.
    for p in puntos_de_conflicto(geo):
        if p.tipo in ("cruce", "divergencia") and not p.en_acceso:
            assert np.hypot(*(p.tray_a.en(p.sa) - p.tray_b.en(p.sb))) < 0.4


def test_accesos_que_no_caben(sesion):
    with pytest.raises(ErrorDeDatos, match="isla central"):
        sesion.fijar(json.dumps([[["intersections", 0, "roundabout", "central_island_radius_m"], 3]]))
    assert anillo(sesion.doc)["central_island_radius_m"] == 15
    sesion.seleccionar("anillo")
    sesion.mover("radio_anillo", 990, 2, -2)  # al arrastrar queda el último valor válido
    assert anillo(sesion.doc)["central_island_radius_m"] == 15
    sesion.mover("radio_anillo", 990, 12, -16)
    assert anillo(sesion.doc)["central_island_radius_m"] == 20


def test_pasar_de_cruce_a_glorieta():
    s = SesionCompleja(CRUCE)
    antes = copy.deepcopy(s.doc)
    s.operar("tipo_interseccion", "roundabout")
    assert s.sel == ["anillo"] and json.loads(s.bajo(0, 0)) == ["anillo"]
    assert json.loads(s.calcular())["rotacionales"]
    s.operar("tipo_interseccion", "orthogonal")
    assert "roundabout" not in s.doc["intersections"][0]
    assert s.doc["intersections"][0]["accesses"][0]["lanes"] == antes["intersections"][0]["accesses"][0]["lanes"]


def test_carril_que_nace_en_el_acceso(sesion):
    ruta = ["intersections", 0, "accesses", 0, "lanes", 0, "length_m"]
    sesion.fijar(json.dumps([[ruta, 500]]))  # todo el acceso: ya no hay separación
    assert not any(p.en_acceso for p in resultado(sesion.doc).puntos)
    sesion.fijar(json.dumps([[ruta, 40]]))
    nace, = Geometria(sesion.inter).nacimientos
    assert (nace.carril, nace.origen) == (0, 1)


def test_cebra_a_menos_de_20_m_del_anillo(sesion):
    def aviso():
        return [h.estado for h in resultado(sesion.doc).geometria if h.tema == "Cebra en la glorieta"]

    assert aviso() == ["Cumple"] * 4
    sesion.doc["intersections"][0]["accesses"][0]["crosswalk"]["offset_m"] = 5
    assert aviso()[0] == "Advertencia"


def test_exporta(sesion):
    sesion.calcular()
    libro = openpyxl.load_workbook(io.BytesIO(sesion.exportar("xlsx", 0)))
    assert libro["Conflictos X, M y D"]["B2"].value == "X"
    assert "D" in {c.value for c in libro["Conflictos X, M y D"]["B"]}
    assert libro["Movimientos rotacionales"]["B2"].value == "5"
    assert "D" in {c.value for f in libro["Conflictos"].iter_rows() for c in f}
    assert sesion.exportar("pdf", 0)[:4] == b"%PDF"


@pytest.mark.parametrize("dato, texto", [
    ({"signal_mode": "x"}, "signal_mode"), ({"ring_lanes": [{}] * 4}, "ring_lanes"),
    ({"signal_mode": "partial", "signalized_accesses": ["NE"]}, "NE"), ({"otro": 1}, "otro")])
def test_rechaza_datos_invalidos(dato, texto):
    doc = json.loads(GLORIETA)
    anillo(doc).update(dato)
    with pytest.raises(ErrorDeDatos, match=texto):
        esquema.normalizar(doc)
