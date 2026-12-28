"""Fórmulas contra valores publicados o calculados a mano."""

import math

import pytest

from hasic.core.codificacion import CODIGOS_VEHICULARES, codigo, destino, nombre_grupo
from hasic.core.demanda import flujo_equivalente, saturacion_carril
from hasic.core.desempeno import demora_hcm, nivel_de_servicio
from hasic.core.entretiempos import _con_pisos, amarillo, amarillo_cinematico, redondear_arriba
from hasic.core.fases import ciclo_rilsa, ciclo_webster, repartir_verde
from hasic.core.modelo import Acceso, Parametros, Volumen


@pytest.mark.parametrize("acceso, giro, cod, sale", [
    ("N", "directo", "1", "S"), ("S", "directo", "2", "N"), ("O", "directo", "3", "E"),
    ("E", "directo", "4", "O"), ("N", "izquierda", "5", "E"), ("S", "izquierda", "6", "O"),
    ("O", "izquierda", "7", "N"), ("E", "izquierda", "8", "S"), ("N", "derecha", "9(1)", "O"),
    ("S", "derecha", "9(2)", "E"), ("O", "derecha", "9(3)", "S"), ("E", "derecha", "9(4)", "N"),
])
def test_codificacion(acceso, giro, cod, sale):
    assert codigo(acceso, giro) == cod
    assert destino(acceso, giro) == sale


def test_codigos_unicos_y_nombre_de_grupo():
    assert len(CODIGOS_VEHICULARES) == 16
    assert nombre_grupo(["9(1)", "1"]) == "1-9(1)"
    assert nombre_grupo(["10(2)", "9(2)", "6"]) == "6-9(2)-10(2)"


class TestValencia:
    """Ejemplo A.4 de Valencia Alaix (2000): carrera 30 con calle 5."""

    def test_ciclo(self):
        assert ciclo_webster(27, 0.78) == pytest.approx(206.8, abs=0.1)

    def test_reparto(self):
        verdes = repartir_verde(120 - 27, [0.19, 0.19, 0.22, 0.18], [0] * 4)
        assert [round(v) for v in verdes] == [23, 23, 26, 21]

    @pytest.mark.parametrize("v, i, esperado", [(40, 1, 3.1), (45, 0, 3.5), (50, -1, 3.9)])
    def test_amarillo(self, v, i, esperado):
        acc = Acceso(velocidad=v, pendiente=i)
        assert amarillo_cinematico(acc, Parametros()) == pytest.approx(esperado, abs=0.05)

    def test_composicion_vehicular(self):
        v = Volumen(livianos=180 * 0.88, buses=18, camiones=3.6)
        assert flujo_equivalente(v, Parametros()) == pytest.approx(207.9)

    def test_saturacion_de_giro_exclusivo(self):
        par = Parametros(saturacion_base=1800)
        assert saturacion_carril(par, 0, [(1.0, 15)]) == pytest.approx(1633, abs=1)
        assert saturacion_carril(par, 1, [(1.0, 15)]) == pytest.approx(1584, abs=1)


def test_ciclo_rilsa():
    # Sin fases fijas: 20 / (1 - 0.6/0.9)
    assert ciclo_rilsa(20, [0.3, 0.3], [0, 0], 0.9) == pytest.approx(60)
    # La segunda fase queda en su mínimo: (20 + 15) / (1 - 0.3/0.9)
    assert ciclo_rilsa(20, [0.3, 0.05], [0, 15], 0.9) == pytest.approx(52.5)
    assert ciclo_rilsa(20, [0.5, 0.5], [0, 0], 0.9) == math.inf


def test_reparto_respeta_minimos():
    verdes = repartir_verde(60, [0.4, 0.02], [5, 12])
    assert verdes == pytest.approx([48, 12])


def test_amarillo_rilsa():
    par = Parametros()
    assert [amarillo(Acceso(velocidad=v), par) for v in (40, 50, 60, 70)] == [3, 3, 4, 5]


def test_pisos_del_entretiempo():
    # 3 + (14 + 6)/10 - 1 = 4
    assert _con_pisos(3, 2.0, 1.0, 3) == (4.0, False)
    # RILSA: tü + tr no baja de amarillo + 1
    assert _con_pisos(2, 1.0, 0.0, 3) == (4, True)
    # HASIC: nunca menos que el amarillo
    assert _con_pisos(2, 1.0, 3.0, 3) == (3, True)
    assert [redondear_arriba(x) for x in (4.0, 4.01, -1)] == [4, 5, 0]


def test_demora_y_nivel():
    # d1 = 0.5·90·0.5² / (1 - 0.5·0.5) = 15; d2 = 225·(-0.5 + sqrt(0.25 + 2/(0.25·900)))
    esperado = 15 + 225 * (-0.5 + math.sqrt(0.25 + 4 * 0.5 / 225))
    assert demora_hcm(90, 45, 900, 0.5) == pytest.approx(esperado)
    assert nivel_de_servicio(34) == "C"
    assert nivel_de_servicio(34, 1.1) == "F"
