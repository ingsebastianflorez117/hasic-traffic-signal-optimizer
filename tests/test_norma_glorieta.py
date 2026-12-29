"""Fase 1C: glorietas según el INVIAS, el Manual 2024, el NCHRP 672 y la guía de la UPTC."""

import copy
import io
import json
import math
from pathlib import Path

import numpy as np
import openpyxl
import pytest

from hasic.core import esquema
from hasic.core.desempeno import nivel_de_servicio, partes_demora_cediendo
from hasic.core.glorieta import Seccion, capacidad_cediendo, coeficientes
from hasic.core.modelo import ErrorDeDatos
from hasic.core.motor import calcular
from hasic.utils import tablas
from hasic.web.sesion_compleja import SesionCompleja

EJEMPLO = (Path(__file__).parent.parent / "data/v2/glorieta_semaforizada.json").read_text(encoding="utf-8")


def cruce(doc):
    return doc["intersections"][0]


def resultado(doc):
    return calcular(esquema.a_interseccion(esquema.normalizar(copy.deepcopy(doc))))


def hallazgos(res, tema):
    lista = res.geometria + (res.optimo.hallazgos if res.optimo else [])
    return [h for h in lista if h.tema == tema]


def con_volumenes(doc, autos=200, bicis=0):
    for a in cruce(doc)["accesses"]:
        for c in a["lanes"]:
            for m in c["movements"]:
                a["volumes"]["vehicle"][m] = {"cars": autos, "bicycles": bicis}
    return doc


def con_carriles_bici(doc, bicis=100):
    for a in cruce(doc)["accesses"]:
        mov = sorted({m for c in a["lanes"] for m in c["movements"]})
        a["lanes"] += [esquema.carril("bici", "in", 9, mov), esquema.carril("bici", "out", 9)]
        a["volumes"]["bici"] = {m: {"bicycles": bicis} for m in mov}
    return doc


# --- geometría ----------------------------------------------------------------------------
@pytest.mark.parametrize("basica", [False, True])
def test_la_glorieta_nueva_cumple_la_tabla_del_invias(basica):
    res = resultado(esquema.documento_glorieta(basica))
    de_la_tabla = [h for h in res.geometria if "tabla 6.5" in h.fuente]
    assert len(de_la_tabla) == 2 + 8 + 1 + 4
    assert {h.estado for h in de_la_tabla} == {"Cumple"}
    assert {h.estado for h in hallazgos(res, "Cebra en la glorieta")} == {"Cumple"}


@pytest.mark.parametrize("radio, cumple", [(12.4, False), (12.5, True)])
def test_los_25_m_son_el_diametro_de_la_isleta(radio, cumple):
    doc = esquema.documento_glorieta(True)
    cruce(doc)["roundabout"]["central_island_radius_m"] = radio
    (h,) = hallazgos(resultado(doc), "Isleta central")
    assert h.estado == ("Cumple" if cumple else "No cumple")
    assert ("< mínimo INVIAS (25 m)" in h.detalle) != cumple


def test_incumplimientos_explicitos_y_advertencias_en_una_mini():
    doc = json.loads(EJEMPLO)
    malos = [h.detalle for h in resultado(doc).geometria if "INVIAS" in h.fuente and h.estado == "No cumple"]
    assert "Diámetro del círculo inscrito (46.0 m) < mínimo INVIAS (50 m)." in malos
    assert malos.count("Radio de entrada (12.0 m) < mínimo INVIAS (30 m).") == 4
    assert malos.count("Radio de salida (12.0 m) < mínimo INVIAS (40 m).") == 4
    cruce(doc)["roundabout"]["kind"] = "mini"
    res = resultado(doc)
    assert not [h for h in res.geometria if "INVIAS" in h.fuente and h.estado == "No cumple"]
    assert sum("INVIAS" in h.fuente and h.estado == "Advertencia" for h in res.geometria) == len(malos)


def test_se_diagnostica_el_radio_que_cabe():
    doc = esquema.documento_glorieta()
    for a in cruce(doc)["accesses"]:
        a["exit_radius_m"] = 120
    h = hallazgos(resultado(doc), "Radio de salida")[0]
    assert "Se pidieron 120.0 m y no caben" in h.detalle
    entrada = hallazgos(resultado(doc), "Radio de entrada")[0]
    assert entrada.estado == "No cumple"  # los dos bordillos se reducen en la misma proporción


def test_los_archivos_anteriores_conservan_su_forma():
    """Sin los radios nuevos, las dos curvas usan el de esquina, como en la 0.5.1."""
    geo = resultado(json.loads(EJEMPLO)).geo
    assert {round(c[2], 3) for g in geo.accesos.values() for c in g.curvas} == {12.0}


@pytest.mark.parametrize("retranqueo", [1, 5, 12, 20, 28])
def test_recorridos_con_la_cebra_cerca(retranqueo):
    doc = esquema.documento_glorieta()
    for a in cruce(doc)["accesses"]:
        a["crosswalk"]["offset_m"] = retranqueo
    res = resultado(doc)
    for g in res.geo.accesos.values():
        assert g.cebra_ini - g.esquina == pytest.approx(retranqueo)
    for t in res.geo.trayectorias:
        ga, gb = res.geo.accesos[t.acceso], res.geo.accesos[t.salida]
        assert t.puntos[0] @ ga.u == pytest.approx(ga.detencion)
        assert (np.diff(t.s) > 0).all()
        tramos = np.diff(t.puntos, axis=0) / np.diff(t.s)[:, None]
        assert (np.sum(tramos[1:] * tramos[:-1], axis=1) > 0.8).all()  # sin retrocesos
        assert t.puntos[-1] @ gb.u > gb.detencion
    assert len([p for p in res.puntos if p.tipo == "peatonal"]) == 32
    (norte, *_) = hallazgos(res, "Cebra en la glorieta")
    assert norte.estado == ("Cumple" if retranqueo >= 20 else "Advertencia")
    colas = hallazgos(res, "Bloqueo del anillo por cola")
    assert len(colas) == (4 if retranqueo < 20 else 0)
    for h in colas:
        assert f" {retranqueo // 6} vehículo" in h.detalle
        assert h.estado == "Advertencia" and h.fuente.startswith("Criterio HASIC") and h.grupo == "Operación"


def test_miniglorieta_nueva():
    res = resultado(con_volumenes(esquema.documento_miniglorieta(), 80))
    assert res.optimo.sin_semaforos and not [h for h in res.geometria if h.estado == "No cumple"]
    assert {h.estado for h in res.geometria if "UPTC" in h.fuente} == {"Cumple"}
    assert {h.estado for h in hallazgos(res, "Cebra en la glorieta")} == {"Cumple"}  # 5 m en una mini
    doc = esquema.documento_miniglorieta()
    cruce(doc)["roundabout"]["central_island_radius_m"] = 14
    cruce(doc)["accesses"][0]["speed_kmh"] = 60
    res = resultado(doc)
    assert hallazgos(res, "Círculo inscrito de miniglorieta")[0].estado == "Advertencia"
    assert hallazgos(res, "Velocidad de llegada")[0].estado == "Advertencia"


def test_wardrop():
    s = Seccion("N", "O", 9.0, 36.0, 7.0, 1000)
    assert s.capacidad == pytest.approx(160 * 9 * (1 + 7 / 9) / (1 + 9 / 36))
    res = resultado(con_volumenes(esquema.documento_glorieta(True), 250))
    filas = tablas.entrecruzamiento(res)
    # Circulan la izquierda y el directo del Este y la izquierda del Sur, y entran los tres del Norte.
    assert set(filas["Demanda (veh/h)"]) == {1500}
    assert filas["W/L"].between(0.25, 0.40).all()
    cruce_yield = con_volumenes(esquema.documento_glorieta(True), 600)
    cruce(cruce_yield)["roundabout"]["signal_mode"] = "yield"
    assert {h.estado for h in hallazgos(resultado(cruce_yield), "Capacidad de entrecruzamiento")} == {"No cumple"}


# --- entradas sin semáforo --------------------------------------------------------------------
def test_formulas_del_nchrp_672():
    assert coeficientes("hcm2010", 1, 1, True) == (1130, 0.001)
    assert coeficientes("hcm2010", 3, 3, False) == (1130, 0.00075)
    assert coeficientes("hcm6", 1, 1, True) == (1380, 0.00102)
    assert capacidad_cediendo(500, 1130, 0.001) == pytest.approx(1130 * math.exp(-0.5))
    c, x = 700.0, 0.5
    d = 3600 / c + 225 * (x - 1 + math.sqrt((x - 1) ** 2 + 3600 / c * x / 112.5)) + 5 * x
    assert sum(partes_demora_cediendo(c, x)) == pytest.approx(d)
    assert [nivel_de_servicio(v, 0.5, True) for v in (10, 15, 25, 35, 50, 51)] == list("ABCDEF")
    assert nivel_de_servicio(5, 1.01, True) == "F"


def test_glorieta_sin_semaforos():
    doc = con_volumenes(esquema.documento_glorieta(True), 100)
    g = cruce(doc)["roundabout"]
    g |= {"signal_mode": "yield", "ring_lanes": g["ring_lanes"][:1]}
    res = resultado(doc)
    assert len(res.planes) == 1 and res.optimo.sin_semaforos
    for r in res.optimo.desempeno:
        assert r.carril.flujo == pytest.approx(300) and r.carril.circulante == pytest.approx(300)
        assert r.capacidad == pytest.approx(1130 * math.exp(-0.3))
    g["capacity_model"] = "hcm6"
    assert resultado(doc).optimo.desempeno[0].capacidad == pytest.approx(1380 * math.exp(-0.306))
    assert not any(x.semaforo for x in res.grupos) and tablas.semaforos(res).empty
    assert "Sin semáforos" in tablas.alternativas(res)["Plan"][0]
    assert not hallazgos(res, "Duración del ciclo") and not hallazgos(res, "Poste del semáforo")


def test_equivalencias_del_invias_para_glorietas():
    doc = esquema.documento_glorieta(True)
    cruce(doc)["roundabout"]["signal_mode"] = "yield"
    cruce(doc)["accesses"][0]["volumes"]["vehicle"]["1"] = {
        "cars": 100, "buses": 10, "trucks": 10, "motorcycles": 100, "bicycles": 100}
    norte = resultado(doc).carriles[0]
    assert norte.flujo == pytest.approx(100 + 28 + 28 + 75 + 50)


# --- bicicletas -------------------------------------------------------------------------------
@pytest.mark.parametrize("modo", ["yield", "per_access"])
def test_la_senda_cambia_conflictos_y_capacidad(modo):
    doc = con_carriles_bici(con_volumenes(esquema.documento_glorieta(), 80))
    g = cruce(doc)["roundabout"]
    g["signal_mode"] = modo
    mezcla = resultado(doc)
    g["bike_treatment"] = "segregated"
    senda = resultado(doc)

    def bici(res, tipo):
        return sum("bici" in p.usuarios and p.tipo == tipo for p in res.puntos)

    assert bici(mezcla, "convergencia") > 0 and bici(mezcla, "divergencia") > 0
    assert bici(senda, "convergencia") == bici(senda, "divergencia") == 0 < bici(senda, "cruce")
    for t in senda.geo.trayectorias:
        assert (t.tipo == "bici") == t.senda == (t.arco is None)
        if t.senda:  # nunca entra al anillo
            assert np.hypot(*t.puntos.T).min() > senda.geo.anillo.exterior
    assert {h.estado for h in hallazgos(mezcla, "Bicicletas mezcladas con el tráfico")} == {"Advertencia"}
    assert hallazgos(senda, "Senda ciclista segregada")
    assert not hallazgos(senda, "Isla en la trayectoria")
    assert senda.optimo and not senda.optimo.fallas
    if modo == "yield":
        capacidad = [[r.capacidad for r in x.optimo.desempeno if r.carril.tipo != "bici"] for x in (mezcla, senda)]
        assert all(b > a for a, b in zip(*capacidad))
        assert senda.optimo.demora < mezcla.optimo.demora
    else:  # en la senda se cruza con la cebra: no hay entretiempo de una bicicleta con otro ramal
        assert not any(d.usuario == "bicicleta" and d.tipo == "cruce" for d in senda.detalles)


# --- editor y archivos ------------------------------------------------------------------------
def test_edicion_y_exportacion_sin_semaforos():
    s = SesionCompleja(EJEMPLO)
    s.operar("modo_semaforos", "yield")
    s.operar("dato_glorieta", "bike_treatment", "segregated")
    s.operar("dato_glorieta", "kind", "mini")
    with pytest.raises(ErrorDeDatos):
        s.operar("dato_glorieta", "kind", "otra")
    r = json.loads(s.calcular())
    (p,) = r["planes"]
    assert p["sin_semaforos"] and p["ceden"]["filas"] and r["entrecruzamiento"]["filas"]
    assert "NCHRP 672" in r["nota_demora"] and "0,5·C" not in r["nota_demora"]
    assert s.exportar("pdf", 0)[:4] == b"%PDF"
    hojas = openpyxl.load_workbook(io.BytesIO(s.exportar("xlsx", 0))).sheetnames
    assert {"Entradas que ceden", "Entrecruzamiento", "Conflictos X, M y D"} <= set(hojas)
    assert not {"Planeamiento", "Entretiempos", "Demora por fase"} & set(hojas)
    otra = SesionCompleja(s.documento())
    assert json.loads(otra.calcular()) == r


def test_convertir_un_cruce_en_glorieta():
    s = SesionCompleja()
    s.operar("tipo_interseccion", "roundabout")
    malos = [h for h in resultado(s.doc).geometria if "tabla 6.5" in h.fuente and h.estado != "Cumple"]
    assert {h.tema for h in malos} == {"Relación W/L"}  # sin separadores, el tramo es más largo
    s.operar("tipo_interseccion", "orthogonal")
    assert {a["entry_radius_m"] for a in cruce(s.doc)["accesses"]} == {None}


@pytest.mark.parametrize("campo, valor", [("kind", "otra"), ("bike_treatment", "x"), ("capacity_model", "hcm")])
def test_valores_invalidos(campo, valor):
    doc = esquema.documento_glorieta()
    cruce(doc)["roundabout"][campo] = valor
    with pytest.raises(ErrorDeDatos, match=campo):
        esquema.normalizar(doc)
