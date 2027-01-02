'use strict';
// Dibujo del editor geométrico: selección, menú contextual y barra de herramientas. El SVG lo rehace
// app.js con las formas que Python obtiene del JSON; aquí nunca se modifica el SVG.
const elegirEnPlano = sel => cambiar('seleccionar', ...sel);

async function menuEditor(e, lista, boton) {
  const [x, y] = mundo(e), sel = JSON.parse(await pedir('bajo', x, y));
  const titulo = t => lista.push(`<b>${esc(t)}</b>`);
  const islasAqui = () => {
    for (const [k, n] of [['island', 'isla'], ['separator', 'separador'], ['refuge', 'refugio peatonal']]) boton(`Agregar ${n} aquí`, ['agregar_isla', x, y, k]);
  };
  if (!sel) {
    if (est.accesos.length < cruce().max_accesses) {
      const paso = est.pasos[0], angulo = (Math.round(Math.atan2(-y, x) * 180 / Math.PI / paso) * paso + 360) % 360;
      boton(`Agregar acceso a ${angulo}°`, ['agregar_acceso', angulo]);
    }
    islasAqui();
    return;
  }
  await cambiar('seleccionar', ...sel);
  const [que, a, s, i] = sel;
  if (que === 'anillo') {
    titulo('Glorieta');
    for (const [m, n] of Object.entries(MODO_SEMAFORO)) boton(`Semáforos: ${n.toLowerCase()}`, ['modo_semaforos', m], cruce().roundabout.signal_mode === m);
    lista.push('<hr>');
    for (const n of [1, 2, 3]) boton(`Anillo de ${n} ${n > 1 ? 'carriles' : 'carril'}`, ['carriles_anillo', n], cruce().roundabout.ring_lanes.length === n);
    lista.push('<hr>');
    for (const [t, n] of Object.entries(TRATO_BICI)) boton(`Bicicletas: ${n.toLowerCase()}`, ['dato_glorieta', 'bike_treatment', t], cruce().roundabout.bike_treatment === t);
    lista.push('<hr>');
    islasAqui();
    return;
  }
  if (que === 'isla') {
    titulo(cruce().islands[a].id);
    boton('Eliminar', ['quitar_isla', a]);
    return;
  }
  const acc = accesoActual();
  if (que === 'semaforos' || que === 'linea') {
    titulo(que === 'linea' ? `Línea de parada ${a}` : `Semáforos ${a}`);
    boton('Volver a la ubicación usual', ['semaforos_usuales', a]);
    if (cruce().roundabout && est.cabezas[a].length) boton('Quitar el semáforo del acceso', ['quitar_semaforo', a]);
    return;
  }
  if (que === 'separador') {
    titulo(`Separador ${a}`);
    boton('Volver a la posición usual', ['separador_usual', a]);
    boton('Eliminar separador', ['quitar_separador', a]);
    return;
  }
  if (que === 'carril') {
    const c = acc.lanes.find(l => l.direction === s && l.index === i);
    titulo(`Carril de ${SENTIDO[s]} ${a}${i + 1}`);
    for (const [t, n] of Object.entries(TIPO_CARRIL)) boton(n, ['tipo_carril', a, s, i, t], c.type === t);
    if (s === 'in') {
      lista.push('<hr>');
      for (const [m, rotulo] of est.giros[a]) boton(rotulo, ['movimiento', a, i, m], c.movements.includes(m));
    }
    lista.push('<hr>');
    boton('Invertir sentido', ['sentido_carril', a, s, i]);
    boton('Eliminar carril', ['quitar_carril', a, s, i]);
  }
  titulo(`Acceso ${nombreAcceso(a)}`);
  if (que !== 'cebra') {
    const lado = s ?? 'in';
    for (const [t, n] of Object.entries({mixed: 'mixto', brt: 'BRT', bici: 'bici'})) boton(`Agregar carril ${n} de ${SENTIDO[lado]}`, ['agregar_carril', a, lado, t]);
  }
  if (new Set(acc.lanes.map(c => c.direction)).size === 2) {
    if (!acc.splitter_island.enabled) boton('Agregar separador central', ['agregar_separador', a, false]);
    if (acc.crosswalk.enabled && !(acc.splitter_island.enabled && acc.splitter_island.refuge)) boton('Agregar refugio en la cebra', ['agregar_separador', a, true]);
  }
  if (acc.crosswalk.enabled) {
    if (new Set(acc.lanes.map(c => c.direction)).size === 2) boton('Cebra por mitades', ['mitades', a, !acc.crosswalk.split], acc.crosswalk.split);
    boton('Cicloruta junto a la cebra', ['cicloruta', a, !acc.crosswalk.bike_crossing], !!acc.crosswalk.bike_crossing);
  }
  if (new Set(acc.lanes.map(c => c.direction)).size === 2) boton('Cicloruta por el separador', ['cicloruta_central', a, !cicloCentral(acc)], cicloCentral(acc));
  for (const [l, n] of Object.entries(LADO_SENDA)) {
    const hay = acc.side_paths.some(p => p.side === l);
    boton(`Cicloruta junto al andén de ${n}`, ['cicloruta_lateral', a, l, !hay], hay);
  }
  if (acc.lanes.some(c => c.direction === 'in')) boton('Derecha canalizada', ['canal_derecha', a, !acc.right_turn_channel], !!acc.right_turn_channel);
  boton('Cebra peatonal', ['cebra', a, !acc.crosswalk.enabled], acc.crosswalk.enabled);
  islasAqui();
  if (est.accesos.length > 1) boton('Eliminar acceso', ['quitar_acceso', a]);
}

$('paso-angulo').onchange = $('paso-metros').onchange = () => cambiar('ajuste', +$('paso-angulo').value, +$('paso-metros').value);
