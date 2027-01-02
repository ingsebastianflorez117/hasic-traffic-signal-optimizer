# Guía de uso de HASIC

Esta guía explica cómo armar una intersección desde cero, qué datos se ingresan y qué calcula HASIC con ellos. Está también
dentro de la herramienta, en el botón **Guía**, y se consulta sin conexión. El signo **?** junto a **Elemento** la abre en lo que
tenga elegido en ese momento.

Los nombres en negrita son los que aparecen en la pantalla. Se refiere al modo **Intersección compleja (editor geométrico)**. El modo
**Intersección sencilla** sirve para cruces de hasta cuatro accesos sin ciclorutas, BRT ni islas de giro, y es el único que
evalúa un plan semafórico que ya opera (pestaña **Plan existente**).

## 1. Qué se puede armar desde cero

Todo lo de esta lista se hace solo con los controles del editor:

- Cruces de dos a ocho accesos, en T, en Y, en cruz o con toda la malla girada, con vías de uno o dos sentidos.
- Separadores, refugios y cebras que se cruzan por mitades, cada una con su semáforo.
- Derecha por un canal con su isla, con semáforo o cediendo el paso.
- Carriles BRT, carriles de bicicleta, ciclorutas por el separador, junto al andén y junto a la cebra.
- Calzadas laterales separadas de la central.
- Glorietas de uno a tres carriles, sin semáforos, con semáforos por acceso o solo en las cebras, y glorietas que una avenida
  atraviesa.

### Lo que no se logra

| Situación | Qué hacer |
|---|---|
| Un controlador que maneja varios cruces cercanos | Arme cada cruce en su propio archivo. HASIC no calcula la coordinación entre ellos |
| Bordillos de forma irregular, bahías, ochaves | No se dibujan. Cada vía es recta y cada esquina es un arco: ajuste el **Radio de esquina** |
| Una vía en curva | Use el ángulo con el que llega al cruce |
| Dos accesos a menos de 30° entre sí | Ábralos a 30° y anótelo en **Notas**. Las distancias de despeje quedan aproximadas |
| Canal de derecha en una entrada de un solo carril | HASIC le agrega el carril de derecha. No se puede dejar sin él |
| Varias isletas dentro de un mismo acceso | Hay un separador central por acceso; las demás se agregan como islas sueltas |
| Glorieta tangente a una avenida, o con filas de espera dentro de la isla | No se representa |
| Cambiar de carril dentro de la glorieta | No se representa |
| Fondo con un plano o una foto aérea para calcar | No existe. Lleve las medidas del plano o del levantamiento y escríbalas |

## 2. La pantalla

![La pantalla de HASIC con sus zonas numeradas](img/guia/pantalla.jpg)

1. **Barra superior.** Archivo, modo, deshacer y rehacer, guía e informes.
2. **Pestañas de datos.** **Elementos** es la geometría; **Volúmenes**, la demanda; **Parámetros**, los supuestos del cálculo;
   **Proyecto**, el nombre y las notas; **Red / JSON**, el archivo en texto.
3. **Elemento elegido.** Sus medidas aparecen siempre aquí, en cualquier pestaña. Se cambia en la lista **Elemento** o con un clic
   en el dibujo.
4. **Resumen.** Ciclo, fases, demora, nivel de servicio e incumplimientos del plan escogido en **Plan**.
5. **Pestañas de resultados.** La primera es el dibujo.
6. **Dibujo.** Se edita directamente.

Cada cambio se calcula solo, en cerca de un segundo. **Deshacer** (Ctrl+Z) devuelve cualquier cambio, también el de abrir un archivo.

### Mover y cambiar con el ratón

![Controles del acceso elegido](img/guia/controles.svg)

Haga clic en una vía para elegirla. Sus controles aparecen en azul:

| Control | Qué cambia al arrastrarlo |
|---|---|
| 1, círculo sobre la vía | El ángulo del acceso |
| 2, cuadro en el extremo | La longitud del acceso |
| 3, cuadro al borde de la entrada | El ancho de ese carril de entrada. Hay uno por carril |
| 4, cuadro al borde de la salida | El ancho de ese carril de salida. Hay uno por carril |
| 5, cuadro del lado del cruce | La distancia de la cebra al cruce (retranqueo) |
| 6, cuadro en la punta de la cebra | La longitud de la cebra. Lo usual es dejarla medida sobre el dibujo |
| 7, cuadro en la línea | La distancia de la línea de parada a la cebra. Los semáforos van con ella |
| 8, cuadro en la cebra | El ancho de la cebra |

- **Clic derecho** (o toque sostenido) abre un menú según el lugar: en un carril, su tipo y sus movimientos; en una vía, agregar o quitar
  elementos; en el terreno, agregar un acceso con ese ángulo; en una esquina, agregar una isla.
- Los semáforos, las islas y los separadores se arrastran desde cualquier punto.
- **Ajuste** fija los saltos al arrastrar: 1, 5 o 15 grados, y de 0,05 a 1 m. Para un valor exacto, escríbalo.
- La rueda acerca y aleja, arrastrar el fondo mueve la vista y **Ajustar vista** la centra.
- **Medir** da la distancia entre dos clics, para comparar con el plano.

### Convenciones

- Un acceso se llama como el lado **desde donde llegan** los vehículos: por el acceso Norte entran los que van hacia el sur.
- La **entrada** va hacia el cruce y la **salida** se aleja de él.
- Los carriles se numeran desde el separador hacia el andén. N1 es el primero de la entrada Norte.
- Los ángulos van de 0 (este) en sentido contrario al reloj: 90 es el norte y 180 el oeste.

| Movimiento | Desde N | Desde S | Desde O | Desde E |
|---|---|---|---|---|
| Directo | 1 | 2 | 3 | 4 |
| Izquierda | 5 | 6 | 7 | 8 |
| Derecha | 9(1) | 9(2) | 9(3) | 9(4) |
| Giro en U | 10(1) | 10(2) | 10(3) | 10(4) |
| Peatones, en la entrada o en toda la vía | 21 | 22 | 23 | 24 |
| Peatones, en la salida si se cruza por mitades | 32 | 31 | 34 | 33 |
| Peatones, en el canal de la derecha | 291 | 292 | 293 | 294 |
| Bicicletas en carril propio, directo | 41 | 42 | 43 | 44 |

Los accesos diagonales usan `origen>destino`, como `N>NE`.

## 3. Un cruce completo, paso a paso

El caso es una avenida de dos carriles por sentido, con separador, que cruza una calle local. Siga los pasos en orden: primero los
carriles y después las cebras, porque las cebras se acomodan a la calzada.

![Avenida con separador y calle local](img/guia/guia_avenida_y_calle.svg)

<!-- abrir: guia_avenida_y_calle -->

### Antes de empezar

Tenga a la mano el plano o levantamiento (ángulos, anchos, separadores, cebras), los sentidos y los giros permitidos, los conteos por
movimiento y tipo de vehículo en la hora pico, el factor de hora pico y las velocidades.

### Geometría

1. **Archivo**, **Nueva intersección**. Aparece un cruce de cuatro accesos con un carril por sentido.
2. En **Proyecto**, escriba el **Nombre**. Vuelva a **Elementos**.
3. Elija el acceso Oeste. Pulse **+ Mixto** en «Agregar carril de entrada», vuelva a elegir el acceso y pulse **+ Mixto** en «Agregar
   carril de salida».
4. Con el acceso elegido, pulse **+ Separador**. Escriba **Ancho** 3, **Longitud** 20 y **Posición longitudinal** 13.
5. Repita los pasos 3 y 4 en el acceso Este.

![Carriles y separador de la avenida](img/guia/paso_carriles.svg)

La posición longitudinal va del borde del cruce al centro del separador. Para que la punta empiece medio metro antes de la cebra,
sume: retranqueo de la cebra − 0,5 + la mitad de la longitud. Aquí es 3,5 − 0,5 + 10 = 13. Si la punta queda muy cerca del cruce,
el **Diagnóstico** avisa «Isla en la trayectoria», porque los giros a la izquierda la pisan.

### Movimientos de cada carril

6. Elija el carril O1 (en la lista, «Carril de entrada O1») y deje marcados izquierda (7) y directo (3). En O2 deje directo (3) y
   derecha (9(3)).
7. Haga lo mismo en el Este: E1 con 8 y 4, E2 con 4 y 9(4).

Este paso es el que más cambia el resultado. Los movimientos que comparten un carril reciben el verde juntos. Si la izquierda comparte
carril con el directo, cada lado de la avenida necesita su propia fase. Con un carril solo para la izquierda, las fases se pueden
organizar de otra manera.

### Cebras

8. Elija la cebra Oeste. Escriba **Ancho** 4 y **Retranqueo** 3,5, y marque **Cruzar por mitades**. El separador pasa a ser refugio y aparecen los
   códigos 23 y 34. Escriba 200 en **Volumen peatonal**. Repita en la cebra Este.
9. En las cebras Norte y Sur escriba **Ancho** 3 y **Volumen peatonal** 150.
10. En los accesos Norte y Sur cambie **Velocidad** a 30.

### Volúmenes y revisión

11. En **Volúmenes** escriba los vehículos por hora de cada movimiento, o pegue el bloque copiado de Excel. El ejemplo trae los suyos.
12. Mire el resumen. Debe quedar en 110 s, cuatro fases y un incumplimiento.
13. Abra **Diagnóstico**. El incumplimiento es la velocidad de despeje en giros cerrados, explicada en
    [Parámetros](#parámetros). Las advertencias son recomendaciones.
14. Recorra **Conflictos**, **Entretiempos**, **Fases** y **Planeamiento**. En el dibujo, marque **Trayectorias y puntos de
    conflicto** para ver por dónde pasa cada movimiento.
15. **Archivo**, **Guardar archivo**. Lo que edita queda en el navegador, pero el archivo es la copia segura.

## 4. Procedimientos

Cada ejemplo se armó con estos mismos pasos, partiendo de **Nueva intersección**. Ábralo para compararlo con el suyo; **Deshacer**
recupera lo que tenía.

### T y calle de un solo sentido

![T con calle de un solo sentido](img/guia/guia_un_sentido.svg)

<!-- abrir: guia_un_sentido -->

1. Elija el acceso Sur y pulse **Eliminar acceso**. Una ventana muestra los movimientos que se pierden; acéptela.
2. Elija el carril de salida N1 y pulse **Eliminar**. La calle Norte queda solo de entrada.
3. Elija el acceso Norte y agregue un carril de entrada con **+ Mixto**.
4. En el carril N1 deje solo la izquierda (5) y en N2 solo la derecha (9(1)).

Para una calle que solo se aleja del cruce, elimine los carriles de entrada y conserve los de salida.

### Derecha canalizada

![Derecha canalizada con isla](img/guia/guia_derecha_canalizada.svg)

<!-- abrir: guia_derecha_canalizada -->

1. Elija el acceso y pulse **+ Derecha canalizada**. Si el último carril no es solo de derecha, HASIC abre uno. La isla se dibuja sola.
2. Cambie **Radio del canal de la derecha** hasta que se parezca al plano. Es el radio del bordillo; en el ejemplo, 25 m.
3. Mueva el cruce peatonal con **Lugar del cruce en la curva**: 0 es al empezar la curva y 1 al final.
4. Si el canal no tiene semáforo, marque **La derecha canalizada cede el paso**. Sale de las fases y su capacidad se calcula por
   aceptación de brechas.

Si aparece «La isla no se puede dibujar», aumente el radio o revise que el último carril sea solo de derecha.

### Ciclorutas

![Ciclorutas por el separador, junto al andén y junto a la cebra](img/guia/guia_ciclorutas.svg)

<!-- abrir: guia_ciclorutas -->

- **Por el separador.** En el acceso, marque **Cicloruta de doble sentido por el separador**. Márquela también en el acceso de enfrente
  para que las bicicletas sigan derecho, con sus grupos 43 y 44. Si solo se marca en uno, termina ahí y solo se dibuja. Con la
  cebra por mitades, suba el **Retranqueo** a 3,5 m para que los giros no pisen la plataforma.
- **Junto al andén.** En el acceso, marque **Cicloruta junto al andén de la entrada** o **de la salida**. Es solo dibujo.
- **Junto a la cebra.** En la cebra, marque **Cicloruta de doble sentido junto a la cebra**, elija el **Lado de la cicloruta** y, si
  lo tiene, **Semáforo propio para las bicicletas**. Esta sí entra en el cálculo.
- **Carril de bicicletas en la calzada.** En el acceso, **+ Bici** en la entrada y en la salida.

El volumen de bicicletas que usan carril propio va en la tabla **Bicicletas en carril bici** de **Volúmenes**.

### BRT y calzada lateral

![Carriles BRT en el centro y calzadas laterales](img/guia/guia_brt_y_lateral.svg)

<!-- abrir: guia_brt_y_lateral -->

1. En el acceso Norte pulse **+ BRT** en la entrada y en la salida. Quedan junto al eje.
2. Agregue un carril mixto más en la entrada y otro en la salida.
3. Elija el último carril de la entrada y escriba 2 en **Separador antes del carril**. Repita en el último de la salida. Desde
   ese carril hacia el andén queda la calzada lateral.
4. Reparta los movimientos: N2 con izquierda y directo, N3 con directo y derecha. El BRT (N1) lleva solo el directo.
5. Repita en el Sur y escriba los buses en la tabla **Buses BRT**.

Un giro desde la calzada central que corta la lateral con el mismo verde es un incumplimiento. Pase ese giro a la calzada contigua. Si
un directo entra por dos carriles, la salida de enfrente necesita dos.

### Cruce en ángulo y quinto acceso

![Cinco accesos en ángulo](img/guia/guia_cruce_irregular.svg)

<!-- abrir: guia_cruce_irregular -->

1. Si toda la malla está girada, escriba los grados en **Girar toda la intersección** y pulse **Girar**. En el ejemplo, 20.
2. Gire el acceso que no coincide: arrastre su círculo azul o escriba el **Ángulo**. En el ejemplo, el Este queda en 5.
3. Agregue el quinto acceso con clic derecho en el terreno, **Agregar acceso a 60°**, o con **+ Acceso** en Elementos.
4. Si dos vías enfrentadas no están alineadas, corra una con **Desplazamiento lateral**.

Debe haber al menos 30° entre accesos vecinos, y un acceso no puede pasar al otro lado de su vecino. Un acceso nuevo toma primero los nombres
N, S, E u O que estén libres, porque así conserva los códigos del 1 al 10. Para que sea una diagonal (NE, SE, SO o NO),
agréguelo a 45° del eje y gírelo después.

### Glorieta

![Glorieta con semáforos en las cebras y avenida por el centro](img/guia/guia_glorieta_cebras.svg)

<!-- abrir: guia_glorieta_cebras -->

1. **Archivo**, **Nueva glorieta, 2 carriles por sentido**. También hay una básica y una miniglorieta. Para convertir un cruce, use
   **Tipo** en Parámetros.
2. Haga clic en el centro. Escriba primero **Radio de la isla central** y **Carriles del anillo**, y después agregue carriles a los
   accesos: si no caben alrededor del anillo, HASIC rechaza el cambio y lo dice.
3. Elija **Semáforos**: por acceso, por carril, parcial, sin semáforos o **Solo en las cebras**.
4. Si una avenida la atraviesa, escójala en **Avenida por el centro**.
5. En una cebra, cambie **Distancia al anillo** y pulse **Igualar en todos los accesos**. La línea de parada y los semáforos se
   mueven con la cebra.

Revise el **Diagnóstico**: una isla pequeña, un anillo ancho o radios cortos incumplen las medidas del INVIAS.

## 5. Datos de cada elemento

La columna **Qué cambia** dice el efecto en el cálculo. «Solo revisión» quiere decir que el dato no mueve los tiempos, pero el diagnóstico
lo compara con la norma.

### Acceso

| Dato | Al empezar | Qué cambia |
|---|---|---|
| Ángulo | N, S, E y O | Recorridos, puntos de conflicto y entretiempos |
| Longitud | 45 m | Solo revisión: avisa si la cola no cabe |
| Ancho de la entrada, Ancho de la salida | La suma de los carriles | Reparte el ancho entre los carriles |
| Desplazamiento lateral | 0 | Recorridos, puntos de conflicto y entretiempos |
| Velocidad | 50 km/h | El amarillo: 3 s hasta 50 km/h, 4 s hasta 60 y 5 s por encima. También la norma que se revisa |
| Pendiente | 0 % | La capacidad: 3 % menos por cada 1 % de subida |
| Radio de esquina | 6 m | El recorrido de la derecha, su capacidad y los entretiempos |
| Radio de entrada y Radio de salida | 30 y 40 m | Solo en glorietas: recorridos y revisión INVIAS |
| Izquierda | La general, de Parámetros | Si avanza con el directo de enfrente o necesita fase aparte |
| Tipo de llegada | 3 | La demora. 1: los grupos llegan en rojo; 3: al azar; 5: llegan en verde, por una onda verde |
| Cola inicial por carril | 0 | La demora y la cola. Es la que ya espera al empezar los 15 minutos |
| Saturación de la intersección anterior | 0 | La demora: baja si el semáforo anterior dosifica las llegadas. 0 si está aislada |
| Estacionamiento junto al carril derecho, Maniobras de estacionamiento | No, 0 | La capacidad del último carril mixto, solo con la saturación ajustada |
| Buses que paran junto al carril derecho | 0 | Lo mismo, por los paraderos a menos de 76 m de la línea |

Los seis últimos están en **Operación: llegadas, colas y paraderos**. Con los valores iniciales no cambian nada.

### Carril

| Dato | Al empezar | Qué cambia |
|---|---|---|
| Tipo | Mixto | El usuario que lo usa. BRT y bicicletas tienen su propio semáforo |
| Ancho | 3,30 m | Recorridos, longitud de la cebra y entretiempos. La capacidad, solo con la saturación ajustada |
| Movimientos | Todos | Los grupos semafóricos, las fases y el ciclo |
| Longitud | La del acceso | Si es menor, el carril nace más cerca. La capacidad no se reduce por esa longitud |
| Separador antes del carril | 0 | Abre una calzada lateral. Desde 1,80 m sirve de refugio |

Un movimiento marcado en un carril recibe verde aunque su volumen sea cero. Desmarque los que estén prohibidos.

### Cebra

| Dato | Al empezar | Qué cambia |
|---|---|---|
| Ancho | 2 m | Distancias de despeje y revisión. El mínimo del Manual es 2 m, y crece con más de 500 peatones por hora |
| Longitud | Medida sobre el dibujo | El verde mínimo y el despeje de los peatones |
| Cruzar por mitades | No | Cada mitad tiene su código, su semáforo y su tiempo |
| Cicloruta junto a la cebra | No | Agrega el cruce de bicicletas |
| Retranqueo | 2 m | Distancias de despeje y entrada, y con ellas los entretiempos |
| Volumen peatonal | 0 | Revisión del ancho. Con la saturación ajustada, también la capacidad de las derechas que ceden a esos peatones |
| Caras peatonales | 2 | Solo revisión |

### Separador

| Dato | Al empezar | Qué cambia |
|---|---|---|
| Sirve de refugio peatonal | No | Divide la cebra si mide 1,80 m o más y la cubre de borde a borde |
| Ancho | 2 m | Corre los carriles y alarga los recorridos |
| Posición longitudinal, Longitud | Según el caso | Si cubre la cebra y si lo pisan los giros |
| Espacio entre calzadas | El ancho del separador | Si es mayor, el separador se puede correr sin invadir carriles |

### Línea de parada y semáforos

| Dato | Al empezar | Qué cambia |
|---|---|---|
| De la cebra a la línea | 1,20 m | De la línea parten las distancias de despeje y de entrada |
| Ancho de la línea | 0,50 m | Solo revisión |
| Cabezas para carriles mixtos | 2 | Solo revisión: dos, y una más por cada carril que pase de dos |
| De la línea al semáforo | 0 | Solo revisión: el Manual pide 3 m o más |
| Cabeza, al eje | Lugar usual | Solo el dibujo |
| Distancia de la señal SP-23 | 80 m | Solo revisión. Déjela vacía si no hay señal |

### Isla

Agréguela con clic derecho en el sitio, o con **+ Isla**, **+ Separador** o **+ Refugio** en Elementos. Puede ser rectangular, en ojiva,
triangular, circular o de **Polígono libre**, que se ajusta vértice por vértice. Si tiene **Acceso asociado**, se mueve y gira con él.

Un **Refugio** o una **Isla** que cubre la cebra la divide en tramos y cambia los tiempos peatonales. En los demás casos solo se revisa que no
invada carriles ni recorridos.

### Glorieta: isla central y anillo

| Dato | Al empezar | Qué cambia |
|---|---|---|
| Clase | Carretera (INVIAS) | Si una medida por debajo del INVIAS es incumplimiento o advertencia |
| Radio de la isla central | 19 m | Recorridos, entretiempos y revisión |
| Carriles del anillo y su ancho | 2 de 4,50 m | Recorridos, puntos de conflicto y capacidad |
| Semáforos | Por acceso | Los grupos semafóricos. Sin semáforos no hay ciclo |
| Avenida por el centro | Ninguna | Los directos de ese eje atraviesan la isla |
| Bicicletas | En el tráfico | Si circulan por el anillo o por una senda |
| Distancia al anillo | 20 m | Se escribe en la cebra. Mueve cebra, línea y semáforos |

## 6. Volúmenes y parámetros

### Volúmenes

Son vehículos **por hora**, por movimiento y por tipo: livianos, buses, camiones, motos y bicicletas. El **FHP** es el factor de hora
pico, entre 0 y 1. Con 1 no hay ajuste; con 0,90 la demanda sube 11 %.

Hay una tabla para los carriles mixtos, otra para **Buses BRT** y otra para **Bicicletas en carril bici**. Estas dos aparecen cuando
existen esos carriles. Si quita el único carril de un movimiento que tiene volumen, un aviso rojo lo dice y **Resolver** permite
pasarlo a otro carril.

### Parámetros

Nacen con los valores del Manual de Señalización Vial 2024, de RILSA y de los estudios citados en la
[documentación técnica](documentacion_tecnica.md). Estos son los que conviene revisar en cada estudio:

| Parámetro | Al empezar | Cuándo cambiarlo |
|---|---|---|
| Izquierda permisiva | No | Solo si la izquierda puede ceder ante el directo de enfrente. El Manual exige flecha verde en vías de doble sentido |
| Giros junto con peatones paralelos | Sí | Desactívelo para que nadie gire mientras cruzan los peatones |
| Fase peatonal exclusiva | No | Para detener todos los vehículos mientras cruzan |
| Máximo de fases | 5 | Súbalo si HASIC no encuentra una secuencia |
| Método | Webster | RILSA busca una saturación objetivo; **Ciclo fijo** usa el que usted escriba |
| Ciclo mínimo y Ciclo máximo | 60 y 200 s | El diagnóstico avisa cuando el ciclo pasa de 120 s |
| Despeje, giros cerrados | 7 m/s | El Manual fija 5 m/s con radio menor a 10 m. Con 7 aparece un incumplimiento, y es una decisión de este proyecto |
| Velocidad de entrada | 25,2 km/h | Es la del Manual. Con 40 km/h, la de RILSA, los entretiempos son más largos |
| Equivalencias | Moto 0,33; bus 2,25; camión 2,5 | Cuando tenga mediciones locales. La de las motos pesa mucho en Colombia |
| Capacidad | Radios de giro (Webster) | Escoja **Saturación ajustada (Ingeniería de Tránsito)** para que cuenten el ancho del carril, los peatones, el flujo opuesto, el estacionamiento y los paraderos. Vea [Contraste](#contraste-con-ingeniería-de-tránsito) |
| Saturación base por carril | 1650 ADE por hora de verde | Cuando la mida en campo |
| Factor del sitio | 1,00 | 0,85 en un entorno desfavorable, 1,20 en uno muy bueno |

ADE son automóviles directos equivalentes: cada tipo de vehículo convertido a automóviles.

## 7. Qué calcula HASIC

Estos valores no se escriben. Salen de los datos anteriores.

| Resultado | De qué sale | Dónde se ve |
|---|---|---|
| Recorridos de cada movimiento | Ángulos, carriles, radios, cebra y línea de parada | Dibujo, con **Trayectorias y puntos de conflicto** |
| Puntos de cruce (X), convergencia (M) y divergencia (D) | Dónde se cortan, se unen o se separan los recorridos | Conflictos |
| Grupos semafóricos | Los movimientos que comparten carril, cada cebra, el BRT y las bicicletas | Conflictos |
| Matriz de compatibilidad | Los puntos entre cada par de grupos y los permisos de Parámetros | Conflictos |
| Longitud de la cebra | La calzada dibujada, salvo que usted la escriba | Cebra |
| Amarillo | La velocidad del acceso | Planeamiento |
| Entretiempos | Las distancias medidas hasta cada punto de conflicto y las velocidades de despeje y entrada | Entretiempos |
| Todo rojo | El entretiempo entre una fase y la siguiente, menos el amarillo | Planeamiento |
| Verde mínimo y despeje peatonal | La longitud de cada tramo de la cebra | Planeamiento |
| Saturación por carril | Volúmenes en ADE, FHP, giros y pendiente | Desempeño |
| Fases y su orden | La matriz y la demora: se prueban las combinaciones y se ordenan de menor a mayor demora | Fases y Alternativas |
| Ciclo y verdes | La carga de cada fase y los tiempos perdidos | Planeamiento |
| Demora, nivel de servicio y cola | Ciclo, verdes, saturación y datos de operación | Desempeño |
| Comparación con otro método de capacidad | Las fórmulas de Ingeniería de Tránsito | Contraste |
| Cumplimiento | La geometría y los tiempos comparados con la norma, con su numeral | Diagnóstico |

El entretiempo de un par de grupos es el mayor entre todos sus puntos de conflicto:

`entretiempo = sobrepaso + (distancia hasta el punto + longitud del vehículo) / velocidad de despeje − distancia de entrada / velocidad de entrada`

Se redondea hacia arriba al segundo y nunca es menor que el amarillo más 1 s. La pestaña **Entretiempos** muestra debajo de la matriz
las distancias y tiempos del punto que rige en cada par.

### Contraste con Ingeniería de Tránsito

La pestaña **Contraste** aplica al plan elegido las fórmulas del libro «Ingeniería de Tránsito. Fundamentos y aplicaciones», de Cal y
Mayor y Cárdenas (9.ª edición). Solo compara: no cambia el plan.

| Tabla | Para qué sirve |
|---|---|
| Las mismas fases con los dos métodos de capacidad | Ciclo, verdes y demora que daría cada método con esas fases, el ciclo óptimo y el intervalo de 75 a 150 % donde la demora aumenta poco |
| Flujo de saturación por carril | Cuánto quita o agrega cada factor: ancho, pendiente, estacionamiento, buses y giros |
| Intervalo de cambio por acceso | Amarillo y todo rojo del libro frente a los entretiempos de HASIC. Una diferencia negativa indica que el libro pide más tiempo |
| Cola en un ciclo promedio | Cuándo se disipa la cola, qué parte de los vehículos se detiene y cuánto mide la cola |
| Demora por acceso | La demora y el nivel de servicio de cada acceso |

Los dos métodos parten de la misma **Saturación base por carril**. En la saturación ajustada:

- El ancho resta 4 % por debajo de 3,05 m y suma 4 % por encima de 3,93 m.
- La derecha equivale a 1,18 automóviles que siguen de frente sin peatones, y a 2,14 con 800 peatones por hora o más en la cebra de salida.
- La izquierda que cede equivale a entre 1,1 y 15 automóviles, según el flujo y los carriles de enfrente. Con fase propia equivale a 1,05.
- **Equivalencia, izquierda opuesta** no se usa, porque la reemplaza esa tabla.

Si quiere usar la saturación ajustada en el plan, cámbiela en **Parámetros**. Los entretiempos siguen saliendo del Manual y de RILSA con
los dos métodos.

### Lo que se dibuja y no se calcula

- La cicloruta junto al andén.
- La posición de lado de los semáforos.
- Una isla que no toca cebras, carriles ni recorridos.

### Lo que HASIC no tiene en cuenta

- El ancho del carril, los peatones, el estacionamiento y los paraderos, si la capacidad se calcula por radios de giro. Use la saturación
  ajustada.
- El efecto de los peatones sobre la izquierda, con ninguno de los dos métodos.
- El pavimento, la visibilidad y el tipo de zona. Use **Factor del sitio**; el libro propone 0,90 en el centro de una ciudad.
- La coordinación con semáforos vecinos y los controles accionados.

## 8. Antes de dar por bueno un resultado

1. El dibujo se parece al plano: compare ángulos, anchos y cebras con **Medir**.
2. Cada carril tiene solo los movimientos que de verdad se permiten.
3. Los volúmenes son de la misma hora y ningún aviso rojo habla de movimientos sin carril.
4. En **Diagnóstico**, cada «No cumple» se corrigió o tiene una explicación que usted acepta.
5. En **Entretiempos**, las distancias del punto que rige son razonables para el sitio.
6. En **Desempeño**, ningún carril pasa de 0,90 de saturación, o se sabe por qué.
7. Ya en la calle, los entretiempos se verifican en campo antes de dejar el plan en operación.

## 9. Problemas frecuentes

| Qué pasa | Qué hacer |
|---|---|
| «Isla en la trayectoria» | Aumente el **Retranqueo** de la cebra y aleje el separador con **Posición longitudinal** |
| «Isla sobre un carril» | Angoste la isla o amplíe **Espacio entre calzadas** |
| «Debe haber al menos 30° hasta el acceso…» | Gire primero el vecino, o use **Girar toda la intersección** |
| No aparece un movimiento para marcar | El acceso de destino no tiene carril de salida. Agréguelo |
| «El movimiento entra por 2 carriles y la salida tiene 1» | Agregue un carril de salida enfrente o quite el movimiento de un carril |
| El ciclo sale muy largo, o el nivel es F | Mire en **Desempeño** el carril más cargado. Repartir movimientos o separar la izquierda suele bajar más el ciclo que cambiar parámetros |
| «Ninguna secuencia cumple los mínimos» | Suba **Máximo de fases** |
| «Hay cambios sin recalcular» | Espere un momento o pulse **Recalcular ahora** |
| Una ventana pregunta por movimientos sin carril | Elija qué hacer con cada uno. **Cancelar** deja todo como estaba |
| La glorieta no acepta un carril o un acceso | No cabe alrededor del anillo. Aumente el radio de la isla central |

## 10. Guardar, informar y llevar a Vissim

- **Guardar archivo** baja un `.json` que se abre en cualquier equipo con HASIC. Guarde uno por cruce y por periodo.
- **Informe PDF** y **Excel** exportan el plan escogido en **Plan**, con capacidad, demoras y diagnóstico.
- **Planeamiento PDF** exporta el mismo plan en seis hojas, en el orden de los planeamientos de Bogotá: ficha, mapa, matriz de conflictos,
  matriz de tiempos intermedios, programa y fases. El número externo y la dirección salen del **Nombre**, por ejemplo
  «1234 KR 10 x CL 20»; el **Analista**, la **Fecha** y el **Periodo** se escriben en **Proyecto**. Es un borrador, sin escudos ni firmas.
- **Vissim .sig** exporta el programa de señales para tiempo fijo, con la matriz de entretiempos. La pestaña **Vissim** muestra
  el número de cada grupo y permite completar un `.sig` que ya tenga. La red y las cabezas se dibujan en Vissim.
  Si usa HASIC como página de claude.ai, el archivo baja como `.sig.txt`: quítele el `.txt` final al nombre antes de abrirlo en Vissim.

Las fórmulas, sus fuentes y los límites están en la [documentación técnica](documentacion_tecnica.md) y en las
[reglas de los conflictos](reglas_conflictos_v2.md).
