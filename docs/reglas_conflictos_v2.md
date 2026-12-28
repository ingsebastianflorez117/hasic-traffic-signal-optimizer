# Cómo se generan los conflictos X y M desde el JSON

Se aplica al modo Intersección compleja. El código está en
[`core/geometria.py`](../src/hasic/core/geometria.py) y
[`core/conflictos.py`](../src/hasic/core/conflictos.py). Los puntos se recalculan en cada cambio; los
que trae el archivo en `conflicts` no se leen.

## 1. Del JSON a las trayectorias

1. Con `angle_deg`, los anchos de los carriles, la isla separadora, la cebra y la línea de detención se
   ubica cada carril de entrada y de salida.
2. Cada carril `in` produce una trayectoria por cada código de `movements`: recta si es directo, curva si
   gira. Va desde la línea de detención hasta un carril `out` del acceso de destino.
3. La corriente se identifica por el código y el tipo de carril: `1`, `1 BRT` y `1 bici` son tres
   corrientes distintas, con grupo semafórico propio. El usuario es `vehicle`, `brt` o `bici`.
4. BRT y bici salen por un carril de su mismo tipo. Si no hay, salen por los mixtos; la bicicleta
   conserva el lado del andén. Un vehículo mixto nunca sale por un carril BRT o bici.

### Núcleo

El núcleo es la calzada común: llega en cada acceso hasta la línea de detención, o hasta donde termina la curva
de la esquina si queda más lejos. En el dibujo es la línea discontinua que aparece con las trayectorias. Las
cebras, las líneas de detención y los puntos X y M quedan ahí o en su borde.

- El borde de un acceso está donde su calzada se separa de las vecinas. Con ángulos cerrados y vías anchas
  queda lejos del centro; si pasa de 25 m, el diagnóstico lo advierte.
- En esquinas de menos de 90° la curva no se alarga más que en una recta con el mismo radio.
- En esquinas de menos de 75° la cebra se corre lo necesario para llegar al andén que separa los accesos.
- Una isla no se puede poner ni arrastrar fuera del núcleo, las esquinas y los accesos. Si un archivo la
  trae afuera, el diagnóstico la marca como incumplimiento.

## 2. Qué pares se comparan

- Todas las corrientes de accesos distintos.
- En el mismo acceso, solo las de tipos distintos, por ejemplo la izquierda mixta con el BRT central.
  Dos carriles del mismo tipo y acceso no suman puntos; si se cruzan entre sí, el diagnóstico marca
  «Asignación de carriles».

Se cuenta un punto por cada par de trayectorias, así que un movimiento con dos carriles aporta más puntos
que con uno.

## 3. X, cruce

Las líneas medias de las dos trayectorias se cortan. Cada corte es una X.

## 4. M, convergencia

Las dos corrientes van a la misma salida y además:

- terminan en el mismo carril `out`, o
- vienen de accesos distintos hacia carriles `out` del mismo tipo y ninguna es un giro a la derecha. Se
  cuenta porque el conductor puede tomar cualquiera de esos carriles.

La derecha con carril de salida propio queda libre. Cada par tiene como máximo una M, y después de unirse
en el mismo carril no se cuentan más cruces.

## 5. Otros puntos

- **Proximidad**: izquierdas enfrentadas que no se cortan pero pasan a menos de 2,3 m. No se suma a X ni a M.
- **Peatón** (`ped`): cada trayectoria que atraviesa una cebra. Tiene su propia tabla.

## 6. Cómo entran al cálculo

Cada punto recibe un tratamiento. El más exigente de los puntos entre dos grupos define la matriz de
compatibilidad (I incompatible, P permitido), y de ella salen las fases.

| Punto | Tratamiento |
|---|---|
| X o M entre vehículos | Fases separadas, salvo la izquierda permisiva entre accesos enfrentados si el usuario la activa |
| Cualquiera con BRT | Fases separadas |
| Derecha que cruza la bicicleta directa del mismo acceso | Cede el paso (Manual 2024, 6.2.5.4). Se puede desactivar en Parámetros |
| Bicicleta directa que sale por el carril mixto junto con el directo de su acceso | Cede el paso, con advertencia |
| Vehículo que gira y peatón de la calle de destino | Según los parámetros de giros con peatones |
| Otros de vehículo y peatón | Fases separadas |

El entretiempo se calcula en cada punto con las distancias medidas sobre sus trayectorias y la longitud y
velocidad del usuario. El ciclo y los verdes dependen de esos entretiempos y de los volúmenes.

## 7. Valores para BRT y bici

| Dato | Valor | Fuente |
|---|---|---|
| Longitud del bus BRT | 27 m | Criterio HASIC, biarticulado |
| Equivalencia del bus BRT | 4,5 ADE | Criterio HASIC: 27 m entre 6 m por automóvil en cola |
| Ancho recomendado del carril BRT | 3,25 m | Criterio HASIC |
| Saturación del carril bici | 2000 bici/h de verde | FHWA-RD-98-108 |
| Velocidad de entrada de la bicicleta | 5 m/s | RILSA 2.5.3 |

Los criterios HASIC deben calibrarse con mediciones locales. Todos se editan en Parámetros, menos el ancho
recomendado, que está en `core/normativa.json`.

## 8. Qué cambia cada edición

| Edición | Efecto en los conflictos |
|---|---|
| Ángulo de un acceso | Mueve todas sus trayectorias: aparecen, desaparecen o se desplazan puntos |
| Tipo de un carril | Cambia el usuario, el grupo, los pares que se comparan y el carril de salida |
| Agregar o quitar un carril o un movimiento | Agrega o quita trayectorias |
| Ancho de carril, isla separadora o retranqueo | Desplaza puntos y cambia los entretiempos |
| Agregar un acceso | Agrega sus trayectorias y los giros de los demás accesos hacia él |
| Isla o refugio | No agrega X ni M. Cambia los tiempos peatonales si divide una cebra, y el diagnóstico si invade un carril o una trayectoria |
| Abrir o ampliar un separador | Corre los carriles: desplaza puntos, distancias de despeje y longitud de la cebra |
| Volumen | No cambia los puntos; cambia el ciclo, los verdes y a veces las fases |

## 9. Límites

- Hasta 8 accesos; el máximo usual es 6 y se cambia en Parámetros. Los movimientos de las diagonales se
  nombran `origen>destino`, porque los códigos 1 a 10 solo definen N, S, O y E.
- Con más de cuatro accesos se permiten hasta 8 fases. Si hay muchas, se evalúa una parte de los órdenes
  posibles, no todos.
- Una rotonda no se calcula como tal: las trayectorias cruzan el centro y no giran alrededor de una isla.
- Se interpreta una intersección. `connections` y `level` se guardan, pero no intervienen.
- La geometría de las trayectorias es de diseño, no la huella barrida de un bus articulado.
