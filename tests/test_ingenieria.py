"""Ejemplos resueltos de Cal y Mayor y Cárdenas, Ingeniería de Tránsito, 9.ª edición (2018)."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from hasic.core import ingenieria as it
from hasic.core.demanda import flujo_equivalente
from hasic.core.desempeno import partes_demora
from hasic.core.fases import ciclo_webster, repartir_verde
from hasic.core.modelo import Interseccion, Parametros, Volumen
from hasic.core.motor import calcular
from hasic.utils import tablas

DATOS = Path(__file__).parent.parent / "data"
aprox = pytest.approx


class TestCapitulo13:
    def test_intervalo_de_cambio(self):  # ejemplo 13.1, pág. 511, y 13.2, págs. 519 y 520
        assert it.intervalo_de_cambio(60, 24) == aprox((3.7, 1.8), abs=0.05)
        assert it.intervalo_de_cambio(50, 10.2) == aprox((3.28, 1.17), abs=0.01)
        assert it.intervalo_de_cambio(40, 17) == aprox((2.82, 2.08), abs=0.01)

    def test_equivalentes(self):  # ejemplo 13.2, págs. 518 y 519
        assert it.equivalente_izquierda(376, 1) == aprox(4.7)
        assert it.equivalente_izquierda(624, 2) == aprox(5.36)
        assert it.equivalente_izquierda(5000, 4) == 15
        assert it.equivalente_derecha(50) == 1.21
        assert it.equivalente_derecha(125) == aprox(1.265)
        assert it.equivalente_derecha(3000) == 2.14

    def test_dos_fases(self):  # ejemplo 13.2, acceso Norte y reparto
        par = Parametros(eq_buses=1.5, eq_camiones=1.5)

        def q(total):
            return flujo_equivalente(Volumen(0.85 * total, 0.10 * total, 0.05 * total, fhp=0.95), par)

        flujos = q(235), q(18), q(12)
        equivalentes = 1, it.equivalente_izquierda(376, 1), it.equivalente_derecha(50)
        q_ade = sum(f * e for f, e in zip(flujos, equivalentes))
        assert q_ade == aprox(378, abs=2)
        # Bajar la saturación da el mismo y que subir el flujo.
        fg = it.factor_giros((f / sum(flujos), e) for f, e in zip(flujos, equivalentes))
        assert sum(flujos) / (1800 * fg) == aprox(q_ade / 1800)
        y = 657 / 1800, 594 / 1800
        assert ciclo_webster(9, sum(y)) == aprox(60.6, abs=0.5)
        assert [round(v) for v in repartir_verde(51, y, (0, 0))] == [27, 24]

    def test_cuatro_fases(self):  # ejemplo 13.3, págs. 525 y 526
        y = [x / 1800 for x in (495, 120, 265, 165)]
        assert ciclo_webster(20, sum(y)) == aprox(83.5, abs=0.1)
        assert [round(v) for v in repartir_verde(65, y, [0] * 4)] == aprox([31, 8, 16, 10], abs=1)

    def test_vehiculos_pesados(self):  # ejemplo 13.4, págs. 530 a 532
        par = Parametros(eq_buses=1.5, eq_camiones=2.0)
        directo = flujo_equivalente(Volumen(560, 40, 30, fhp=0.9), par) / 2
        izquierda = flujo_equivalente(Volumen(120, 15, 8, fhp=0.9), par) * it.IZQUIERDA_PROTEGIDA
        derecha = flujo_equivalente(Volumen(50, 6, 3, fhp=0.9), par) * it.equivalente_derecha(200)
        assert (directo, izquierda, derecha) == aprox((378, 185, 95), abs=1)
        assert ciclo_webster(9, 0.199 + 0.096) == aprox(26.2, abs=0.1)


class TestCapitulo12:
    """Ejemplo 12.9, acceso Norte, grupo de frente y derecha (págs. 474 a 484)."""

    def test_factores(self):
        assert (it.factor_ancho(3.0), it.factor_ancho(3.6), it.factor_ancho(4.0)) == (0.96, 1.0, 1.04)
        assert (it.factor_pendiente(2), it.factor_pendiente(-2)) == (0.99, 1.01)
        assert it.factor_estacionamiento(20, 2) == aprox((2 - 0.1 - 0.1) / 2)
        assert it.factor_buses(50, 2) == aprox((2 - 0.2) / 2)
        # Un carril por vez, el último con su reducción, suma lo mismo que el grupo completo.
        assert 1 + it.factor_buses(50) == aprox(2 * it.factor_buses(50, 2))

    def test_demora(self):
        d1, d2 = partes_demora(120, 0.43 * 120, 1136, 0.70, it.factor_aguas_arriba(0.5))
        assert it.factor_aguas_arriba(0.5) == aprox(0.858, abs=0.001)
        assert d1 == aprox(27.9, abs=0.1)
        assert d2 == aprox(3.1, abs=0.1)
        assert it.saturacion_de_la_interseccion(0.65, 120, 24) == aprox(0.81, abs=0.005)

    def test_coordinacion(self):
        assert it.factor_coordinacion(3, 0.4) == 1
        assert it.factor_coordinacion(5, 0.4) == aprox((1 - 1.67 * 0.4) / 0.6)
        assert it.factor_coordinacion(1, 0.4) > it.factor_coordinacion(2, 0.4) > 1
        assert it.factor_coordinacion(6, 0.6) == 0

    def test_cola_inicial(self):
        assert it.demora_por_cola_inicial(0, 800, 0.9, 0.25) == 0
        # Se evacua: 10 vehículos a 200 por hora de sobra tardan 0,05 h.
        assert it.demora_por_cola_inicial(10, 1000, 0.8, 0.25) == aprox(1800 * 10 * 0.05 / 250)
        # No se evacua: con x >= 1, u = 1 y t = T.
        assert it.demora_por_cola_inicial(10, 1000, 1.2, 0.25) == aprox(3600 * 10 / 1000)


def test_espera_dd1():  # ejemplo 11.1, págs. 367 a 373
    e = it.espera_dd1(900, 1800, 30, 50)
    assert (e.disipacion, e.con_cola, e.detenidos, e.maxima, e.media, e.demora_maxima, e.demora_total, e.demora) == aprox(
        (20, 0.8, 0.8, 5, 2, 20, 100, 8))
    assert e.demora == aprox(partes_demora(50, 30, 1080, 900 / 1080)[0])  # es la demora uniforme de HASIC
    assert it.espera_dd1(1200, 1800, 30, 50) is None


# --- en la intersección completa ---------------------------------------------------------------
def tipo() -> Interseccion:
    return Interseccion.abrir(DATOS / "interseccion_tipo.json")


def compleja(nombre, **parametros) -> Interseccion:
    from hasic.core import esquema

    inter = esquema.a_interseccion(esquema.leer((DATOS / "v2" / f"{nombre}.json").read_text(encoding="utf-8")))
    inter.parametros = replace(inter.parametros, **parametros)
    return inter


def saturaciones(inter):
    return {(c.acceso, c.indice): c.saturacion for c in calcular(inter).carriles}


def test_por_omision_no_cambia_nada():
    datos = json.loads((DATOS / "interseccion_tipo.json").read_text(encoding="utf-8"))
    guardado = tipo().a_dict()
    assert "metodo_capacidad" not in guardado["parametros"]
    assert not {"tipo_llegada", "maniobras"} & set(guardado["accesos"]["N"])
    assert set(datos["accesos"]["N"]) == set(guardado["accesos"]["N"])
    a, b = tipo(), tipo()
    for acc in b.accesos.values():
        acc.estacionamiento, acc.buses_paradero = True, 60  # solo cuentan con el método ajustado
    assert saturaciones(a) == saturaciones(b)


def test_ancho_peatones_y_paradero_cambian_la_capacidad():
    def ajustada(**cambios):
        inter = tipo()
        inter.parametros.metodo_capacidad = "ajustada"
        for acc in inter.accesos.values():
            for k, v in cambios.items():
                if k == "ancho":
                    for c in acc.carriles:
                        c.ancho = v
                elif k == "peatones":
                    acc.cebra.volumen = v
                else:
                    setattr(acc, k, v)
        return saturaciones(inter)

    base = ajustada(ancho=3.3, peatones=0)
    angosto, llenos = ajustada(ancho=2.9, peatones=0), ajustada(ancho=3.3, peatones=800)
    assert all(angosto[k] == aprox(0.96 * base[k], rel=0.02) for k in base)
    assert all(llenos[k] <= base[k] + 1e-6 for k in base) and any(llenos[k] < 0.9 * base[k] for k in base)
    ultimo = max(i for a, i in base if a == "N")
    con_bus = ajustada(ancho=3.3, peatones=0, buses_paradero=60)
    assert con_bus["N", ultimo] == aprox(base["N", ultimo] * (1 - 14.4 * 60 / 3600), rel=0.05)


def test_cola_y_llegadas_cambian_la_demora_y_se_conservan_en_el_archivo():
    inter = tipo()
    inter.accesos["N"].tipo_llegada, inter.accesos["N"].cola_inicial = 1, 8
    otra = Interseccion.de_dict(json.loads(json.dumps(inter.a_dict())))
    assert (otra.accesos["N"].tipo_llegada, otra.accesos["N"].cola_inicial) == (1, 8)
    norte = [r for r in calcular(inter).optimo.desempeno if r.carril.acceso == "N" and r.carril.flujo]
    assert norte and all(r.pf > 1 and r.d3 > 0 and r.demora == aprox(r.d1 + r.d2 + r.d3) for r in norte)


@pytest.mark.parametrize("nombre", [p.stem for p in sorted((DATOS / "v2").glob("*.json"))])
def test_todos_los_ejemplos_con_el_metodo_ajustado(nombre):
    res = calcular(compleja(nombre, metodo_capacidad="ajustada"))
    assert res.optimo and not res.optimo.fallas
    assert all(0 < c.saturacion < 2500 for c in res.carriles)
    for t in tablas.contraste(res, res.optimo):
        assert not t.tabla.empty and t.titulo and t.nota
