# Prueba de aceptación, Fase 1B.1: reactividad, semáforos, regla y diagnóstico

Hecha el 2026-12-29 con HASIC 0.5.1 sobre `web/hasic.html`, abierta como archivo local y sin red. Se repite con
`node tests/aceptacion_1b1.js <carpeta>`. Datos completos en [`resultados.json`](img/aceptacion_1b1/resultados.json).

| Dónde | Resultado |
|---|---|
| Chromium sobre Linux | Pasa, sin errores ni solicitudes de red |
| Microsoft Edge 159 sobre Windows Server, en GitHub Actions | Pasa, con los mismos valores en las tablas de abajo |

La prueba de Windows abre el archivo por su ruta local, con la red del navegador apagada. Se repite sola con cada cambio
del repositorio. No reemplaza abrirlo con doble clic en un equipo con las restricciones de su administrador.

## Eliminar el BRT de la glorieta

Caso: [`glorieta_semaforizada.json`](../data/v2/glorieta_semaforizada.json). Se eliminó el carril BRT de entrada del Norte y
el de salida del Sur, y en la ventana se eligió eliminar el movimiento `1 BRT` con sus 12 buses por hora.

| | Antes | Sin BRT en el Norte | Sin BRT en Norte y Sur |
|---|---|---|---|
| Demanda BRT (buses/h) | 12 | 0 | 0 |
| X | 18 | 16 | 16 |
| M | 39 | 32 | 32 |
| D | 40 | 32 | 32 |
| Fases | 6 | 5 | 5 |
| Ciclo (s) | 135 | 110 | 110 |
| Saturación | 0,80 | 0,78 | 0,73 |
| Demora (s/veh) | 83 | 69 | 65 |
| Nivel | F | E | E |
| Incumplimientos | 1 | 1 | 1 |

| Antes | Después |
|---|---|
| ![Antes](img/aceptacion_1b1/01_antes.png) | ![Después](img/aceptacion_1b1/03_despues.png) |

![Ventana al eliminar el carril](img/aceptacion_1b1/02_dialogo.png)

- El carril de salida del Sur ya no tenía movimientos, así que quitarlo no cambia X, M ni D. Acorta esa cebra, y con ella
  los tiempos peatonales, la saturación y la demora.
- El incumplimiento que queda no es del BRT: es la velocidad de despeje de 7 m/s en giros cerrados, un parámetro del
  proyecto. El Manual 2024, numeral 4.4.4, fija 5 m/s.
- Si se conserva el movimiento por carril mixto: 12 buses por hora, 16 X, 32 M, 32 D, 5 fases, 110 s, 0,80, 73 s y nivel E.

**Causa del error de la 0.5.0.** No había resultados guardados de antes: el cálculo sí se rehacía. Al quitar el carril, la
demanda BRT pasaba a los carriles mixtos sin preguntar, y la saturación quedaba otra vez en 0,80.

## Otros cambios y Deshacer

Cada cambio se aplicó, se deshizo, se rehízo y se volvió a deshacer. Deshacer devolvió el JSON y el resumen de
partida (18 X, 39 M, 40 D, 135 s, 83 s/veh).

| Cambio | Resultado |
|---|---|
| Carril BRT del Norte a mixto | 18 X, 39 M, 38 D, 105 s, 66 s/veh |
| Eliminar un refugio | El resumen no cambia; cambian los entretiempos y los tiempos peatonales |
| Quitar el semáforo del Oeste | 18 X, 39 M, 40 D, 110 s, 55 s/veh |
| Eliminar el acceso Oeste | 2 X, 8 M, 9 D, 90 s, 46 s/veh |
| Eliminar la cebra del Sur | 18 X, 39 M, 40 D, 110 s, 76 s/veh |

## Semáforos y línea de parada

Los círculos verdes de la 0.5.0 eran semáforos. Ahora se dibujan como tres luces y están en la leyenda. La ubicación y el
número de cabezas están en las [reglas, sección 10](reglas_conflictos_v2.md#semáforos-y-tiempos).

![Semáforos del Norte](img/aceptacion_1b1/05_semaforos_de_cerca.png)

Al arrastrar 8 m hacia afuera el semáforo E-1, la línea de parada del Este pasó de 1,20 a 9,20 m de la cebra en el JSON, y
cambiaron 10 entretiempos entre 1 y 2 s. El ciclo quedó en 135 s, porque se redondea a múltiplos de 5 s y esos pares no
eran los que lo fijaban.

La cebra está a 20 m del anillo por la recomendación del Manual 2024 (6.1.3.8). La línea de parada queda 1,20 m antes.

## Regla

| Medida | Valor (m) |
|---|---|
| Radio de la isla central | 15,00 |
| Ancho del anillo | 8,00 |
| Carril BRT de entrada N1 | 3,50 |
| Separador del Norte, longitud | 26,00 |
| Cebra del Norte, ancho | 2,00 |
| Cebra del Norte, de borde a borde | 18,70 |
| Entre los semáforos E-1 y E-2 | 8,80 |

La cebra del Norte dice `2.0 × (6.6 + 10.1) m`. Los tramos son 2 carriles de salida de 3,3 m (6,6) y 2 mixtos de 3,3 m más un
BRT de 3,5 m (10,1). Con el refugio de 2,0 m suman los 18,7 m de borde a borde.

Medir no cambió el JSON, el dibujo ni los resultados.

## Por qué nivel F con saturación de 0,80

El nivel sale de la demora, no de la saturación. La demora media es de 83,5 s y el nivel E llega hasta 80 s. De esos,
57,1 s (68 %) son espera por el rojo: el ciclo es de 135 s y cada carril tiene entre 6 y 19 s de verde. Los entretiempos ocupan
47 s del ciclo. **Desempeño**, el PDF y el Excel traen la fórmula y el desglose por carril, fase y movimiento.

![Desglose de la demora](img/aceptacion_1b1/10_por_que_nivel_f.png)

## Glorieta básica desde cero

**Archivo**, **Nueva glorieta básica**: cuatro ramales, dos carriles en el anillo, uno de entrada y uno de salida por ramal, isla
separadora con refugio y cebras. Con volúmenes de prueba:

| X | M | D | Fases | Ciclo (s) | Saturación | Demora (s/veh) | Nivel |
|---|---|---|---|---|---|---|---|
| 8 | 24 | 24 | 4 | 130 | 0,90 | 77 | E |

Las X, M y D aparecen en **Conflictos**, en el JSON guardado, en el PDF y en el Excel. Todas quedan dentro del núcleo, y al abrir
de nuevo el JSON da los mismos resultados.

![Glorieta básica](img/aceptacion_1b1/12_glorieta_basica.png)

## Avisos

| Revisión | Captura |
|---|---|
| El número de incumplimientos abre el listado filtrado | [09](img/aceptacion_1b1/09_incumplimientos.png) |
| Un volumen sin carril se advierte, y se puede resolver | [11](img/aceptacion_1b1/11_movimiento_huerfano.png) |
| Si un cálculo no llega, se avisa que los resultados son anteriores | [14](img/aceptacion_1b1/14_cambios_sin_recalcular.png) |
| En una ventana de 1340 × 626, el dibujo conserva la mitad del alto | [15](img/aceptacion_1b1/15_ventana_baja.png) |
