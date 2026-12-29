"""Editor geométrico: el JSON 2.0 es la única fuente del dibujo y del cálculo."""

import copy
import io
import json
import random
from collections import Counter
from pathlib import Path

import openpyxl
import pytest

from hasic.core import esquema
from hasic.core.conflictos import INCOMPATIBLE, PERMITIDO, clasificar, puntos_de_conflicto
from hasic.core.geometria import Geometria
from hasic.core.modelo import ErrorDeDatos
from hasic.core.motor import calcular
from hasic.utils import tablas
from hasic.web.sesion_compleja import SesionCompleja

EJEMPLO = (Path(__file__).parent.parent / "data/v2/cruce_brt_bici.json").read_text(encoding="utf-8")
# Fragmento del requisito de la Fase 1A, con un solo acceso y sin carriles de salida.
MINIMO = {
    "project": {"name": "Prueba", "version": "2.0"},
    "intersections": [{
        "id": "I1", "type": "orthogonal", "level": 0,
        "accesses": [{
            "id": "N", "angle_deg": 90,
            "lanes": [
                {"index": 0, "width_m": 3.3, "type": "mixed", "movements": ["1", "5", "9(1)"]},
                {"index": 1, "width_m": 1.5, "type": "bici", "movements": ["1"]}],
            "crosswalk": {"width_m": 1.2, "length_m": 12.0},
            "splitter_island": {"enabled": True, "length_m": 8.0}}],
        "islands": [], "conflicts": []}],
    "connections": [],
}


@pytest.fixture
def doc():
    return esquema.leer(EJEMPLO)


@pytest.fixture
def sesion():
    return SesionCompleja(EJEMPLO)


def puntos(doc):
    geo = Geometria(esquema.a_interseccion(esquema.normalizar(copy.deepcopy(doc))))
    return geo, puntos_de_conflicto(geo)


def cuenta(doc):
    return Counter(p.tipo for p in puntos(doc)[1])


def acceso(doc, a="N"):
    return next(x for x in doc["intersections"][0]["accesses"] if x["id"] == a)


def resumen(sesion):
    r = json.loads(sesion.calcular())
    p = r["planes"][0]
    return r["cruces"], r["convergencias"], p["ciclo"], p


# --- prueba de aceptación ---------------------------------------------------------------
def test_aceptacion(sesion):
    x, m, ciclo, base = resumen(sesion)
    assert (x, m) == (84, 12) and 60 <= ciclo <= 200

    sesion.operar("tipo_carril", "N", "in", 0, "mixed")
    x_mixto, m_mixto, ciclo_mixto, _ = resumen(sesion)
    assert (x_mixto, m_mixto) != (x, m) and ciclo_mixto != ciclo
    sesion.historia(-1)
    assert resumen(sesion)[3] == base

    sesion.operar("girar", "N", 75)
    assert resumen(sesion)[:2] != (x, m)

    copia = SesionCompleja(sesion.documento())
    assert copia.estado() == SesionCompleja(sesion.documento()).estado()
    antes, despues = json.loads(sesion.estado()), json.loads(copia.estado())
    assert antes["formas"] == despues["formas"] and antes["inter"] == despues["inter"]
    assert sesion.calcular() == copia.calcular()
    assert copia.documento() == sesion.documento()


def test_seleccionar_no_cambia_el_json(sesion):
    antes = sesion.documento()
    sesion.seleccionar("carril", "E", "in", 1)
    sesion.fijar(json.dumps([[["intersections", 0, "accesses", 0, "length_m"], 45]]))
    assert sesion.documento() == antes


# --- esquema ------------------------------------------------------------------------------
def test_json_minimo_del_requisito():
    s = SesionCompleja(json.dumps(MINIMO))
    norte = acceso(s.doc)
    assert [(c["direction"], c["type"]) for c in norte["lanes"]] == [
        ("in", "mixed"), ("in", "bici"), ("out", "mixed"), ("out", "bici")]
    assert json.loads(s.estado())["formas"]
    for angulo in (0, 180, 280):
        s.operar("agregar_acceso", angulo)
    assert [x["id"] for x in s.doc["intersections"][0]["accesses"]] == ["N", "S", "O", "E"]
    assert resumen(s)[0] > 0


def test_conserva_lo_de_la_fase_2():
    datos = copy.deepcopy(MINIMO)
    datos["connections"] = [{"from": "I1", "to": "I2", "distance_m": 300}]
    datos["intersections"].append({"id": "I2", "lo que sea": 1})
    datos["intersections"][0]["level"] = -1
    guardado = json.loads(SesionCompleja(json.dumps(datos)).documento())
    assert guardado["connections"] == datos["connections"]
    assert guardado["intersections"][1] == datos["intersections"][1]
    assert guardado["intersections"][0]["level"] == -1


@pytest.mark.parametrize("ruta, valor, mensaje", [
    (("type",), "tram", "type"),
    (("width_m",), "ancho", "número"),
    (("width_m",), 0, "entre"),
    (("movements",), ["2"], "no son de este acceso"),
    (("color",), "rojo", "desconocidos"),
])
def test_rechaza_carriles_invalidos(doc, ruta, valor, mensaje):
    acceso(doc)["lanes"][0][ruta[0]] = valor
    with pytest.raises(ErrorDeDatos, match=mensaje):
        esquema.leer(json.dumps(doc))


def test_rechaza_documentos_invalidos(doc):
    for texto in ("{", "[]", "{}", '{"project": {"version": "3.0"}, "intersections": [{}]}'):
        with pytest.raises(ErrorDeDatos):
            esquema.leer(texto)
    acceso(doc)["angle_deg"], acceso(doc, "E")["angle_deg"] = 0, 90
    with pytest.raises(ErrorDeDatos, match="orden"):
        esquema.normalizar(doc)


def test_un_cambio_invalido_no_altera_el_documento(sesion):
    antes = sesion.documento()
    for cambio in (lambda: sesion.operar("girar", "N", 10),
                   lambda: sesion.fijar(json.dumps(
                       [[["intersections", 0, "accesses", 0, "length_m"], -5]]))):
        with pytest.raises(ErrorDeDatos):
            cambio()
        assert sesion.documento() == antes


# --- reglas de X y M ------------------------------------------------------------------------
def test_los_conflictos_guardados_no_se_leen(doc):
    esperado = json.loads(SesionCompleja(EJEMPLO).documento())["intersections"][0]["conflicts"]
    doc["intersections"][0]["conflicts"] = [{"type": "X", "inventado": True}]
    s = SesionCompleja(json.dumps(doc))
    assert json.loads(s.documento())["intersections"][0]["conflicts"] == esperado
    assert Counter(c["type"] for c in esperado)["X"] == 84
    assert {c[k]["user"] for c in esperado for k in "ab"} == {"vehicle", "brt", "bici", "ped"}


def test_cruce_solo_de_directos():
    """Dos calles de un carril por sentido, sin giros: cuatro cruces y ninguna convergencia."""
    doc = esquema.documento_nuevo()
    for a, m in zip("NSEO", ("1", "2", "4", "3")):
        acceso(doc, a)["lanes"][0]["movements"] = [m]
    assert cuenta(doc)["cruce"] == 4 and cuenta(doc)["convergencia"] == 0
    acceso(doc)["lanes"].insert(1, esquema.carril("brt", "in", 1, ["1"]))
    assert cuenta(doc)["cruce"] == 6  # el carril nuevo cruza los dos directos transversales


def test_izquierda_mixta_cruza_el_brt_de_su_acceso(doc):
    geo, lista = puntos(doc)
    pares = [p for p in lista if p.tipo == "cruce" and {p.a, p.b} == {"5", "1 BRT"}]
    assert len(pares) == 1 and clasificar(geo, pares[0]) == INCOMPATIBLE


def test_la_derecha_cede_a_la_bicicleta(doc):
    def tratamiento():
        geo, lista = puntos(doc)
        return {clasificar(geo, p) for p in lista
                if p.tipo == "cruce" and {p.a, p.b} == {"9(1)", "1 bici"}}

    assert tratamiento() == {PERMITIDO}
    doc["intersections"][0]["parameters"]["giro_con_bicicletas"] = False
    assert tratamiento() == {INCOMPATIBLE}


# --- islas, separadores y demanda ---------------------------------------------------------------
def peatones(doc):
    res = calcular(esquema.a_interseccion(esquema.normalizar(copy.deepcopy(doc))))
    return tablas.peatones(res)


def test_refugio_dibujado_divide_el_cruce(doc):
    antes = peatones(doc)
    # La cebra Norte va de y = 11 a 12, aproximadamente: el refugio la cubre junto al eje.
    doc["intersections"][0]["islands"] = [{
        "id": "R1", "kind": "refuge", "vertices": [[-1, 8], [1, 8], [1, 15], [-1, 15]]}]
    despues = peatones(doc)
    assert not despues.iloc[0].equals(antes.iloc[0])
    assert despues.iloc[1:].equals(antes.iloc[1:])


def test_volumen_brt_sin_carril_pasa_al_mixto(doc):
    from hasic.core.demanda import asignar_demanda

    acceso(doc)["lanes"][0]["type"] = "mixed"
    inter = esquema.a_interseccion(esquema.normalizar(doc))
    norte = {d.origen: d.carril for d in asignar_demanda(inter) if d.acceso == "N"}
    assert norte == {"mixed": "mixed", "brt": "mixed", "bici": "bici"}


# --- editor y exportación -------------------------------------------------------------------------
def test_arrastres_escriben_en_el_json(sesion):
    sesion.seleccionar("acceso", "N")
    sesion.mover("rumbo", 0, 10, -40)
    assert acceso(sesion.doc)["angle_deg"] == 75
    sesion.ajuste(1, 0.5)
    sesion.mover("rumbo", 0, 10, -40)
    assert acceso(sesion.doc)["angle_deg"] == 76
    sesion.operar("agregar_isla", 11, -10, "island")
    sesion.operar("isla_forma", 0, "polygon")
    sesion.mover("vertice", 0, 12.1, -11.2)
    assert sesion.doc["intersections"][0]["islands"][0]["vertices"][0] == [12, 11]


def test_operaciones_de_carril(sesion):
    def entrada():
        return [(c["index"], c["type"]) for c in acceso(sesion.doc)["lanes"]
                if c["direction"] == "in"]

    sesion.operar("agregar_carril", "N", "in", "mixed")
    assert entrada() == [(0, "brt"), (1, "mixed"), (2, "mixed"), (3, "bici")]
    sesion.operar("quitar_carril", "N", "in", 0)
    sesion.operar("sentido_carril", "N", "in", 0)
    assert entrada() == [(0, "mixed"), (1, "bici")]


def test_exporta_conflictos_por_usuario(sesion):
    sesion.calcular()
    libro = openpyxl.load_workbook(io.BytesIO(sesion.exportar("xlsx", 0)))
    hoja = libro["Conflictos X, M y D"]
    texto = " ".join(str(c.value) for f in hoja.iter_rows() for c in f)
    for esperado in ("vehicle", "brt", "bici", "X: cruce (84). M: convergencia (12)"):
        assert esperado in texto
    assert sesion.exportar("pdf", 0)[:4] == b"%PDF"


# --- Fase 1A.1 -----------------------------------------------------------------


def hallazgos(sesion):
    planes = json.loads(sesion.calcular())["planes"]
    return [" | ".join(map(str, f)) for f in planes[0]["hallazgos"]["filas"]]


def test_seis_accesos_y_limite_configurable(sesion):
    sesion.operar("agregar_acceso", 45)
    sesion.operar("agregar_acceso", 225)
    accesos = {x["id"]: x for x in sesion.doc["intersections"][0]["accesses"]}
    assert set(accesos) == set("NSOE") | {"NE", "SO"}
    # Los códigos RILSA no cambian y los de una diagonal nombran origen y destino.
    assert set(accesos["N"]["lanes"][1]["movements"]) == {"1", "5", "9(1)", "N>NE", "N>SO"}
    r = json.loads(sesion.calcular())
    assert r["cruces"] > 84 and r["convergencias"] > 12 and r["planes"]
    assert sesion.exportar("pdf", 0)[:4] == b"%PDF" and sesion.exportar("xlsx", 0)[:2] == b"PK"

    antes = sesion.documento()
    with pytest.raises(ErrorDeDatos, match="ya tiene 6 accesos"):
        sesion.operar("agregar_acceso", 135)
    assert sesion.documento() == antes
    sesion.doc["intersections"][0]["max_accesses"] = 7
    sesion.operar("agregar_acceso", 135)
    assert len(sesion.doc["intersections"][0]["accesses"]) == 7


@pytest.mark.parametrize("maximo", [1, 9])
def test_maximo_de_accesos_entre_2_y_8(doc, maximo):
    doc["intersections"][0]["max_accesses"] = maximo
    with pytest.raises(ErrorDeDatos, match="max_accesses"):
        esquema.normalizar(doc)


def test_la_cebra_de_una_diagonal_no_se_monta_sobre_las_vecinas(sesion):
    sesion.operar("agregar_acceso", 45)
    g = Geometria(sesion.inter).accesos["NE"]
    assert g.longitud_cebra <= g.borde_entrada - g.borde_salida + 2


def test_quitar_un_acceso_no_deja_carriles_sin_movimiento(sesion):
    sesion.operar("agregar_acceso", 45)
    sesion.operar("agregar_acceso", 225)
    sesion.operar("agregar_carril", "NE", "in", "bici")
    sesion.operar("quitar_acceso", "SO")
    for x in sesion.doc["intersections"][0]["accesses"]:
        assert all(c["movements"] for c in x["lanes"] if c["direction"] == "in")
    assert json.loads(sesion.calcular())["planes"]


def test_mover_el_separador_cambia_json_dibujo_y_diagnostico(sesion):
    sesion.operar("agregar_separador", "N", False)
    antes = json.loads(sesion.estado())
    usual = antes["estaciones"]["N"]
    assert not any("Invade" in h for h in hallazgos(sesion))
    s = acceso(sesion.doc)["splitter_island"]
    s["station_m"], s["lateral_m"] = usual + 5, 0.5
    despues = json.loads(sesion.estado())
    assert despues["formas"] != antes["formas"]
    assert any(h.startswith("No cumple") and "Invade 0.50 m" in h for h in hallazgos(sesion))
    s["median_width_m"] = 3
    assert not any("Invade" in h for h in hallazgos(sesion))


def test_arrastrar_el_separador_usa_el_ajuste(sesion):
    sesion.operar("agregar_separador", "N", False)
    sesion.ajuste(15, 0.5)
    c = next(c for c in json.loads(sesion.estado())["controles"] if c["tipo"] == "isla")
    sesion.mover("isla", c["indice"], c["x"] - 0.6, c["y"] - 5.1)
    s = acceso(sesion.doc)["splitter_island"]
    assert s["lateral_m"] == 0.5 and s["station_m"] % 0.5 == 0


def test_refugio_actualiza_la_cebra_y_el_diagnostico(sesion):
    assert len(json.loads(sesion.estado())["tramos"]["N"]) == 1
    sesion.operar("agregar_separador", "N", True)
    tramos = json.loads(sesion.estado())["tramos"]["N"]
    assert len(tramos) == 2 and tramos[0] == pytest.approx(tramos[1], abs=0.02)
    assert any("Refugio peatonal" in h and "tramos de" in h for h in hallazgos(sesion))


def test_giro_que_converge_cambia_m(sesion):
    base = json.loads(sesion.calcular())["convergencias"]
    sesion.operar("movimiento", "N", 1, "9(1)")
    assert json.loads(sesion.calcular())["convergencias"] < base
    sesion.operar("movimiento", "N", 1, "9(1)")
    assert json.loads(sesion.calcular())["convergencias"] == base


def test_la_isla_sigue_a_su_acceso_y_cambia_de_forma(sesion):
    sesion.operar("agregar_isla", 0, -40, "separator")
    sesion.operar("isla_acceso", 0, "N")

    def centro():
        return Geometria(sesion.inter).islas[0]

    a = centro()
    assert (a.x, a.y) == pytest.approx((0, 40), abs=0.02)
    sesion.operar("girar", "N", 75)
    b = centro()
    assert (b.x, b.y) != pytest.approx((a.x, a.y), abs=1)
    for forma in esquema.FORMAS_ISLA:
        sesion.operar("isla_forma", 0, forma)
        assert len(centro().vertices) >= 3
        assert SesionCompleja(sesion.documento()).documento() == sesion.documento()


def test_isla_antigua_con_solo_vertices(doc):
    doc["intersections"][0]["islands"] = [
        {"id": "I", "kind": "island", "vertices": [[20, 20], [24, 20], [22, 24]]}]
    isla = esquema.normalizar(doc)["intersections"][0]["islands"][0]
    assert isla["shape"] == "polygon" and isla["vertices"] == [[20, 20], [24, 20], [22, 24]]


def test_validar_json_sin_aplicarlo(sesion):
    antes = sesion.documento()
    doc = json.loads(antes)
    doc["intersections"].append({"id": "I2"})
    doc["connections"].append({"from": "I1", "to": "I2"})
    v = json.loads(sesion.validar(json.dumps(doc)))
    assert (v["accesos"], v["intersecciones"], v["conexiones"]) == (4, 2, 1) and not v["problema"]
    doc["intersections"][0]["accesses"][0]["lanes"][0]["width_m"] = 99
    with pytest.raises(ErrorDeDatos, match="width_m"):
        sesion.validar(json.dumps(doc))
    assert sesion.documento() == antes


def test_cebra_angosta_cita_el_numeral(sesion):
    h = next(h for h in hallazgos(sesion) if "Ancho de cebra" in h)
    assert h.startswith("No cumple") and "mínimo 2.00 m" in h
    assert "3.18.5.1" in h and "tabla 6-2" in h


# --- Fase 1A.2: núcleo y carriles compartidos -----------------------------------------------------
SEPARADOS = (
    Path(__file__).parent.parent / "data/v2/cruce_carriles_separados.json").read_text(encoding="utf-8")


def fuera_del_nucleo(sesion):
    geo = Geometria(sesion.inter)
    return [p for p in puntos_de_conflicto(geo) if not geo.en_nucleo((p.x, p.y))]


def test_acceso_a_45_grados_queda_anclado_al_nucleo(sesion):
    """La cebra 25 estaba a 28 m del centro y varias convergencias a 24 o 26 m."""
    sesion.operar("agregar_acceso", 45)
    geo = Geometria(sesion.inter)
    g = geo.accesos["NE"]
    assert g.cebra_ini - g.esquina < 4 and g.cebra_fin < 23
    assert g.detencion == pytest.approx(g.cebra_fin + 1.2)
    assert not fuera_del_nucleo(sesion)
    assert max((p.x**2 + p.y**2) ** 0.5 for p in puntos_de_conflicto(geo)) < 22
    assert any("Núcleo" in h and h.startswith("Cumple") for h in hallazgos(sesion))


@pytest.mark.parametrize("semilla", range(12))
def test_los_puntos_quedan_en_el_nucleo_con_geometrias_al_azar(semilla):
    azar = random.Random(semilla)
    s = SesionCompleja(EJEMPLO)
    for a in azar.sample([45, 135, 225, 315], azar.choice([0, 1, 2])):
        s.operar("agregar_acceso", a)
    for x in s.doc["intersections"][0]["accesses"]:
        x["corner_radius_m"] = azar.choice([2, 6, 12, 20])
        x["crosswalk"] |= {"offset_m": azar.choice([0, 1, 2, 4]), "enabled": azar.random() < 0.8}
        x["splitter_island"]["enabled"] = azar.random() < 0.4
        for c in x["lanes"]:
            c["width_m"] = round(c["width_m"] * azar.uniform(0.8, 1.3), 2)
    assert not fuera_del_nucleo(s)


def test_isla_fuera_de_la_interseccion(sesion):
    with pytest.raises(ErrorDeDatos, match="fuera de la intersección"):
        sesion.operar("agregar_isla", 40, -40, "island")
    sesion.operar("agregar_isla", None, None, "island")
    assert not any("Isla fuera" in h for h in hallazgos(sesion))
    antes = sesion.documento()
    sesion.mover("isla", 0, 60, -60)  # el arrastre se queda en el último lugar válido
    assert sesion.documento() == antes
    isla = sesion.doc["intersections"][0]["islands"][0]
    isla["x_m"], isla["y_m"] = 60, 60
    assert any(h.startswith("No cumple") and "Isla fuera" in h for h in hallazgos(sesion))


def test_advierte_el_carril_con_cuatro_movimientos(sesion):
    assert not json.loads(sesion.calcular())["aviso"]
    sesion.operar("agregar_acceso", 45)
    aviso = json.loads(sesion.calcular())["aviso"]
    assert "N2, con N>NE, 5, 1, 9(1);" in aviso
    assert "N-1" in json.loads(sesion.estado())["compartidos"]
    assert any(h.startswith("Advertencia") and "Carril compartido" in h for h in hallazgos(sesion))


def test_caso_con_carriles_separados():
    s = SesionCompleja(SEPARADOS)
    r = json.loads(s.calcular())
    assert r["planes"] and not r["aviso"] and not fuera_del_nucleo(s)
    for a, giros in (("N", ["5", "1", "9(1)"]), ("S", ["6", "2", "9(2)"])):
        entrada = [c for c in acceso(s.doc, a)["lanes"] if c["direction"] == "in"]
        assert [c["type"] for c in entrada] == ["brt", "mixed", "mixed", "mixed", "bici"]
        assert all(m in c["movements"] for m, c in zip(giros, entrada[1:4]))
    assert not any("Ancho de cebra" in h and h.startswith("No") for h in hallazgos(s))


def test_cebra_nueva_de_dos_metros():
    s = SesionCompleja()
    assert {x["crosswalk"]["width_m"] for x in s.doc["intersections"][0]["accesses"]} == {2}
