# Prueba de aceptación, Fase 1C: glorietas según la norma

Hecha el 2026-12-29 con HASIC 0.6.0 sobre `web/hasic.html`, abierta como archivo local y sin red. Se repite con
`node tests/aceptacion_1c.js <carpeta>`. Datos completos en [`resultados.json`](img/aceptacion_1c/resultados.json). También
corre en Microsoft Edge sobre Windows, en GitHub Actions, con cada cambio del repositorio.

## Medidas del INVIAS

La tabla 6.5 del Manual de Diseño Geométrico de Carreteras (2008, pág. 185) pide 25 m de **diámetro** en la isleta central,
no de radio. Una glorieta nueva cumple las 15 revisiones de esa tabla:

![Glorieta nueva](img/aceptacion_1c/01_glorieta_nueva.png)

Al bajar el radio de la isla a 12 m, el contador pasa de 1 a 11 y cada falla dice su valor y su mínimo. Los radios de los
accesos también bajan, porque los de 30 y 40 m ya no caben:

![Incumplimientos](img/aceptacion_1c/02_incumplimientos.png)

El incumplimiento que ya estaba es la velocidad de despeje de 7 m/s en giros cerrados, un parámetro de HASIC. Si esa
glorieta se marca como miniglorieta, las fallas del INVIAS pasan a advertencias.

## Cebra

Nace a 20 m del anillo. A 7 m el diagnóstico cita el numeral 6.1.3.8 del Manual 2024 y avisa que entre la cebra y el anillo
cabe un vehículo por carril:

![Cebra a 7 m](img/aceptacion_1c/03_cebra_a_7_m.png)

## Glorieta sin semáforos

Caso: [`glorieta_semaforizada.json`](../data/v2/glorieta_semaforizada.json), con los mismos volúmenes.

| | Con semáforos | Sin semáforos |
|---|---|---|
| Ciclo (s) | 135 | No hay |
| Saturación | 0,80 | 0,22 |
| Demora (s/veh) | 83 | 6 |
| Nivel | F | A |
| Incumplimientos | 10 | 9 |

Los dos niveles usan límites distintos: 80 s para F con semáforo y 50 s sin él. La capacidad sin semáforos no descuenta a los
peatones, así que con muchos peatones la demora real es mayor.

![Desempeño por brechas](img/aceptacion_1c/05_desempeno.png)

## Bicicletas

Glorieta de dos carriles, con 120 automóviles y 60 bicicletas por hora en cada movimiento, sin semáforos.

| | En el tráfico | Senda aparte |
|---|---|---|
| X | 64 | 112 |
| M | 128 | 32 |
| D | 128 | 32 |
| Saturación | 0,22 | 0,21 |

La senda quita las bicicletas del anillo y sube la capacidad de todas las entradas de vehículos. A cambio aparecen cruces en
los ramales.

| En el tráfico | Senda aparte |
|---|---|
| ![En el tráfico](img/aceptacion_1c/06_bici_mezclada.png) | ![Senda aparte](img/aceptacion_1c/07_bici_segregada.png) |

## Miniglorieta

La nueva tiene 30 m de círculo inscrito, un carril de 4 m y la cebra a 5 m, sin incumplimientos:

![Miniglorieta](img/aceptacion_1c/08_miniglorieta.png)

## Otras comprobaciones

- El PDF y el Excel de una glorieta sin semáforos salen con las tablas de brechas y de entrecruzamiento, y sin las de
  ciclo, fases y entretiempos. Al guardar y volver a abrir, los resultados son los mismos.
- Las pruebas de las fases 1A a 1B.1 siguen pasando, y la intersección sencilla da los mismos resultados que en la 0.5.0.
