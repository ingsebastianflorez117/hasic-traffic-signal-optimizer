# Esquema JSON 2.0 del editor geométrico

Es el archivo que guarda el modo **Intersección compleja (editor geométrico)**. Es la única fuente de
verdad: el editor lo modifica, y de él salen el dibujo y todos los cálculos. El lector y validador es
[`src/hasic/core/esquema.py`](../src/hasic/core/esquema.py) y hay un caso completo en
[`data/v2/cruce_brt_bici.json`](../data/v2/cruce_brt_bici.json).

Convenciones:

- Las longitudes van en metros. Las coordenadas parten del centro del cruce, con x al este e y al norte.
- `angle_deg` es el ángulo cartesiano: 0 al este, 90 al norte, en sentido antihorario.
- Todo campo con valor por omisión se puede dejar por fuera. Un campo desconocido o fuera de rango se
  rechaza con un mensaje que dice cuál es.

## Ejemplo mínimo

```json
{
  "project": {"name": "Mi cruce", "version": "2.0"},
  "intersections": [{
    "id": "I1", "type": "orthogonal", "level": 0,
    "accesses": [{
      "id": "N", "angle_deg": 90, "length_m": 45,
      "lanes": [
        {"index": 0, "direction": "in", "width_m": 3.5, "type": "brt", "movements": ["1"]},
        {"index": 1, "direction": "in", "width_m": 3.3, "type": "mixed", "movements": ["1", "5", "9(1)"]},
        {"index": 2, "direction": "in", "width_m": 1.5, "type": "bici", "movements": ["1"]}
      ],
      "crosswalk": {"width_m": 4.0, "length_m": 19.5},
      "splitter_island": {"enabled": true, "length_m": 8.0, "width_m": 2.0}
    }],
    "islands": [], "conflicts": []
  }],
  "connections": []
}
```

Si ningún acceso define carriles `out`, se suponen los mismos tipos de los de entrada. El ejemplo
abre, pero necesita más accesos para calcular.

## Documento

| Campo | Contenido |
|---|---|
| `project` | `name`, `version` (debe ser `"2.0"`), `city`, `analyst`, `date`, `period`, `notes` |
| `intersections` | Lista. Se calcula la primera; las demás se conservan intactas |
| `connections` | Reservado para la Fase 2. Se conserva intacto |

## Intersección

| Campo | Por omisión | Contenido |
|---|---|---|
| `id` | `"I1"` | Identificador |
| `type` | `"orthogonal"` | `"roundabout"` es una glorieta. Cualquier otro texto se calcula como cruce |
| `roundabout` | | Solo si `type` es `"roundabout"`, ver abajo |
| `level` | 0 | Nivel, de -10 a 10. Se guarda para la Fase 2; no interviene en el cálculo |
| `max_accesses` | 6 | Máximo de accesos, de 2 a 8 |
| `accesses` | | De 1 a `max_accesses` accesos |
| `islands` | `[]` | Islas, separadores y refugios, ver abajo |
| `conflicts` | `[]` | **Resultado.** Se escribe al guardar y se ignora al abrir |
| `signs` | | `keep_clear`: demarcación No Bloquear Cruce. `sr47`: señal SR-47 |
| `parameters` | `{}` | Solo los parámetros distintos de los usuales, con los nombres de `Parametros` en `core/modelo.py` |

## Acceso

| Campo | Por omisión | Contenido |
|---|---|---|
| `id` | obligatorio | `N`, `S`, `E`, `O`, `NE`, `SE`, `SO` o `NO`. De él dependen los códigos de los movimientos |
| `angle_deg` | obligatorio | Los accesos deben conservar el orden N, NE, E, SE, S, SO, O, NO en sentido horario. El editor exige 30° entre vecinos |
| `length_m` | 45 | Desde la línea de detención, de 15 a 500. Si la cola es más larga, el diagnóstico avisa |
| `speed_kmh` | 50 | Velocidad |
| `grade_pct` | 0 | Pendiente, positiva si el vehículo sube al llegar |
| `corner_radius_m` | 6 | Radio de la esquina a la derecha de quien entra |
| `entry_radius_m`, `exit_radius_m` | `null` | Solo en una glorieta: radio del bordillo de la entrada y de la salida |
| `lanes` | | Carriles, ver abajo |
| `crosswalk` | | `enabled` (true), `width_m` (2, el mínimo del Manual), `length_m` (`null`: se mide en el dibujo), `offset_m` (2), `pedestrians_per_hour` (0), `signal_faces` (2), `split` (false) y `bike_crossing` (`null`), ver abajo |
| `splitter_island` | | Separador central, ver abajo |
| `left_turn` | `""` | Izquierda de este acceso: `permissive` cede al directo de enfrente, `protected` lleva fase propia. `""`: lo que digan los parámetros |
| `right_turn_channel` | `null` | Canal de la derecha, también en glorietas: `radius_m` (20, de 5 a 150) del bordillo; `yield` (false), si cede el paso en vez de tener semáforo; `crosswalk` (true), si tiene cruce peatonal, y `crossing` (0,5), su lugar en la curva: 0 al empezar y 1 al final. Por él van todos los últimos carriles que sean solo de derecha. La isla se dibuja sola |
| `lateral_shift_m` | 0 | Corre todo el acceso, de −30 a 30. Positivo hacia el lado de la entrada |
| `side_paths` | `[]` | Ciclorutas de doble sentido junto al andén, una por lado como máximo: `side` (`in`, la entrada, u `out`, la salida), `width_m` (2,4) y `gap_m` (1,5) hasta la calzada. Se unen con los cruces de bicicletas de las esquinas. Solo se dibujan: no cambian el cálculo |
| `operation` | | `arrival_type` (3, de 1 a 6), `initial_queue_per_lane` (0), `upstream_vc` (0), `parking` (false), `parking_maneuvers_per_hour` (0) y `stopping_buses_per_hour` (0). Ver [documentación técnica](documentacion_tecnica.md#15-complementos-de-ingeniería-de-tránsito) |
| `stop_line` | | `offset_m` (1,2) hasta la cebra y `width_m` (0,5) |
| `signals` | | `faces` (2), cabezas para los carriles mixtos; `sp23_m` (80; `null` si no hay señal SP-23); `ahead_m` (0, de 0 a 30), de la línea de parada al semáforo hacia el cruce; `lateral_m` (`[]`), distancia de cada cabeza al eje del acceso, con `null` en las que van en su lugar usual. Los dos últimos solo cambian la ubicación |
| `volumes` | | Volúmenes por hora, ver abajo |

### Carril (`lanes`)

| Campo | Por omisión | Contenido |
|---|---|---|
| `index` | 0 | Posición dentro de su sentido, desde el separador (0) hacia el andén |
| `direction` | `"in"` | `in` entra al cruce, `out` sale |
| `width_m` | 3,3 | De 0,8 a 8 |
| `type` | `"mixed"` | `mixed`, `brt` (rojo) o `bici` (azul) |
| `movements` | `[]` | Códigos permitidos. Solo en carriles de entrada. Un carril `bici` sin movimientos termina en el acceso y no entra al cálculo |
| `length_m` | `null` | Solo en carriles de entrada: longitud desde la línea de detención. Si es menor que la del acceso, el carril nace ahí y se separa del vecino (divergencia). `null`: todo el acceso |

| `gap_m` | 0 | Separador antes de este carril, de 0 a 40. Si es mayor que cero, aquí empieza una calzada lateral. Desde 1,80 m sirve de refugio |

| Acceso | Directo | Izquierda | Derecha | Giro en U |
|---|---|---|---|---|
| N | `1` | `5` | `9(1)` | `10(1)` |
| S | `2` | `6` | `9(2)` | `10(2)` |
| O | `3` | `7` | `9(3)` | `10(3)` |
| E | `4` | `8` | `9(4)` | `10(4)` |

Los códigos 1 a 10 solo existen entre N, S, O y E. Un movimiento que entra o sale por NE, SE, SO o NO se
escribe `origen>destino`: `N>NE`, `NE>S`. Es una convención de HASIC.

### Cebra (`crosswalk`) y códigos de los cruces

Los códigos siguen la figura 4-7 del Manual de Planeación y Diseño de la STT de Bogotá (2005, tomo III):

| Acceso | Entrada | Salida | Canal de la derecha |
|---|---|---|---|
| N | 21 | 32 | 291 |
| S | 22 | 31 | 292 |
| O | 23 | 34 | 293 |
| E | 24 | 33 | 294 |

Las salidas llevan el número del movimiento directo que sale por ellas: 31 está en el Sur, adonde va el 1. Los
ramales NE, SE, SO y NO usan 25 a 28 y 35 a 38, por convención de HASIC. Una cebra que se cruza en un solo tiempo
lleva el código de la entrada. Las bicicletas en carril propio llevan un 4 antes del código vehicular: 41 es el
directo del Norte y 49(1), su derecha.

| Campo | Contenido |
|---|---|
| `split` | La entrada y la salida se cruzan con semáforos distintos. Necesita un separador entre las dos |
| `bike_crossing` | Cicloruta de doble sentido junto a la cebra: `width_m` (2,4), `side` (`inner`, hacia el cruce, u `outer`, hacia la línea de parada) y `own_signal` (false: pasan con los peatones). Con semáforo propio su grupo es, por ejemplo, `43-44 (N)` |

Con `enabled` en `false` y `bike_crossing`, solo cruzan las bicicletas.

**Cicloruta por el separador.** Es un carril `bici` con `index` 0 en cada sentido y sin separador central: los dos
quedan juntos. El `gap_m` del carril `index` 1 de cada sentido es el verde que los separa de los vehículos. La plataforma
central sirve de refugio si mide 1,80 m o más, y permite cruzar por mitades.

Los archivos anteriores se abren igual. Los que usan `right_turn_channel`, `split` o `bike_crossing` necesitan la 0.7.0, y
los que usan `side_paths`, `lateral_shift_m`, `crossing` o `crosswalk` del canal, la 0.8.0.

### Separador (`splitter_island`)

Abre un espacio entre la entrada y la salida, y corre los carriles hacia los lados. Necesita carriles en los
dos sentidos.

| Campo | Por omisión | Contenido |
|---|---|---|
| `enabled` | false | Si existe |
| `refuge` | true | Sirve de refugio peatonal |
| `shape` | `"rectangle"` | `rectangle` u `ogive` |
| `length_m`, `width_m` | 8 y 2 | Medidas |
| `station_m` | `null` | Del borde del cruce al centro del separador. `null`: posición usual |
| `lateral_m` | 0 | Del eje del acceso al centro, positivo hacia la entrada |
| `angle_deg` | 0 | Respecto al eje del acceso, en sentido antihorario |
| `radius_m` | 0 | Radio de las esquinas |
| `median_width_m` | `null` | Espacio entre calzadas. `null`: el ancho del separador |

Mover el separador no mueve los carriles: si los invade, el diagnóstico lo marca como incumplimiento.

### Volúmenes (`volumes`)

Un objeto por usuario y, dentro, uno por código de movimiento:

```json
"volumes": {
  "vehicle": {"1": {"cars": 150, "buses": 0, "trucks": 0, "motorcycles": 75, "bicycles": 0, "phf": 0.95}},
  "brt": {"1": {"buses": 30, "phf": 1}},
  "bici": {"1": {"bicycles": 120, "phf": 0.9}}
}
```

El volumen es la demanda, no depende del carril. Si un movimiento BRT o de bicicleta se queda sin
carril propio, circula por los carriles mixtos y el diagnóstico lo informa.

## Glorieta (`roundabout`)

```json
"type": "roundabout",
"roundabout": {
  "central_island_radius_m": 15,
  "ring_lanes": [{"index": 0, "width_m": 4}, {"index": 1, "width_m": 4}],
  "signal_mode": "per_access",
  "signalized_accesses": [],
  "kind": "conventional",
  "bike_treatment": "mixed",
  "capacity_model": "hcm2010"
}
```

| Campo | Por omisión | Contenido |
|---|---|---|
| `central_island_radius_m` | 15 | Radio de la isla central, de 3 a 100 |
| `ring_lanes` | dos de 4 m | De uno a tres carriles. El `index` 0 es el más cercano a la isla |
| `signal_mode` | `"per_access"` | `per_access`: una señal por acceso. `per_lane`: una por carril. `partial`: solo los accesos de `signalized_accesses`. `yield`: ninguno; todos ceden el paso. `crosswalk`: los semáforos detienen las entradas y las salidas solo ante las cebras, y en el anillo las entradas ceden el paso |
| `signalized_accesses` | `[]` | Solo en `partial`: accesos con semáforo. Los demás ceden el paso |
| `through_axis` | `[]` | Dos accesos opuestos, como `["O", "E"]`. Sus directos atraviesan la isla central |
| `kind` | `"conventional"` | `mini` es una miniglorieta: lo que no cumple el INVIAS pasa a advertencia y se revisan las medidas de la UPTC |
| `bike_treatment` | `"mixed"` | `mixed`: las bicicletas circulan por el anillo. `segregated`: las de un carril bici lo rodean por una senda exterior |
| `capacity_model` | `"hcm2010"` | Capacidad de las entradas que ceden: `hcm2010` (el del NCHRP 672) o `hcm6` |

Los accesos, carriles, volúmenes y códigos de movimiento son los mismos de un cruce. Cada acceso tiene
`entry_radius_m` y `exit_radius_m`; si son `null`, valen el `corner_radius_m` de la esquina. Los que no caben se
reducen en la misma proporción, y el diagnóstico revisa el radio que quedó. `station_m` y `offset_m` se
miden desde el borde exterior del anillo. Un archivo cuyos accesos no caben alrededor del anillo se rechaza.
Casos: [`glorieta_semaforizada.json`](../data/v2/glorieta_semaforizada.json),
[`glorieta_cebras.json`](../data/v2/glorieta_cebras.json) y [`glorieta_avenida.json`](../data/v2/glorieta_avenida.json).

## Isla (`islands`)

| Campo | Contenido |
|---|---|
| `id` | Identificador; si falta se asigna `IS1`, `IS2`… |
| `kind` | `island`, `separator` o `refuge` |
| `shape` | `rectangle`, `ogive`, `triangle`, `circle` o `polygon` |
| `access` | Acceso al que pertenece, o `null`. La isla se mueve y gira con él |
| `station_m`, `lateral_m` | Posición del centro si tiene acceso, igual que en el separador |
| `x_m`, `y_m` | Posición del centro si no tiene acceso |
| `length_m`, `width_m` | Medidas, salvo en `circle` |
| `angle_deg` | Respecto al eje del acceso o, sin acceso, al este. En sentido antihorario |
| `radius_m` | Radio del círculo, o de las esquinas del rectángulo |
| `vertices` | Solo en `polygon`: de 3 a 40 puntos `[x, y]`. Una isla con `vertices` y sin `shape`, como las de la versión 0.4.0, se abre como polígono |

```json
{"id": "IS1", "kind": "refuge", "shape": "ogive", "access": "N",
 "station_m": 5.0, "lateral_m": 0.0, "length_m": 8.0, "width_m": 2.0, "angle_deg": 0, "radius_m": 0}
```

Una isla o un refugio que ocupa 1,80 m o más de una cebra, de borde a borde, la divide en tramos: cambian el
verde peatonal, el despeje y los entretiempos. Un separador no la divide: si la obstruye, el diagnóstico
lo marca como incumplimiento.

## Conflictos (`conflicts`)

```json
{"type": "X",
 "a": {"movement": "5", "user": "vehicle", "access": "N", "lane": 1},
 "b": {"movement": "1", "user": "brt", "access": "N", "lane": 0},
 "x_m": -1.75, "y_m": 1.02, "treatment": "separate_phases"}
```

- `type`: `X` cruce, `M` convergencia, `D` divergencia, `proximity` izquierdas enfrentadas que se rozan, `ped` vehículo
  y peatón.
- `user`: `vehicle`, `brt`, `bici` o `ped`.
- `lane`: `index` del carril de entrada.
- `treatment`: `separate_phases`, `yield` (se permite cediendo el paso) o `compatible` (divergencias).

Las reglas están en [reglas_conflictos_v2.md](reglas_conflictos_v2.md).
