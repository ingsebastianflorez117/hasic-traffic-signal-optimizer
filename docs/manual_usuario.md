# Manual de usuario

## 1. La ventana

A la izquierda se ingresan los datos y a la derecha se ven el dibujo y los resultados. HASIC
recalcula solo, menos de un segundo después de cada cambio. La línea superior resume el plan elegido o
explica qué dato impide calcular.

![Ventana principal](img/dibujo.png)

### Versión web

Descargue `web/hasic.html` y ábralo con doble clic. No hay que instalar nada, funciona sin internet y
calcula lo mismo que la versión de escritorio. Cambia esto:

- Los movimientos de cada carril se marcan también en la pestaña **Acceso**. En pantallas táctiles, el
  toque sostenido reemplaza al clic derecho.
- Lo que edita queda guardado en ese navegador y reaparece al volver. Para conservar una copia o
  llevarla a otro equipo use **Archivo > Guardar archivo**.
- Abrir un archivo o empezar una intersección nueva se puede deshacer.

## 2. Dibujar la intersección

El programa abre con un cruce de cuatro accesos. Cada acceso lleva el nombre del lado **desde el que
llega** el tránsito.

| Para | Haga esto en el dibujo |
|---|---|
| Elegir un acceso | Clic sobre la vía |
| Cambiar anchos, separador, cebra o línea de detención | Arrastre los cuadros azules |
| Girar un acceso | Arrastre el círculo azul (pasos de 5°) |
| Agregar o quitar carriles, cebra o acceso | Clic derecho sobre la vía |
| Cambiar los movimientos de un carril | Clic derecho sobre ese carril |
| Agregar un acceso o una isla | Clic derecho fuera de la calzada |
| Acercar y desplazar | Rueda del ratón; arrastrar el fondo |
| Deshacer y rehacer | Ctrl+Z y Ctrl+Y |

Los mismos datos se pueden escribir con precisión en la pestaña **Acceso**. Ahí también están la
velocidad, la pendiente, el número de caras de semáforo y la distancia de la señal SP-23.

Una intersección en T se obtiene quitando un acceso. Una vía de un solo sentido se obtiene dejando
en cero los carriles de salida, o quitando los de entrada.

Las islas adicionales se dibujan, pero no cambian las trayectorias ni los tiempos.

### Cruces peatonales

Defina el ancho de la cebra, el volumen y si el separador sirve de refugio. La longitud se mide
sobre el dibujo; desactive **Medir la longitud sobre el dibujo** para escribir la de campo.

## 3. Volúmenes

La pestaña **Volúmenes** tiene una fila por movimiento, con el código usado en Colombia:

| Movimiento | Desde N | Desde S | Desde O | Desde E |
|---|---|---|---|---|
| Directo | 1 | 2 | 3 | 4 |
| Izquierda | 5 | 6 | 7 | 8 |
| Derecha | 9(1) | 9(2) | 9(3) | 9(4) |
| Giro en U | 10(1) | 10(2) | 10(3) | 10(4) |
| Peatones que cruzan el acceso | 21 | 22 | 23 | 24 |

Ingrese vehículos por hora por tipo y el factor de hora pico (FHP) de cada movimiento. Puede copiar
un bloque en Excel, seleccionar la primera celda y pegarlo con Ctrl+V.

## 4. Parámetros

Los valores iniciales son los de las fuentes citadas en la
[documentación técnica](documentacion_tecnica.md). Los que más cambian el resultado son:

- **Izquierda permisiva.** Desactivada, cada izquierda queda protegida del directo opuesto.
  Activada, puede avanzar junto con él y ceder el paso. El Manual 2024 no lo permite en vías de
  doble sentido, y el diagnóstico lo marca como incumplimiento.
- **Velocidad de entrada.** 25,2 km/h, la del Manual. Con 40 km/h, la de RILSA, los entretiempos
  son más largos.
- **Despeje, giros cerrados.** 7 m/s. El Manual fija 5 m/s para radios menores a 10 m, así que el
  diagnóstico marca un incumplimiento mientras no lo cambie a 5.
- **Calcular el despeje de las bicicletas.** Alarga los entretiempos de los movimientos que tienen
  bicicletas. Desactívelo solo si los ciclistas tienen semáforo propio.
- **Giros junto con peatones paralelos.** Permite que quien gira ceda el paso a los peatones.
- **Fase peatonal exclusiva.** Reserva una fase con todos los vehículos en rojo.
- **Método de ciclo.** Webster, RILSA con saturación objetivo, o un ciclo fijo. Los dos primeros
  ajustan el ciclo a la demanda, entre 60 y 200 s. El diagnóstico avisa cuando pasa de 120 s.
- **Equivalencias y saturación base.** Reemplácelas por mediciones locales cuando las tenga. La
  equivalencia de motos pesa mucho en Colombia.

## 5. Leer los resultados

| Pestaña | Qué contiene |
|---|---|
| Diagnóstico | Requisitos que se cumplen y que no, con su fuente |
| Conflictos | X exige fases separadas; P se permite cediendo el paso |
| Entretiempos | La fila despeja y la columna entra; debajo, el cálculo que rige |
| Fases | Movimientos de cada fase y diagrama de tiempos |
| Planeamiento | Verde, amarillo, todo rojo y rojo por fase y por grupo |
| Desempeño | Capacidad, saturación, demora, nivel de servicio y cola por carril |
| Alternativas | Hasta cinco secuencias, ordenadas por demora, y el plan existente |

El selector **Plan** cambia el plan que muestran todas las pestañas y el que se exporta.

![Fases](img/fases.png)

Los movimientos que comparten un carril forman un solo grupo semafórico, por ejemplo `1-9(1)`. En
el diagrama de fases, la línea discontinua marca un giro que cede el paso.

El verde peatonal termina antes que el vehicular y sus últimos 2 segundos son intermitentes. Lo que
sigue, en rojo claro, es el despeje: el semáforo peatonal ya está en rojo y quien venía cruzando
termina.

## 6. Diagnosticar el plan que opera hoy

En **Plan existente**, agregue una fila por fase con sus movimientos separados por comas y sus
tiempos. HASIC revisa si hay movimientos en conflicto con verde simultáneo, entretiempos cortos,
verdes insuficientes y carriles saturados, y lo compara con las alternativas.

Incluya siempre juntos los movimientos que comparten carril.

## 7. Validar el cumplimiento normativo

1. Abra **Diagnóstico**. Lo que no cumple aparece primero.
2. Corrija el dato en **Acceso** o en el dibujo y vuelva a mirar.
3. Cada requisito cita su numeral del Manual 2024. Si dice «el Manual 2024 no fija este valor»,
   viene de RILSA.
4. Revise en **Entretiempos** que las distancias So y Se correspondan a la intersección real.
5. Una vez instalado el plan, compruebe los entretiempos en campo, como pide RILSA 2.5.4.

## 8. Guardar y exportar

Los archivos guardados con la primera versión se abren, pero conservan los parámetros de entonces. El
diagnóstico señala los que son menos exigentes que el Manual.

**Archivo** permite guardar la intersección en un archivo `.json` y exportar el plan elegido a PDF o
Excel. El Excel incluye el cálculo de entretiempos de todos los puntos de conflicto.

### Planeamiento en PDF

El botón **Planeamiento PDF** guarda el plan elegido con las hojas y los nombres que usan los planeamientos de
Bogotá. El **Informe PDF**, con la capacidad, las demoras y el diagnóstico, sigue igual.

| Hoja | Contenido |
|---|---|
| 1 | Ficha y grupos de señales |
| 2 | Mapa: el dibujo a escala con el número de cada grupo |
| 3 | Matriz de conflictos (MC) |
| 4 | Matriz de tiempos intermedios (MI) |
| 5 | Programa de señales (PS): barras por grupo, TVI, TVF, TFD, RES y fases |
| 6 | Fases |

TVI es el inicio del verde; TVF, su final; TFD, su duración; RES, los segundos por encima del verde mínimo.
El número externo y la dirección salen del nombre: "3290 KR 81A x CL 59 S" es el externo 3290. El encargado,
la fecha y el periodo se escriben en **Proyecto**.

No lleva escudos, firmas ni vistos buenos, y cada hoja dice que es un borrador. Tampoco lleva los programas de conexión
y desconexión, los horarios ni los detectores, porque HASIC no los calcula. El programa es uno, el del periodo
calculado: para otros periodos se cambian los volúmenes y se exporta de nuevo.

### Programa de señales para Vissim (.sig)

El botón **Vissim .sig** guarda un archivo para el control de tiempo fijo de PTV Vissim con:

- Un grupo de señales por grupo semafórico, con el código del planeamiento: 1, 5, 91 (derecha 9(1)), 21, 31,
  41. Si hay BRT, 1A es el mixto y 1B el BRT.
- Un programa por alternativa. El plan elegido en el resumen queda como programa 1.
- La matriz de entretiempos, asignada a todos los programas. Los pares que se permiten cediendo el paso no
  llevan entretiempo.
- El verde mínimo y los tiempos fijos: amarillo calculado, el rojo y amarillo de los parámetros (2 s si
  está en cero, y nunca más que el todo rojo disponible) y 2 s de verde intermitente al final del verde peatonal.

La pestaña **Vissim** muestra el número de cada grupo de señales, que es el que se asigna a las cabezas en la
red. Las cabezas, los detectores y la red se dibujan en Vissim: el `.sig` no los contiene.

**Abrir .sig existente**, en la misma pestaña, recibe un archivo que ya se tenga. HASIC empareja los grupos
por su código, lista los tiempos que no alcanzan el entretiempo o el verde mínimo calculado, y
**Guardar .sig completado** devuelve el archivo con la matriz agregada. Los programas originales no cambian. Si
los grupos coinciden uno a uno, lleva además el plan elegido. Los grupos de otra intersección, los sonoros y
los de protección se conservan sin entretiempo. El archivo abierto no se guarda con la intersección.

Las diferencias dependen de la geometría, las velocidades y los movimientos permitidos del dibujo. Confírmelas
antes de concluir que un programa incumple.

## 9. Mensajes frecuentes

| Mensaje | Qué hacer |
|---|---|
| La demanda supera la capacidad | Agregue carriles o revise los movimientos por carril |
| El ciclo teórico se limitó | El plan funciona cerca de la capacidad; revise la saturación por carril |
| No hay carril de salida por… | Agregue un carril de salida o quite ese movimiento |
| Ninguna secuencia cumple los mínimos | Aumente el máximo de fases en Parámetros |

## 10. Intersección compleja (editor geométrico)

Solo en la versión web. Se abre con el botón **Intersección compleja** de la barra superior. Cada modo
guarda su propio proyecto, así que puede pasar de uno a otro sin perder nada. Al abrir un archivo, HASIC
elige el modo que le corresponde.

El botón **Guía** abre la [guía de uso](guia_de_uso.md), con procedimientos paso a paso, ejemplos que se abren y la lista
de lo que se ingresa y lo que se calcula. Este capítulo es el resumen de los controles.

Lo que dibuja cambia el proyecto, y el proyecto cambia los conflictos, las fases y el ciclo.

Haga clic en un acceso, carril, cebra, separador o isla, o elíjalo en **Elemento** o en la lista de la pestaña
**Elementos**. Sus números aparecen siempre arriba del panel, en cualquier pestaña.

| Para | Haga esto |
|---|---|
| Cambiar el ángulo de un acceso | Arrastre el círculo azul de la vía, o escríbalo. El ajuste al arrastrar es de 1, 5 o 15° |
| Agregar un acceso | Clic derecho en el terreno, o **+ Acceso** en Elementos. Máximo seis; se cambia en Parámetros, hasta ocho |
| Girar toda la intersección | Escriba los grados en **Girar toda la intersección**, en Elementos, y pulse **Girar** |
| Quitar un acceso | Clic derecho en la vía, o **Eliminar acceso** |
| Agregar un carril mixto, BRT o bici | Clic derecho en la vía, o los botones **+** del acceso |
| Cambiar tipo, sentido o movimientos de un carril | Clic derecho en el carril, o elíjalo y use el panel |
| Cambiar anchos, longitud o cebra | Arrastre los cuadros azules, o escriba el número |
| Agregar un separador o un refugio a un acceso | Clic derecho en la vía, o **+ Separador** en el acceso y **+ Refugio** en la cebra |
| Agregar una isla suelta | Clic derecho donde la quiere |
| Mover una isla, un separador o un refugio | Arrástrelo, o escriba su posición longitudinal y lateral. El ajuste va de 0,05 a 1 m |
| Cambiar su largo, ancho o ángulo | Arrastre sus cuadros y su círculo, o escriba los números |
| Dar forma libre a una isla | Elija **Polígono libre** y arrastre sus vértices |
| Crear una glorieta | **Archivo**, **Nueva glorieta**, o **Nueva glorieta básica** con un carril por sentido, o **Nueva miniglorieta**. Para convertir un cruce: Parámetros, **Tipo** |
| Cambiar la isla central, el anillo o los semáforos de la glorieta | Clic en el centro, y use el panel. El cuadro azul cambia el radio |
| Mover un semáforo o la línea de parada | Arrástrelo. A lo largo de la vía se mueven juntos y cambian los entretiempos; de lado solo se mueve el semáforo. En una glorieta también va la cebra |
| Medir | Botón **Medir**: clic en A y clic en B |
| Hacer que un carril empiece a mitad del acceso | Elija el carril y escriba su **Longitud** |
| Ver las X, las M y las D | Marque **Trayectorias y puntos de conflicto** |

- **Cebra por mitades.** En la cebra, marque **Cruzar por mitades**: la entrada (21 a 24) y la salida (31 a 34) quedan con
  semáforo y tiempos propios. Si falta el refugio, se crea.
- **Cicloruta junto a la cebra.** Se marca en la cebra. Pasa con los peatones o con semáforo propio, y va del lado del
  cruce o del lado de la línea de parada.
- **Derecha canalizada.** En el acceso, **+ Derecha canalizada** abre el carril si hace falta y dibuja el canal con su isla.
  Si hay dos carriles solo de derecha, los dos van por el canal. El cruce peatonal del canal se puede correr por la curva o
  quitar, y el canal puede ceder el paso. También funciona en una glorieta.
- **Cicloruta por el separador.** En el acceso, márquela: pone un carril de bicicletas por sentido, juntos, con verde a cada
  lado. Si el acceso de enfrente también la tiene, las bicicletas siguen derecho con sus grupos (41 y 42, o 43 y 44). Si no,
  la cicloruta termina ahí y solo se dibuja.
- **Cicloruta junto al andén.** Se marca en el acceso, del lado de la entrada o de la salida, y se une con los cruces de
  bicicletas de las esquinas. No cambia el cálculo.
- **Desplazamiento lateral.** Corre todo el acceso, para vías que no quedan enfrentadas.
- **Calzada lateral.** En un carril, **Separador antes del carril** lo aparta de los demás con un separador.
- **Izquierda.** En cada acceso se elige permitida, protegida o la general de Parámetros.
- **Glorieta.** **Semáforos: Solo en las cebras** detiene entradas y salidas ante cada cebra. **Avenida por el centro** hace
  que los directos de dos accesos opuestos atraviesen la isla.
- Un refugio de 1,80 m o más que cubre la cebra de borde a borde la divide. La longitud pasa a leerse por
  tramos, por ejemplo `4.0 × (9.4 + 9.4) m`, y cambian el verde mínimo y el despeje.
- Si un carril reúne cuatro movimientos o más, aparece una advertencia arriba de los resultados y en el
  carril. Agregue carriles y reparta los movimientos.
- Una isla no puede quedar fuera de la intersección.
- Una isla que invade un carril aparece en el diagnóstico como «No cumple». Para correr un separador sin
  invadir, amplíe el **Espacio entre calzadas**.
- **Volúmenes** tiene una tabla por usuario.
- Al eliminar un carril o un acceso, cambiar su tipo o quitar un movimiento, una ventana lista los movimientos que se
  quedan sin carril, con su volumen. En cada uno elija eliminarlo, pasarlo a otro carril o sumar su volumen a otro
  movimiento. En BRT y bici lo usual es eliminar; también puede conservarlos por carril mixto. **Deshacer** lo
  devuelve todo en un paso.
- Si un volumen no tiene carril, un aviso rojo lo dice y **Resolver** abre la misma ventana.
- Cada cambio recalcula todo, y la línea bajo el resumen dice qué cambió. Mientras llega el resultado nuevo, un aviso
  amarillo indica que los números son de antes.
- El número rojo de **Incumplimientos** abre el Diagnóstico con solo los «No cumple».
- **Desempeño** explica el nivel de servicio y desglosa la demora por carril, fase y movimiento.
- En la glorieta, los semáforos van **Por acceso**, **Por carril** o en modo **Parcial**: los accesos que desmarque
  ceden el paso. Con **Sin semáforos** ceden todos: no hay ciclo ni fases, y **Desempeño** da la capacidad por
  brechas, la demora y el nivel de cada entrada.
- **Clase** es **Carretera (INVIAS)** o **Urbana o miniglorieta**. En la primera, cada medida por debajo de la
  tabla 6.5 del INVIAS es un incumplimiento, con su valor y su mínimo; en la segunda es una advertencia. Los radios de
  entrada y salida están en cada acceso.
- **Bicicletas** elige si van en el tráfico o por una senda aparte. La senda la usan las que entran por un carril bici.
- **Distancia al anillo** está en la cebra, en la línea de parada y en los semáforos de cada acceso, y es el mismo dato:
  va del anillo a la cebra, y los otros dos se mueven con ella. Nace en 20 m. **Igualar en todos los accesos** la copia a
  los demás. También se arrastra en el dibujo. **De la cebra a la línea** es otra medida, de 1,20 m o más.
- **Último cambio**, bajo los resultados, dice cuánto se movió el conjunto y qué entretiempos, ciclo, demora y advertencias
  cambiaron. **Diagnóstico** separa la geometría del INVIAS de la operación y lista lo que apareció o desapareció.
- **Conflictos** lista cada X, M y D con sus movimientos y usuarios. El PDF y el Excel incluyen esa tabla.
- **Red / JSON** muestra las intersecciones y el proyecto completo, y permite editarlo, validarlo, importarlo y
  exportarlo. Los cambios solo entran con **Aplicar cambios**, y si hay un error dice cuál es. Está descrito en el
  [esquema JSON 2.0](esquema_json_v2.md).
- Este modo no diagnostica el plan que opera hoy.

### Medir

**Medir** da la distancia entre dos puntos y sus componentes Δx y Δy, en metros. La regla se ajusta cada 0,25 m o 1 m, o
sin ajuste, y con **Imán a bordes y vértices** toma los bordes del dibujo. **Encadenar** suma tramos seguidos; Esc termina.
**Medir un elemento** da de una vez el radio de la isla central, el anillo, un carril, un separador, una cebra o la
distancia entre semáforos. **Limpiar mediciones** las borra. Las mediciones no se guardan ni cambian el cálculo.
