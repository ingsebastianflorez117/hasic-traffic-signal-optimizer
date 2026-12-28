# Prueba de aceptación, Fase 1A.1

Hecha el 2026-12-28 con HASIC 0.4.1 sobre `web/hasic.html`, abierta como archivo local, sin red, en Chromium
sobre Linux. No se probó en un equipo con Windows. Se repite con `node tests/aceptacion_1a1.js <carpeta>`, que
falla si algún paso no se cumple. Los datos completos están en
[`resultados.json`](img/aceptacion_1a1/resultados.json).

Los pasos 1 a 5 parten cada uno de [`data/v2/cruce_brt_bici.json`](../data/v2/cruce_brt_bici.json), con volúmenes
inventados y cebras de 1,2 m.

| Paso | Resultado |
|---|---|
| 1. Crear un separador en el Norte y arrastrarlo 5 m a lo largo y 0,5 m de lado | Cumple. En el JSON, `station_m` pasa de 7,2 a 12,2 y `lateral_m` de 0 a 0,5. El dibujo cambia y aparece «No cumple: Invade 0.50 m del carril de entrada N1» |
| 1b. Ampliar a 3 m el espacio entre calzadas | El incumplimiento desaparece y el ciclo pasa de 190 a 195 s |
| 2. Crear un refugio en la cebra Norte | Cumple. La cebra pasa de 18,7 m a dos tramos de 9,4 m. El diagnóstico informa los tramos, el verde mínimo de 14 s y el despeje de 9 s |
| 3. Quitar la derecha 9(1), que converge en el Oeste | Cumple. M pasa de 12 a 10; al volver a ponerla regresan todos los resultados |
| 4. Arrastrar el Norte hasta 73° con ajuste de 15° | Cumple. Queda en 75°, X pasa de 84 a 82 y el ciclo de 190 a 185 s |
| 5. Agregar accesos a 45° y 225° desde el dibujo | Cumple. Seis accesos calculados; el botón se bloquea al llegar al máximo |
| 6. Isla triangular en la esquina, asociada al Este | Cumple |
| 7. Editar en Red / JSON con una segunda intersección y una conexión | Un ancho de 99 m se rechaza con el campo y el rango. Corregido, se aplica |
| 8. Exportar, abrir otra intersección e importar | Dibujo, JSON y cálculos idénticos. `intersections` y `connections` se conservan |
| Sin conexión | Ninguna solicitud de red y ningún error |

Las cifras son de la versión 0.4.1. En la 0.4.2 cambian los casos con accesos diagonales, que se corrigieron en la
[Fase 1A.2](prueba_aceptacion_1a2.md).

## Resultados

| Caso | X | M | Ciclo (s) | Fases | Verdes por fase (s) | Saturación | Incumplimientos |
|---|---|---|---|---|---|---|---|
| Base | 84 | 12 | 190 | 6 | 36 / 25 / 18 / 36 / 15 / 26 | 0,87 | 5 |
| Separador creado | 84 | 12 | 190 | 6 | 36 / 25 / 36 / 26 / 15 / 18 | 0,87 | 5 |
| Separador movido | 84 | 12 | 190 | 6 | 36 / 25 / 36 / 26 / 15 / 18 | 0,87 | 6 |
| Espacio ampliado | 84 | 12 | 195 | 6 | 37 / 25 / 19 / 37 / 15 / 27 | 0,87 | 5 |
| Refugio | 84 | 12 | 190 | 6 | 36 / 25 / 36 / 26 / 15 / 18 | 0,87 | 5 |
| Sin 9(1) | 82 | 10 | 170 | 6 | 27 / 22 / 33 / 13 / 24 / 17 | 0,86 | 6 |
| Norte a 75° | 82 | 12 | 185 | 6 | 35 / 24 / 35 / 26 / 14 / 18 | 0,86 | 5 |
| Seis accesos | 272 | 60 | 200 | 8 | 31 / 6 / 31 / 23 / 16 / 6 / 21 / 13 | 1,04 | 15 |
| Final | 166 | 31 | 200 | 7 | 34 / 18 / 6 / 35 / 26 / 14 / 24 | 0,94 | 6 |

El caso final tiene cinco accesos, un carril bici en el Nororiente y la isla.

- El separador y el refugio no agregan ni quitan X o M: esos puntos salen de las trayectorias de los
  vehículos. Lo que cambia es la validación, los tiempos peatonales y, si se corren los carriles, el ciclo.
- Con seis accesos la saturación pasa de 1: el ciclo llega al tope de 200 s y no alcanza para los ocho
  grupos de movimientos. El diagnóstico lo informa.
- Cuatro de los incumplimientos de la base son las cebras de 1,2 m.

## Ancho mínimo de la cebra

El mínimo es 2,00 m. El Manual 2024 dice en 3.18.5.1 (pág. 336) que el ancho no será «en ningún caso menor de
dos metros», y la tabla 6-2 (6.1.3.6, pág. 527) pide 2,0 m hasta 500 peatones por hora y más por encima de ese
volumen. En la figura 3-45 (pág. 337), 1,20 m es la distancia entre la línea de detención y la cebra. El
mensaje de incumplimiento ahora cita los dos numerales.

## Capturas

| | |
|---|---|
| Separador creado | ![Separador creado](img/aceptacion_1a1/01_separador_creado.png) |
| Separador movido | ![Separador movido](img/aceptacion_1a1/02_separador_movido.png) |
| Espacio ampliado | ![Espacio ampliado](img/aceptacion_1a1/03_separador_ampliado.png) |
| Refugio | ![Refugio](img/aceptacion_1a1/04_refugio.png) |
| Refugio en el diagnóstico | ![Diagnóstico](img/aceptacion_1a1/05_refugio_diagnostico.png) |
| Sin la derecha del Norte | ![Sin derecha](img/aceptacion_1a1/06_sin_derecha_norte.png) |
| Norte a 75° | ![Norte a 75°](img/aceptacion_1a1/07_norte_a_75.png) |
| Seis accesos | ![Seis accesos](img/aceptacion_1a1/08_seis_accesos.png) |
| Isla triangular | ![Isla](img/aceptacion_1a1/09_isla_triangular.png) |
| Red / JSON | ![Red y JSON](img/aceptacion_1a1/10_red_json.png) |
| JSON recargado | ![JSON recargado](img/aceptacion_1a1/11_json_recargado.png) |
