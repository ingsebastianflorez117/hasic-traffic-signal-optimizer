"""Uso: ``python -m hasic`` abre la interfaz; ``python -m hasic calcular caso.json`` no."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .core.modelo import ErrorDeDatos, Interseccion


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="hasic", description=__doc__)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="orden")
    abrir = sub.add_parser("abrir", help="abre la interfaz gráfica con un archivo")
    abrir.add_argument("archivo", nargs="?")
    calc = sub.add_parser("calcular", help="calcula un archivo JSON sin abrir la interfaz")
    calc.add_argument("archivo")
    calc.add_argument("--pdf", help="ruta del informe PDF")
    calc.add_argument("--excel", help="ruta del libro de Excel")
    calc.add_argument("--sig", help="ruta del programa de señales para PTV Vissim")
    calc.add_argument("--planeamiento", help="ruta del planeamiento en PDF, con las hojas que usa Bogotá")
    args = ap.parse_args(argv)

    if args.orden != "calcular":
        from .gui.ventana import ejecutar

        return ejecutar(getattr(args, "archivo", None))

    from .core.motor import calcular
    from .utils import tablas

    try:
        res = calcular(Interseccion.abrir(args.archivo))
    except (ErrorDeDatos, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(tablas.alternativas(res).to_string(index=False))
    if res.error_existente:
        print(f"\n{res.error_existente}")
    if res.optimo:
        print("\nPlan recomendado")
        print(tablas.planeamiento(res, res.optimo).to_string(index=False))
    else:
        print("\nNo se encontró un plan que cumpla todos los mínimos.")
    if args.excel:
        from .utils.excel import exportar_excel

        exportar_excel(res, args.excel)
    if args.pdf:
        from .utils.pdf import exportar_pdf

        exportar_pdf(res, args.pdf)
    try:
        if args.sig:
            from .utils.vissim import exportar_sig

            exportar_sig(res, args.sig)
        if args.planeamiento:
            from .utils.planeamiento import exportar_planeamiento

            exportar_planeamiento(res, args.planeamiento)
    except ErrorDeDatos as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
