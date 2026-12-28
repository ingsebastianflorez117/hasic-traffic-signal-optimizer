# Prueba de aceptación, Fase 1A

Hecha el 2026-12-28 con HASIC 0.4.0 sobre `web/hasic.html`, abierta como archivo local, sin red, en
Chromium 159 sobre Linux. Cada paso usa los botones, campos y arrastres de la página, empezando por
**Archivo > Nueva intersección**. No se probó en un equipo con Windows.

Se repite con `node tests/aceptacion_1a.js <carpeta>`, que falla si algún paso no se cumple. El caso final
está en [`data/v2/cruce_brt_bici.json`](../data/v2/cruce_brt_bici.json) (antes de los pasos 4 y 5) y los
datos completos en [`resultados.json`](img/aceptacion_1a/resultados.json). Los volúmenes son inventados.

| Paso | Resultado |
|---|---|
| 1. El respaldo `web/v1/hasic.html` abre sin conexión | Cumple, y calcula |
| 2. Cruce de 4 accesos con mixto, BRT rojo y bici azul, y cebras de 1,2 m | Cumple |
| 3. Calcular y anotar X, M, ciclo, fases y verdes | Tabla siguiente |
| 4. Pasar un carril BRT a mixto | Cambian X, M, ciclo, verdes y diagnóstico |
| 5. Mover un acceso de 90° a 75° | Cambian X, proximidad, ciclo y verdes. M se mantiene en 12 |
| 6. Guardar, abrir otra intersección y recargar | Dibujo, JSON y cálculos idénticos |
| Sin conexión | Ninguna solicitud de red y ningún error |

## Resultados

| Dato | Base | Carril BRT del Norte a mixto | Norte de 90° a 75° |
|---|---|---|---|
| Cruces X | 84 | 82 | 82 |
| Convergencias M | 12 | 14 | 12 |
| X entre vehicle y vehicle | 20 | 24 | 18 |
| X entre vehicle y brt | 24 | 20 | 24 |
| X entre vehicle y bici | 24 | 26 | 24 |
| X entre brt y brt | 4 | 2 | 4 |
| X entre brt y bici | 8 | 6 | 8 |
| Izquierdas en proximidad | 0 | 0 | 1 |
| Ciclo (s) | 190 | 160 | 185 |
| Fases | 6 | 6 | 6 |
| Verdes por fase (s) | 36 / 25 / 18 / 36 / 15 / 26 | 24 / 13 / 21 / 31 / 23 / 16 | 35 / 24 / 35 / 26 / 14 / 18 |
| Saturación | 0,87 | 0,85 | 0,86 |
| Incumplimientos | 5 | 7 | 5 |

| Fase | Base | BRT a mixto | Norte a 75° |
|---|---|---|---|
| 1 | 1-5-9(1), 1 bici: 36 s | 1-5-9(1), 1 bici, 23, 24: 24 s | 1-5-9(1), 1 bici, 23, 24: 35 s |
| 2 | 4-8-9(4), 4 bici: 25 s | 3 BRT, 3 bici, 4 BRT, 4 bici, 21, 22: 13 s | 4-8-9(4), 4 bici: 24 s |
| 3 | 1 BRT, 2 BRT, 2 bici, 23, 24: 18 s | 4-8-9(4), 4 bici, 21, 22: 21 s | 2-6-9(2), 2 bici: 35 s |
| 4 | 2-6-9(2), 2 bici, 23, 24: 36 s | 2-6-9(2), 2 bici: 31 s | 3-7-9(3), 3 bici, 21, 22: 26 s |
| 5 | 3 BRT, 3 bici, 4 BRT, 21, 22: 15 s | 3-7-9(3): 23 s | 3 BRT, 3 bici, 4 BRT, 21, 22: 14 s |
| 6 | 3-7-9(3), 3 bici, 21, 22: 26 s | 1 bici, 2 BRT, 23, 24: 16 s | 1 BRT, 1 bici, 2 BRT, 23, 24: 18 s |

## Por qué cambian

**BRT a mixto.** El acceso Norte pierde su corriente `1 BRT` y gana un segundo directo mixto. Hay menos X
con BRT, más X entre vehículos y dos M más, porque ese directo converge en el Sur con los giros que salen
por el carril mixto. El diagnóstico agrega dos incumplimientos: el directo entra por dos carriles y sale por
uno, y la izquierda cruza el directo vecino. También avisa que los 30 buses por hora circulan ahora por los
carriles mixtos.

**Norte a 75°.** Las izquierdas 5 y 6 dejan de cortarse: desaparecen dos X y queda un punto de proximidad. M no
cambia porque los destinos de los carriles son los mismos; las convergencias se desplazan, y por eso
cambian los entretiempos y el ciclo.

**Incumplimientos de la base.** Cuatro son las cebras de 1,2 m que pide la prueba: el Manual 2024 exige 2 m como
mínimo. El quinto es la velocidad de despeje de 7 m/s en giros cerrados, ya acordada para el proyecto.

## Capturas

| | |
|---|---|
| Base | ![Base](img/aceptacion_1a/01_base_dibujo.png) |
| Puntos X y M | ![Puntos de conflicto](img/aceptacion_1a/02_base_conflictos.png) |
| Planeamiento de la base | ![Planeamiento](img/aceptacion_1a/03_base_planeamiento.png) |
| BRT del Norte a mixto | ![BRT a mixto](img/aceptacion_1a/04_brt_a_mixto.png) |
| Norte a 75° | ![Norte a 75°](img/aceptacion_1a/05_norte_a_75.png) |
| JSON recargado | ![JSON recargado](img/aceptacion_1a/06_json_recargado.png) |
| Tabla de conflictos | ![Conflictos](img/aceptacion_1a/07_tabla_conflictos.png) |
| Respaldo v1 | ![Respaldo](img/aceptacion_1a/00_respaldo_v1.png) |
