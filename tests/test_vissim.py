"""Archivo .sig de PTV Vissim: el nuevo y el existente completado (0.9.0). Solo con los ejemplos del repositorio."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from hasic.__main__ import main
from hasic.core import esquema
from hasic.core.conflictos import INCOMPATIBLE
from hasic.core.modelo import ErrorDeDatos, Interseccion
from hasic.core.motor import calcular
from hasic.utils import vissim as v
from hasic.web.sesion_compleja import SesionCompleja

DATOS = Path(__file__).parent.parent / "data"
CASOS = [*(f"v2/{n}" for n in ("cruce_brt_bici", "glorieta_semaforizada", "avenida_por_mitades", "glorieta_cebras",
                               "glorieta_avenida")), "interseccion_tipo"]


def leer(caso):
    texto = (DATOS / f"{caso}.json").read_text(encoding="utf-8")
    return esquema.a_interseccion(esquema.leer(texto)) if "/" in caso else Interseccion.de_dict(json.loads(texto))


@pytest.fixture(scope="module", params=CASOS)
def caso(request):
    res = calcular(leer(request.param))
    planes = [(f"Alternativa {i}", ev) for i, ev in enumerate(res.planes, 1)]
    return res, planes, v.sig_nuevo(res, planes)


@pytest.fixture(scope="module")
def tipo():
    res = calcular(leer("interseccion_tipo"))
    planes = [("Alternativa 1", res.planes[0])]
    return res, planes, v.sig_nuevo(res, planes)


def test_grupos_y_programas(caso):
    res, planes, texto = caso
    sc = v.leer_sig(texto)
    nombres = [s.get("name") for s in sc.find("sgs")]
    assert len(set(nombres)) == len(nombres) == sum(g.semaforo for g in res.grupos)
    assert len(sc.find("progs")) == len(planes)
    assert "\r\n" in texto and "\n" not in texto.replace("\r\n", "")
    for prog, (_, ev) in zip(sc.find("progs"), planes):
        assert float(prog.get("cycletime")) == round(ev.plan.ciclo) * 1000
        verdes = v._verdes(prog)
        for g in v.grupos_nuevos(res):
            (ini, dur), = verdes[g.id]
            if not v.siempre_verde(ev.plan, g.propio):  # el verde que lee Vissim es el del plan
                assert (ini, dur) == tuple(round(x) for x in ev.plan.ventanas[g.propio]), g.nombre


def test_matriz_solo_con_los_incompatibles(caso):
    res, _, texto = caso
    sc = v.leer_sig(texto)
    grupo = {g.id: g.propio for g in v.grupos_nuevos(res)}
    valores = {(grupo[x.get("clearingsg")], grupo[x.get("enteringsg")]): float(x.get("value")) / 1000 for x in sc.iter("intergreen")}
    n = range(len(res.grupos))
    esperados = {(i, j): res.entretiempos[i, j] for i in n for j in n
                 if res.datos.conflictos[i, j] == INCOMPATIBLE and res.entretiempos[i, j] == res.entretiempos[i, j]
                 and res.grupos[i].semaforo and res.grupos[j].semaforo}
    assert valores == esperados and valores


def test_el_propio_archivo_no_tiene_nada_por_revisar(caso):
    res, _, texto = caso
    r = v.revisar(res, v.leer_sig(texto))
    assert r.filas == [] and r.ajenos == [] and r.sueltos == []


def test_plan_elegido_primero():
    res = calcular(leer("interseccion_tipo"))
    planes = [(f"Alternativa {i}", ev) for i, ev in enumerate(res.planes, 1)]
    assert len(planes) > 1
    assert v.leer_sig(v.sig_nuevo(res, planes, 1)).find("progs")[0].get("name") == "HASIC Alternativa 2"


def existente(texto, cambiar=lambda sc: None):
    """Un .sig como los que se reciben: sin matriz y, según `cambiar`, con otros tiempos o grupos."""
    sc = v.leer_sig(texto)
    caja = sc.find("intergreenmatrices")
    caja.clear()
    for p in sc.find("progs"):
        p.set("intergreens", "0")
    cambiar(sc)
    return ET.tostring(sc, encoding="unicode")


def test_completar_conserva_los_programas(tipo):
    res, planes, texto = tipo
    viejo = existente(texto)
    nuevo = v.leer_sig(v.sig_completado(res, viejo, planes))
    antes, despues = v.leer_sig(viejo).find("progs")[0], nuevo.find("progs")[0]
    assert ET.tostring(antes.find("sgs")).split() == ET.tostring(despues.find("sgs")).split()
    assert len(nuevo.find("progs")) == 2  # el suyo y el de HASIC
    matriz = nuevo.find("intergreenmatrices")[0]
    assert {p.get("intergreens") for p in nuevo.find("progs")} == {matriz.get("id")} and len(matriz)
    assert len(matriz) == len(list(v.leer_sig(texto).iter("intergreen")))


def test_revision_encuentra_lo_que_no_alcanza(tipo):
    res, _, texto = tipo

    def acortar(sc):  # el grupo 1 entra 2 s antes
        uno = next(s for s in sc.find("progs")[0].iter("sg") if s.get("sg_id") == "1")
        ciclo = int(sc.find("progs")[0].get("cycletime"))
        verde = uno.find("cmds")[0]
        verde.set("begin", str((int(verde.get("begin")) - 2000) % ciclo))

    filas = v.revisar(res, v.leer_sig(existente(texto, acortar))).filas
    assert filas and {f[2] for f in filas} == {"Entretiempo"}
    assert all(f[4] - f[3] <= 2 for f in filas)


def test_grupos_de_otra_interseccion(tipo):
    res, planes, texto = tipo
    sobra = existente(texto, lambda sc: ET.SubElement(sc.find("sgs"), "sg", {"id": "99", "name": "711"}))
    r = v.revisar(res, v.leer_sig(sobra))
    assert r.ajenos == ["711"]
    assert len(v.leer_sig(v.sig_completado(res, sobra, planes)).find("progs")) == 1  # el plan no cabe uno a uno


@pytest.mark.parametrize("texto", ["hola", "<red/>", "<sc/>"])
def test_archivo_que_no_es_sig(texto):
    with pytest.raises(ErrorDeDatos, match=r"\.sig"):
        v.leer_sig(texto)


def test_sesion():
    s = SesionCompleja((DATOS / "v2/avenida_por_mitades.json").read_text(encoding="utf-8"))
    r = json.loads(s.calcular())
    assert r["sig"] is None and len(r["planes"][0]["vissim"]["filas"]) == len(r["entretiempos"]["columnas"])
    texto = s.exportar_sig(0)
    s.cargar_sig("prueba.sig", texto)
    r = json.loads(s.calcular())["sig"]
    assert r["nombre"] == "prueba.sig" and r["filas"] is None and r["con_plan"]
    assert "intergreenmatrix" in s.exportar_sig(0, True)
    with pytest.raises(ErrorDeDatos):
        s.cargar_sig("otro.sig", "{}")
    assert s.sig[0] == "prueba.sig"  # un archivo malo no reemplaza el abierto
    s.nueva()
    assert json.loads(s.calcular())["sig"] is None


def test_linea_de_comandos(tmp_path):
    ruta = tmp_path / "x.sig"
    assert main(["calcular", str(DATOS / "interseccion_tipo.json"), "--sig", str(ruta)]) == 0
    assert v.leer_sig(ruta.read_bytes().decode()).tag == "sc"
