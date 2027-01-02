# Prueba de aceptación 0.11.0: complementos de Ingeniería de Tránsito

Se repite con `node tests/aceptacion_1g.js <carpeta>` sobre `web/hasic.html`, como archivo local y sin red.

- La pestaña **Contraste** muestra sus cinco tablas en el editor geométrico y en la intersección sencilla.
- Con la capacidad inicial, 800 peatones por hora no cambian la saturación. Con la saturación ajustada sí la bajan.
- El tipo de llegada 1 y una cola inicial aumentan la demora, y el desglose muestra PF y d3.
- El informe en PDF y el Excel se exportan con el contraste.
- `tests/test_ingenieria.py` compara las fórmulas con los ejemplos 11.1, 12.9 y 13.1 a 13.4 del libro.
