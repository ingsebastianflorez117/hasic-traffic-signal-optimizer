'use strict';
// Inspector numérico: siempre muestra los datos del elemento elegido en el dibujo o en la lista.
const CRUCE = ['intersections', 0];
const TIPO_CARRIL = {mixed: 'Mixto', brt: 'BRT (rojo)', bici: 'Bicicleta (azul)'};
const CLASE_ISLA = {island: 'Isla', separator: 'Separador', refuge: 'Refugio peatonal'};
const FORMA_ISLA = {rectangle: 'Rectangular', ogive: 'Ojiva', triangle: 'Triangular', circle: 'Circular', polygon: 'Polígono libre'};
const SENTIDO = {in: 'entrada', out: 'salida'};
const cruce = () => est.inter.intersections[0];
const accesoActual = () => cruce().accesses[est.indice];
const rutaAcceso = (...x) => [...CRUCE, 'accesses', est.indice, ...x];
const rutaIsla = (i, ...x) => [...CRUCE, 'islands', i, ...x];
const nombreAcceso = a => est.accesos.find(([k]) => k === a)[1];
const tieneSeparador = a => a.splitter_island.enabled && new Set(a.lanes.map(c => c.direction)).size === 2;
const mismaSel = sel => JSON.stringify(sel) === JSON.stringify(est.sel);

// Número que no se escribe directo en el JSON, sino con una operación. `de` es su ruta en `est`.
const numOp = (titulo, de, min, max, dec, unidad, op, ayuda = '') => {
  const id = `o-${op.join('-')}`;
  return `<div class="campo"><label for="${id}">${titulo}${ayuda ? `<small>${ayuda}</small>` : ''}</label><div class="valor">
    <input id="${id}" inputmode="decimal" autocomplete="off" data-numop='${JSON.stringify({de, min, max, dec, op})}'><span>${unidad}</span></div></div>`;
};
// Lista que ejecuta una operación con el valor elegido.
const listaOp = (titulo, id, op, opciones, valor) => `<div class="campo"><label for="${id}">${titulo}</label><select id="${id}" data-opsel='${JSON.stringify(op)}'>${
  Object.entries(opciones).map(([v, t]) => `<option value="${v}"${v === valor ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></div>`;
const irA = (titulo, ...sel) => `<button data-sel='${JSON.stringify(sel)}'>${esc(titulo)}</button>`;

// Todos los elementos, agrupados por acceso: [grupo, [[selección, rótulo, clase], ...]].
function elementos() {
  const grupos = cruce().accesses.map(a => [nombreAcceso(a.id), [
    [['acceso', a.id], `Acceso ${a.id}`, ''],
    ...a.lanes.map(c => [['carril', a.id, c.direction, c.index], `Carril de ${SENTIDO[c.direction]} ${a.id}${c.index + 1}`, `tipo-${c.type}`]),
    ...(a.crosswalk.enabled ? [[['cebra', a.id], `Cebra ${a.id}`, '']] : []),
    ...(a.lanes.some(c => c.direction === 'in') ? [[['linea', a.id], `Línea de parada ${a.id}`, '']] : []),
    ...(est.cabezas[a.id].length ? [[['semaforos', a.id], `Semáforos ${a.id}`, '']] : []),
    ...(tieneSeparador(a) ? [[['separador', a.id], `${a.splitter_island.refuge ? 'Separador con refugio' : 'Separador'} ${a.id}`, '']] : []),
  ]]);
  if (cruce().roundabout) grupos.unshift(['Glorieta', [[['anillo'], 'Isla central y anillo', '']]]);
  const islas = cruce().islands.map((x, i) => [['isla', i], `${CLASE_ISLA[x.kind]} ${x.id}`, '']);
  return islas.length ? [...grupos, ['Islas', islas]] : grupos;
}

const camposDeForma = (r, forma) =>
  (forma === 'circle' ? num('Radio', r('radius_m'), 0.1, 60, 2, 'm') :
    num('Longitud', r('length_m'), 0.2, 500, 2, 'm') + num('Ancho', r('width_m'), 0.2, 30, 2, 'm') +
    num('Ángulo', r('angle_deg'), -360, 360, 1, 'grados', 'Respecto al eje del acceso, en sentido antihorario') +
    (forma === 'rectangle' ? num('Radio de las esquinas', r('radius_m'), 0, 30, 2, 'm') : ''));
const camposDePosicion = r =>
  num('Posición longitudinal', r('station_m'), -100, 500, 2, 'm', 'Del borde del cruce, donde empieza el acceso, al centro') +
  num('Desplazamiento lateral', r('lateral_m'), -50, 50, 2, 'm', 'Desde el eje; positivo hacia la entrada');

const MODO_SEMAFORO = {per_access: 'Por acceso', per_lane: 'Por carril', partial: 'Parcial', yield: 'Sin semáforos', crosswalk: 'Solo en las cebras'};
const CLASE_GLORIETA = {conventional: 'Carretera (INVIAS)', mini: 'Urbana o miniglorieta'};
const TRATO_BICI = {mixed: 'En el tráfico', segregated: 'Senda aparte'};
const MODELO_CAPACIDAD = {hcm2010: 'HCM 2010', hcm6: 'HCM 6'};
// En una glorieta, la cebra, la línea de parada y los semáforos se mueven juntos: su distancia al anillo es un solo dato.
function distanciaAlAnillo(a) {
  const conCebra = accesoActual().crosswalk.enabled;
  if (!est.distancias[a]) return '';
  return num('Distancia al anillo', rutaAcceso(conCebra ? 'crosswalk' : 'stop_line', 'offset_m'), conCebra ? 1 : 0, 80, 2, 'm',
    conCebra ? 'Del anillo a la cebra. La línea de parada y los semáforos se mueven con ella. El Manual recomienda 20 m, o 5 m en una miniglorieta' : 'Del anillo a la línea de parada') +
    `<p id="distancias" class="suave"></p>
    <div class="fila chica">${accion('Igualar en todos los accesos', 'igualar_distancia', a)}</div>`;
}
const IZQUIERDA = {'': 'La general, de Parámetros', permissive: 'Permitida: cede al directo de enfrente', protected: 'Protegida: con su propia fase'};
const LADO_CICLO = {inner: 'Hacia el cruce', outer: 'Hacia la línea de parada'};
const CLASE_PARTE = {entrada: 'la entrada', salida: 'la salida', canal: 'el canal de la derecha', ciclo: 'bicicletas'};
const LADO_SENDA = {in: 'la entrada', out: 'la salida'};
// Cicloruta de doble sentido por el separador: el primer carril de cada sentido es de bicicletas.
const cicloCentral = x => ['in', 'out'].every(s => x.lanes.some(c => c.direction === s && c.index === 0 && c.type === 'bici'));
const conmuta = (titulo, id, op, valor) => `<label class="marca"><input type="checkbox" id="${id}" data-conmuta='${JSON.stringify(op)}'${valor ? ' checked' : ''}>${titulo}</label>`;
function camposDeCanal(a, x) {
  const r = (...k) => rutaAcceso('right_turn_channel', ...k), c = x.right_turn_channel;
  const boton = `<div class="fila chica">${accion(c ? 'Quitar el canal de la derecha' : '+ Derecha canalizada', 'canal_derecha', a, !c)}</div>`;
  if (!c) return boton;
  return num('Radio del canal de la derecha', r('radius_m'), 5, 150, 1, 'm', 'Del bordillo. La isla sale del espacio entre el canal y los demás carriles') +
    marca('La derecha canalizada cede el paso', r('yield'), 'Sin semáforo, con la señal SR-02.') +
    (x.crosswalk.enabled || c.crosswalk ? marca('Cruce peatonal en el canal', r('crosswalk'), 'Perpendicular al canal, del andén a la isla.') : '') +
    (c.crosswalk ? num('Lugar del cruce en la curva', r('crossing'), 0, 1, 2, '', '0 al empezar la curva, 0,5 en la mitad y 1 al final') : '') +
    (est.canales[a] ? '' : '<p class="mal">La isla no se puede dibujar. El último carril debe ser solo de derecha y el radio, suficiente.</p>') + boton;
}
function camposDeCiclorutas(a, x) {
  const doble = new Set(x.lanes.map(c => c.direction)).size === 2;
  return (doble ? conmuta('Cicloruta de doble sentido por el separador', 'ciclo-central', ['cicloruta_central', a], cicloCentral(x)) : '') +
    Object.entries(LADO_SENDA).map(([s, n]) => {
      const k = x.side_paths.findIndex(p => p.side === s);
      return conmuta(`Cicloruta junto al andén de ${n}`, `senda-${s}`, ['cicloruta_lateral', a, s], k >= 0) +
        (k < 0 ? '' : num('Ancho de la cicloruta', rutaAcceso('side_paths', k, 'width_m'), 1, 6, 2, 'm') +
          num('Separación de la calzada', rutaAcceso('side_paths', k, 'gap_m'), 0, 20, 2, 'm'));
    }).join('');
}
const TIPO_CRUCE = {orthogonal: 'Cruce', roundabout: 'Glorieta'};

// Pares de accesos opuestos, por donde una avenida puede atravesar la glorieta.
const ejes = () => [['N', 'S'], ['O', 'E'], ['NE', 'SO'], ['SE', 'NO']].filter(e => e.every(a => est.accesos.some(([k]) => k === a))).map(e => e.join('-'));

const FICHAS = {
  anillo() {
    const r = (...x) => [...CRUCE, 'roundabout', ...x], g = cruce().roundabout;
    return listaOp('Clase', 'clase-glorieta', ['dato_glorieta', 'kind'], CLASE_GLORIETA, g.kind) +
      num('Radio de la isla central', r('central_island_radius_m'), 3, 100, 2, 'm', 'INVIAS: diámetro de 25 m o más, es decir, radio de 12,5 m') +
      listaOp('Carriles del anillo', 'carriles-anillo', ['carriles_anillo'], {1: '1', 2: '2', 3: '3'}, String(g.ring_lanes.length)) +
      g.ring_lanes.map((c, i) => num(`Ancho del carril ${i + 1}`, r('ring_lanes', i, 'width_m'), 2.5, 8, 2, 'm', i ? '' : 'El 1 es el más cercano a la isla')).join('') +
      listaOp('Semáforos', 'modo-semaforos', ['modo_semaforos'], MODO_SEMAFORO, g.signal_mode) +
      (g.signal_mode === 'partial' ? `<div class="giros">${est.accesos.map(([a, n]) =>
        `<label><input type="checkbox" id="sem-${a}" data-semaforo="${a}"${g.signalized_accesses.includes(a) ? ' checked' : ''}>${esc(n)}</label>`).join('')}</div>` +
        parrafo('Los accesos sin marcar ceden el paso al anillo (señal SR-02).') : '') +
      (['partial', 'yield'].includes(g.signal_mode) ? listaOp('Capacidad al ceder el paso', 'modelo-capacidad', ['dato_glorieta', 'capacity_model'], MODELO_CAPACIDAD, g.capacity_model) +
        parrafo('Aceptación de brechas: HCM 2010 es el modelo del NCHRP 672.') : '') +
      (g.signal_mode === 'crosswalk' ? parrafo('Cada cebra detiene su entrada y su salida. En el anillo, las entradas ceden el paso.') : '') +
      (ejes().length ? listaOp('Avenida por el centro', 'avenida', ['avenida'], {'': 'Ninguna', ...Object.fromEntries(ejes().map(e => [e, e]))}, g.through_axis.join('-')) +
        (g.through_axis.length ? parrafo('Los directos de esos dos accesos atraviesan la isla central.') : '') : '') +
      listaOp('Bicicletas', 'trato-bici', ['dato_glorieta', 'bike_treatment'], TRATO_BICI, g.bike_treatment) +
      (g.bike_treatment === 'segregated' ? parrafo('La senda rodea el anillo por fuera. La usan las bicicletas que entran por un carril bici.') : '');
  },
  acceso(a) {
    const r = rutaAcceso, x = accesoActual(), hay = s => x.lanes.some(c => c.direction === s);
    const mas = s => `<div class="fila chica"><span class="suave">Agregar carril de ${SENTIDO[s]}</span>${
      Object.entries({mixed: 'Mixto', brt: 'BRT', bici: 'Bici'}).map(([t, n]) => accion(`+ ${n}`, 'agregar_carril', a, s, t)).join('')}</div>`;
    return numOp('Ángulo', ['inter', ...r('angle_deg')], 0, 360, 1, 'grados', ['girar', a], '0 al este, 90 al norte, en sentido antihorario') +
      num('Longitud', r('length_m'), 15, 500, 0, 'm', 'Desde la línea de detención') +
      (hay('in') ? numOp('Ancho de la entrada', ['anchos', a, 'in'], 1, 40, 2, 'm', ['ancho_total', a, 'in'], 'Se reparte entre sus carriles') : '') +
      (hay('out') ? numOp('Ancho de la salida', ['anchos', a, 'out'], 1, 40, 2, 'm', ['ancho_total', a, 'out'], 'Se reparte entre sus carriles') : '') +
      mas('in') + mas('out') +
      num('Desplazamiento lateral', r('lateral_shift_m'), -30, 30, 2, 'm', 'Corre todo el acceso; positivo hacia la entrada') +
      `<div class="fila chica">${x.crosswalk.enabled ? irA('Ver cebra', 'cebra', a) : accion('+ Cebra', 'cebra', a, true)}${
        tieneSeparador(x) ? irA('Ver separador', 'separador', a) : accion('+ Separador', 'agregar_separador', a, false)}${
        est.accesos.length > 1 ? accion('Eliminar acceso', 'quitar_acceso', a) : ''}</div>` +
      num('Velocidad', r('speed_kmh'), 5, 120, 0, 'km/h') +
      num('Pendiente', r('grade_pct'), -15, 15, 1, '%', 'Positiva si el vehículo sube al llegar') +
      (cruce().roundabout ? num('Radio de entrada', r('entry_radius_m'), 1, 150, 1, 'm', 'INVIAS: 30 m o más') + num('Radio de salida', r('exit_radius_m'), 1, 150, 1, 'm', 'INVIAS: 40 m o más')
        : num('Radio de esquina', r('corner_radius_m'), 0, 40, 1, 'm', 'Esquina a la derecha de quien entra')) +
      (hay('in') ? listaOp('Izquierda', 'izquierda', ['izquierda', a], IZQUIERDA, x.left_turn) : '') +
      (hay('in') ? camposDeCanal(a, x) : '') + camposDeCiclorutas(a, x) +
      (hay('in') ? `<details class="operacion"><summary>Operación: llegadas, colas y paraderos</summary>${camposOperacion({llegadas: r('operation', 'arrival_type'), cola: r('operation', 'initial_queue_per_lane'),
        anterior: r('operation', 'upstream_vc'), estacionamiento: r('operation', 'parking'), maniobras: r('operation', 'parking_maneuvers_per_hour'), buses: r('operation', 'stopping_buses_per_hour')})}</details>` : '') +
      (hay('in') ? `<div class="fila chica">${irA('Ver línea de parada', 'linea', a)}${est.cabezas[a].length ? irA('Ver semáforos', 'semaforos', a)
        : ['partial', 'yield'].includes(cruce().roundabout?.signal_mode) && !cruce().roundabout.signalized_accesses.includes(a) ? accion('+ Semáforo', 'poner_semaforo', a) : ''}</div>` : '');
  },
  carril(a, s, i) {
    const x = accesoActual(), k = x.lanes.findIndex(c => c.direction === s && c.index === i);
    return listaOp('Tipo', 'tipo-carril', ['tipo_carril', a, s, i], TIPO_CARRIL, x.lanes[k].type) +
      num('Ancho', rutaAcceso('lanes', k, 'width_m'), 1, 7, 2, 'm') +
      (s === 'in' ? `<div class="giros">${est.giros[a].map(([m, rotulo]) =>
        `<label><input type="checkbox" id="m-${esc(m)}" data-mov='${JSON.stringify([a, i, m])}'>${esc(rotulo)}</label>`).join('')}</div>` : '') +
      (s === 'in' ? num('Longitud', rutaAcceso('lanes', k, 'length_m'), 5, 500, 1, 'm', 'Desde la línea de detención. Si es menor que la del acceso, el carril nace ahí y aparece una divergencia (D)') : '') +
      (i ? num('Separador antes del carril', rutaAcceso('lanes', k, 'gap_m'), 0, 40, 2, 'm', 'Si es mayor que cero, aquí empieza una calzada lateral. Con 1,80 m o más sirve de refugio') : '') +
      (est.compartidos[`${a}-${i}`] && s === 'in' ? `<p class="mal" id="compartido">${esc(est.compartidos[`${a}-${i}`])}</p>` : '') +
      `<div class="fila chica">${accion('Hacia el separador', 'mover_carril', a, s, i, -1)}${accion('Hacia el andén', 'mover_carril', a, s, i, 1)}${
        accion('Invertir sentido', 'sentido_carril', a, s, i)}${accion('Eliminar', 'quitar_carril', a, s, i)}</div>`;
  },
  cebra(a) {
    const r = (...x) => rutaAcceso('crosswalk', ...x), x = accesoActual();
    if (!x.crosswalk.enabled) return `<div class="fila">${accion('+ Cebra', 'cebra', a, true)}</div>`;
    const doble = new Set(x.lanes.map(c => c.direction)).size === 2;
    return distanciaAlAnillo(a) + num('Ancho', r('width_m'), 0.5, 15, 2, 'm', 'Mínimo 2,00 m (Manual 2024, 3.18.5.1 y tabla 6-2)') +
      num('Longitud', r('length_m'), 1, 120, 2, 'm') +
      `<label class="marca"><input type="checkbox" id="medir">Medir la longitud sobre el dibujo</label>
      <p id="tramos" class="suave"></p>` +
      (doble ? `<label class="marca"><input type="checkbox" id="mitades" data-conmuta='${JSON.stringify(['mitades', a])}'${x.crosswalk.split ? ' checked' : ''}>Cruzar por mitades, con un semáforo para la entrada y otro para la salida</label>` : '') +
      `<label class="marca"><input type="checkbox" id="cicloruta" data-conmuta='${JSON.stringify(['cicloruta', a])}'${x.crosswalk.bike_crossing ? ' checked' : ''}>Cicloruta de doble sentido junto a la cebra</label>` +
      (x.crosswalk.bike_crossing ? num('Ancho de la cicloruta', r('bike_crossing', 'width_m'), 1, 6, 2, 'm') + lista('Lado de la cicloruta', r('bike_crossing', 'side'), LADO_CICLO) +
        marca('Semáforo propio para las bicicletas', r('bike_crossing', 'own_signal'), 'Si no, pasan con los peatones.') : '') +
      (cruce().roundabout ? '' : num('Retranqueo', r('offset_m'), 0, 80, 2, 'm', 'Del borde de la calzada que se cruza al inicio de la cebra. En esquinas muy cerradas la cebra se corre hasta donde empieza el andén')) +
      num('Volumen peatonal', r('pedestrians_per_hour'), 0, 20000, 0, 'peat/h') +
      num('Caras peatonales', r('signal_faces'), 0, 8, 0) +
      `<div class="fila chica">${doble && !(tieneSeparador(x) && x.splitter_island.refuge) ? accion('+ Refugio', 'agregar_separador', a, true) : ''}${
        accion('Eliminar cebra', 'cebra', a, false)}</div>`;
  },
  linea(a) {
    const r = (...x) => rutaAcceso('stop_line', ...x);
    const conCebra = accesoActual().crosswalk.enabled, glorieta = !!cruce().roundabout;
    return distanciaAlAnillo(a) +
      (glorieta && !conCebra ? '' : num(conCebra ? 'De la cebra a la línea' : 'Distancia al borde del cruce', r('offset_m'), 0, 30, 2, 'm', 'Mínimo 1,20 m a la cebra (Manual 2024, 3.18.3)')) +
      num('Ancho', r('width_m'), 0.1, 1, 2, 'm') +
      parrafo('Es la línea de detención del Manual. De ella parten las distancias de despeje y de entrada: al alejarla del cruce cambian los entretiempos, el ciclo y la demora. Los semáforos se mueven con ella.') +
      `<div class="fila chica">${est.cabezas[a].length ? irA('Ver semáforos', 'semaforos', a) : ''}${accesoActual().crosswalk.enabled ? irA('Ver cebra', 'cebra', a) : ''}</div>`;
  },
  semaforos(a) {
    const r = rutaAcceso;
    if (!est.cabezas[a].length) return num('Cabezas para carriles mixtos', r('signals', 'faces'), 0, 8, 0) + parrafo('Este acceso no tiene cabezas semafóricas.');
    return distanciaAlAnillo(a) + num('Cabezas para carriles mixtos', r('signals', 'faces'), 0, 8, 0, '', 'Mínimo 2, y una más por cada carril que pase de dos (Manual 2024, 4.5.3). Cada carril BRT o bici suma la suya') +
      (cruce().roundabout && !accesoActual().crosswalk.enabled ? '' : num('De la cebra a la línea', r('stop_line', 'offset_m'), 0, 30, 2, 'm', cruce().roundabout ? 'Mínimo 1,20 m (Manual 2024, 3.18.3)' : 'Mover los semáforos a lo largo del acceso mueve su línea de parada y cambia los entretiempos')) +
      num('De la línea al semáforo', r('signals', 'ahead_m'), 0, 30, 2, 'm', 'Hacia el cruce; 0 lo deja sobre la línea. El Manual pide 3 m o más (4.5.1). No cambia los entretiempos') +
      est.cabezas[a].map(([, lugar], j) => numOp(`Cabeza ${a}-${j + 1}, al eje`, ['cabezas', a, j, 0], -60, 60, 2, 'm', ['lateral_semaforo', a, j], esc(lugar))).join('') +
      num('Distancia de la señal SP-23', r('signals', 'sp23_m'), 0, 500, 0, 'm', 'Déjela vacía si no hay señal') +
      `<div class="fila chica">${accion('Volver a la ubicación usual', 'semaforos_usuales', a)}${cruce().roundabout ? accion('Quitar el semáforo del acceso', 'quitar_semaforo', a) : ''}</div>`;
  },
  separador(a) {
    const r = (...x) => rutaAcceso('splitter_island', ...x), x = accesoActual();
    if (!tieneSeparador(x)) return parrafo('Este acceso no tiene separador.') + `<div class="fila">${accion('+ Separador', 'agregar_separador', a, false)}${accion('+ Refugio', 'agregar_separador', a, true)}</div>`;
    return marca('Sirve de refugio peatonal', r('refuge'), 'Divide la cebra si mide 1,80 m o más y la cubre de borde a borde.') +
      lista('Forma', r('shape'), {rectangle: 'Rectangular', ogive: 'Ojiva'}) +
      camposDePosicion(r) + camposDeForma(r, x.splitter_island.shape) +
      num('Espacio entre calzadas', r('median_width_m'), 0, 60, 2, 'm', 'Si es mayor que el separador, este se puede correr sin invadir carriles') +
      `<div class="fila chica">${accion('Volver a la posición usual', 'separador_usual', a)}${accion('Eliminar', 'quitar_separador', a)}</div>`;
  },
  isla(i) {
    const r = (...x) => rutaIsla(i, ...x), x = cruce().islands[i];
    const libre = x.shape === 'polygon';
    return lista('Tipo', r('kind'), CLASE_ISLA) + listaOp('Forma', 'forma-isla', ['isla_forma', i], FORMA_ISLA, x.shape) +
      (libre ? parrafo('Arrastre los vértices o escriba sus coordenadas. Elija otra forma para volver a las medidas.') +
        `<table class="rejilla"><thead><tr><th>Vértice</th><th>x (m)</th><th>y (m)</th><th></th></tr></thead><tbody>${x.vertices.map((_, k) => `<tr><th scope="row">${k + 1}</th>${[0, 1].map(j =>
          `<td><input id="w-${i}-${k}-${j}" inputmode="decimal" autocomplete="off" aria-label="${j ? 'y' : 'x'} del vértice ${k + 1}" data-vertice='${JSON.stringify(r('vertices', k, j))}'></td>`).join('')}<td>${accion('Partir lado', 'agregar_vertice', i, k)} ${accion('Quitar', 'quitar_vertice', i, k)}</td></tr>`).join('')}</tbody></table>`
        : listaOp('Acceso asociado', 'acceso-isla', ['isla_acceso', i], {'': 'Ninguno (coordenadas x, y)', ...Object.fromEntries(est.accesos)}, x.access ?? '') +
        (x.access ? camposDePosicion(r) : num('x', r('x_m'), -500, 500, 2, 'm', 'Al este del centro') + num('y', r('y_m'), -500, 500, 2, 'm', 'Al norte del centro')) +
        camposDeForma(r, x.shape)) +
      `<div class="fila chica">${accion('Eliminar', 'quitar_isla', i)}</div>`;
  },
};

function inspector() {
  const [que, ...datos] = est.sel;
  return `<section id="inspector" aria-label="Inspector del elemento elegido"><div class="campo ancho con-ayuda"><label for="elemento"><b>Elemento</b></label><select id="elemento">${
    elementos().map(([g, lista]) => `<optgroup label="${esc(g)}">${lista.map(([sel, t]) =>
      `<option value='${JSON.stringify(sel)}'${mismaSel(sel) ? ' selected' : ''}>${esc(t)}</option>`).join('')}</optgroup>`).join('')}</select><button id="b-guia-elemento" title="Ver este elemento en la guía" aria-label="Ver este elemento en la guía">?</button></div>
    ${FICHAS[que](...datos)}</section>`;
}

// Valores que no salen directo de una ruta del JSON.
function valoresEditor(p, poner) {
  p.querySelectorAll('[data-numop]').forEach(e => {
    const {de, dec} = JSON.parse(e.dataset.numop);
    poner(e, String(+(+de.reduce((o, k) => o?.[k], est)).toFixed(dec)));
  });
  p.querySelectorAll('[data-vertice]').forEach(e => poner(e, String(leer(JSON.parse(e.dataset.vertice)))));
  p.querySelectorAll('[data-mov]').forEach(e => {
    const [, i, m] = JSON.parse(e.dataset.mov);
    e.checked = accesoActual().lanes.find(c => c.direction === 'in' && c.index === i)?.movements.includes(m);
  });
  if ($('medir')) $('medir').checked = accesoActual().crosswalk.length_m === null;
  if ($('distancias')) {
    const d = est.distancias[est.acceso], m = x => x.toFixed(2);
    $('distancias').textContent = `Desde el anillo: ${d.cebra === null ? '' : `cebra a ${m(d.cebra)} m, `}línea de parada a ${m(d.linea)} m${
      est.cabezas[est.acceso].length ? ` y semáforos a ${m(d.semaforos)} m` : ''}.`;
  }
  if ($('tramos')) {
    const t = est.tramos[est.acceso];
    $('tramos').textContent = t.length > 1 ? `Un refugio la divide en tramos de ${t.map(x => x.toFixed(2)).join(' y ')} m.` : 'Se cruza en un solo tramo.';
    const partes = est.partes[est.acceso];
    if (partes.length > 1) $('tramos').textContent = `Códigos: ${partes.map(([c, q, l]) => `${c}, ${CLASE_PARTE[q]} (${l.toFixed(2)} m)`).join('; ')}.`;
  }
  pintarJson();
}

// Datos que el JSON deja en null para que HASIC los calcule: se muestra el valor que resulta.
function leerEditor(ruta) {
  if (ruta[2] === 'parameters') return est.parametros[ruta[3]];
  const v = ruta.reduce((o, k) => o?.[k], est.inter), campo = ruta.at(-1);
  if (v === null && campo === 'length_m' && ruta.at(-3) === 'lanes') return cruce().accesses[ruta[3]].length_m;
  if (v === null && /^(entry|exit)_radius_m$/.test(campo)) return est.radios[cruce().accesses[ruta[3]].id][campo === 'entry_radius_m' ? 0 : 1];
  if (v === null && campo === 'station_m') return est.estaciones[ruta[2] === 'islands' ? ruta[3] : cruce().accesses[ruta[3]].id];
  if (v === null && campo === 'median_width_m') return cruce().accesses[ruta[3]].splitter_island.width_m;
  return v;
}

// Cambios en controles propios del editor. Devuelve true si ya se atendieron.
function cambioEditor(c) {
  const d = c.dataset;
  if (c.id === 'elemento') cambiar('seleccionar', ...JSON.parse(c.value));
  else if (d.opsel) operar(...JSON.parse(d.opsel), c.value || null);
  else if (d.conmuta) cambiar('operar', ...JSON.parse(d.conmuta), c.checked).then(ok => { if (!ok) c.checked = !c.checked; });
  else if (d.semaforo) cambiar('operar', 'semaforo_acceso', d.semaforo).then(ok => { if (!ok) c.checked = true; });
  else if (d.mov) operar('movimiento', ...JSON.parse(d.mov));
  else if (d.numop) {
    const {min, max, dec, op} = JSON.parse(d.numop), n = aNumero(c.value);
    if (n === null || n < min || n > max) {
      c.value = d.previo;
      nota(`Escriba un número entre ${min} y ${max}.`);
    } else cambiar('operar', ...op, +n.toFixed(dec));
  } else if (d.vertice) {
    const n = aNumero(c.value);
    if (n === null) { c.value = d.previo; nota('Escriba un número.'); } else fijar([JSON.parse(d.vertice), +n.toFixed(2)]);
  } else return c.id === 'json' || c.id === 'angulo-nuevo' || c.id === 'giro-todo';
  return true;
}
