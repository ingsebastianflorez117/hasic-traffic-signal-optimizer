from pathlib import Path

import openpyxl
import pytest

from hasic.__main__ import main
from hasic.core.modelo import Interseccion
from hasic.core.motor import calcular
from hasic.utils.excel import exportar_excel

EJEMPLO = Path(__file__).parent.parent / "data" / "interseccion_tipo.json"


def test_linea_de_comandos(tmp_path, capsys):
    pdf, xls = tmp_path / "a.pdf", tmp_path / "a.xlsx"
    assert main(["calcular", str(EJEMPLO), "--pdf", str(pdf), "--excel", str(xls)]) == 0
    assert "Plan recomendado" in capsys.readouterr().out
    assert pdf.read_bytes().startswith(b"%PDF")
    libro = openpyxl.load_workbook(xls)
    assert {"Planeamiento", "Conflictos", "Entretiempos", "Diagnóstico"} <= set(libro.sheetnames)


def test_archivo_inexistente(capsys):
    assert main(["calcular", "no_existe.json"]) == 1
    assert "Error" in capsys.readouterr().err


@pytest.mark.parametrize("texto", ["=1+1", "@x"])
def test_excel_no_ejecuta_texto_del_usuario(tmp_path, texto):
    inter = Interseccion.abrir(EJEMPLO)
    inter.nombre = texto
    exportar_excel(calcular(inter), tmp_path / "a.xlsx")
    hoja = openpyxl.load_workbook(tmp_path / "a.xlsx")["Resumen"]
    assert hoja["B1"].value == "'" + texto
