'use strict';
// Inspector del editor geométrico: formularios que leen y escriben el JSON del proyecto.
const CRUCE = ['intersections', 0];
const TIPO_CARRIL = {mixed: 'Mixto', brt: 'BRT (rojo)', bici: 'Bicicleta (azul)'};
const CLASE_ISLA = {island: 'Isla', separator: 'Separador', refuge: 'Refugio peatonal'};
const cruce = () => est.inter.intersections[0];
const accesoActual = () => cruce().accesses[est.indice];
const rutaAcceso = (...x) => [...CRUCE, 'accesses', est.indice, ...x];

// Número que no se escribe directo en el JSON, sino con una operación. `de` es su ruta en `est`.
const numOp = (titulo, de, min, max, dec, unidad, op, ayuda = '') => {
  const id = `o-${op.join('-')}`;
  return `<div class="campo"><label for="${id}">${titulo}${ayuda ? `<small>${ayuda}</small>` : ''}</label><div class="valor">
    <input id="${id}" inputmode="decimal" autocomplete="off" data-numop='${JSON.stringify({de, min, max, dec, op})}'><span>${unidad}</span></div></div>`;
};

function tarjetaCarril(c) {
  const a = est.acceso, s = c.direction, i = c.index;
  const k = accesoActual().lanes.findIndex(x => x.direction === s && x.index === i), id = `${s}-${i}`;
  const elegido = est.carril && est.carril[0] === s && est.carril[1] === i;
  return `<div class="carril tipo-${c.type}${elegido ? ' elegido' : ''}" data-carril='${JSON.stringify([s, i])}'>
    <div class="campo"><label for="t-${id}"><b>Carril ${i + 1}</b></label><select id="t-${id}" data-tipo='${JSON.stringify([a, s, i])}'>${
      Object.entries(TIPO_CARRIL).map(([v, t]) => `<option value="${v}"${v === c.type ? ' selected' : ''}>${t}</option>`).join('')}</select></div>
    ${num('Ancho', rutaAcceso('lanes', k, 'width_m'), 1, 7, 2, 'm')}
    ${s === 'in' ? `<div class="giros">${est.giros[a].map(([m, rotulo]) =>
      `<label><input type="checkbox" id="m-${id}-${m}" data-mov='${JSON.stringify([a, i, m])}'>${esc(rotulo)}</label>`).join('')}</div>` : ''}
    <div class="fila chica">${accion('Hacia el separador', 'mover_carril', a, s, i, -1)}${accion('Hacia el andén', 'mover_carril', a, s, i, 1)}${
      accion('Invertir sentido', 'sentido_carril', a, s, i)}${accion('Quitar', 'quitar_carril', a, s, i)}</div></div>`;
}

const USUARIOS = {
  vehicle: ['Vehículos en carriles mixtos', ['cars', 'buses', 'trucks', 'motorcycles', 'bicycles', 'phf'], ['Livianos', 'Buses', 'Camiones', 'Motos', 'Bicis', 'FHP']],
  brt: ['Buses BRT', ['buses', 'phf'], ['Buses', 'FHP']],
  bici: ['Bicicletas en carril bici', ['bicycles', 'phf'], ['Bicicletas', 'FHP']],
};

const PANELES_EDITOR = {
  Acceso() {
    const a = est.acceso, r = rutaAcceso, x = accesoActual();
    const carriles = s => x.lanes.filter(c => c.direction === s).map(tarjetaCarril).join('') +
      `<div class="fila">${Object.entries({mixed: 'Mixto', brt: 'BRT', bici: 'Bicicleta'}).map(([t, n]) => accion(`+ ${n}`, 'agregar_carril', a, s, t)).join('')}</div>` +
      (x.lanes.some(c => c.direction === s) ? numOp('Ancho total', ['anchos', a, s], 1, 40, 2, 'm', ['ancho_total', a, s], 'Se reparte entre los carriles') : '');
    return `<div class="campo ancho" style="margin-top:12px"><label for="elegir">Acceso</label><select id="elegir">${
      est.accesos.map(([k, n]) => `<option value="${k}"${k === a ? ' selected' : ''}>${n}</option>`).join('')}</select></div>` +
      numOp('Ángulo', ['inter', ...r('angle_deg')], 0, 360, 1, 'grados', ['girar', a], '0 al este, 90 al norte, en sentido antihorario') +
      num('Longitud', r('length_m'), 15, 500, 0, 'm', 'Desde la línea de detención') +
      num('Velocidad', r('speed_kmh'), 10, 100, 0, 'km/h') +
      num('Pendiente', r('grade_pct'), -15, 15, 1, '%', 'Positiva si el vehículo sube al llegar') +
      num('Radio de esquina', r('corner_radius_m'), 0, 40, 1, 'm', 'Esquina a la derecha de quien entra') +
      h2('Carriles de entrada, del separador al andén') + carriles('in') +
      h2('Carriles de salida, del separador al andén') + carriles('out') +
      h2('Isla separadora') +
      marca('Tiene isla separadora', r('splitter_island', 'enabled')) +
      num('Ancho', r('splitter_island', 'width_m'), 0.2, 30, 2, 'm') +
      num('Largo', r('splitter_island', 'length_m'), 1, 500, 1, 'm') +
      marca('Sirve de refugio peatonal', r('splitter_island', 'refuge'), 'Divide el cruce si mide 1,80 m o más de ancho y cubre toda la cebra.') +
      h2('Cebra') +
      marca('Tiene cebra', r('crosswalk', 'enabled')) +
      num('Ancho', r('crosswalk', 'width_m'), 0.5, 15, 2, 'm') +
      `<label class="marca"><input type="checkbox" id="medir">Medir la longitud sobre el dibujo</label>` +
      num('Longitud', r('crosswalk', 'length_m'), 1, 120, 2, 'm') +
      num('Retranqueo', r('crosswalk', 'offset_m'), 0, 30, 2, 'm', 'Del borde de la calzada que se cruza al inicio de la cebra') +
      num('Volumen peatonal', r('crosswalk', 'pedestrians_per_hour'), 0, 20000, 0, 'peat/h') +
      h2('Semáforos y señales') +
      num('Caras vehiculares', r('signals', 'faces'), 0, 8, 0) +
      num('Caras peatonales', r('crosswalk', 'signal_faces'), 0, 8, 0) +
      num('Línea de detención a cebra', r('stop_line', 'offset_m'), 0, 30, 2, 'm') +
      num('Ancho de la línea', r('stop_line', 'width_m'), 0.1, 1, 2, 'm') +
      num('Distancia de la señal SP-23', r('signals', 'sp23_m'), 0, 500, 0, 'm', 'Déjela vacía si no hay señal') +
      h2('Accesos') + `<div class="fila">${est.accesos.length > 1 ? accion(`Quitar acceso ${a}`, 'quitar_acceso', a) : ''}</div>` +
      (est.faltan.length ? `<div class="fila"><label for="angulo-nuevo">Ángulo del nuevo acceso</label><input id="angulo-nuevo" class="corto" inputmode="decimal" value="0"><button data-nuevo-acceso>Agregar acceso</button></div>` : '');
  },
  Islas() {
    const islas = cruce().islands;
    return parrafo('Una isla o un refugio de 1,80 m o más divide la cebra que ocupa y acorta el cruce. El diagnóstico avisa si un vehículo la pisa.') +
      `<div class="fila">${[['rectangular', 'Isla'], ['triangular', 'Isla triangular'], ['refugio', 'Refugio'], ['separador', 'Separador']].map(([f, n]) => accion(`+ ${n}`, 'agregar_isla', 14, -14, f)).join('')}</div>` +
      islas.map((x, i) => `<div class="carril${i === est.isla ? ' elegido' : ''}"><div class="campo"><label for="i-${i}"><b>${esc(x.id)}</b></label>
        <select id="i-${i}" data-texto='${JSON.stringify([...CRUCE, 'islands', i, 'kind'])}'>${Object.entries(CLASE_ISLA).map(([v, t]) => `<option value="${v}">${t}</option>`).join('')}</select></div>${
        i === est.isla ? `<table class="rejilla"><thead><tr><th>Vértice</th><th>x (m)</th><th>y (m)</th><th></th></tr></thead><tbody>${x.vertices.map((_, k) => `<tr><th scope="row">${k + 1}</th>${[0, 1].map(j =>
          `<td><input id="w-${i}-${k}-${j}" inputmode="decimal" autocomplete="off" aria-label="${j ? 'y' : 'x'} del vértice ${k + 1}" data-vertice='${JSON.stringify([...CRUCE, 'islands', i, 'vertices', k, j])}'></td>`).join('')}<td>${accion('Partir lado', 'agregar_vertice', i, k)} ${accion('Quitar', 'quitar_vertice', i, k)}</td></tr>`).join('')}</tbody></table>
          <div class="fila">${accion('Girar 15°', 'girar_isla', i, 15)}${accion('Eliminar', 'quitar_isla', i)}</div>`
        : `<div class="fila"><button data-ver-isla="${i}">Editar vértices</button>${accion('Eliminar', 'quitar_isla', i)}</div>`}</div>`).join('');
  },
  Volúmenes() {
    return parrafo('Por hora. Puede pegar un bloque copiado de Excel en la primera tabla. Si un movimiento BRT o de bicicleta no tiene carril propio, su volumen circula por los carriles mixtos.') +
      Object.entries(USUARIOS).map(([u, [titulo, campos, nombres]]) => {
        const filas = est.demanda.filter(f => f[1] === u);
        if (!filas.length) return '';
        return h2(titulo) + `<div class="scroll"><table class="rejilla"><thead><tr><th>Movimiento</th>${nombres.map(n => `<th>${n}</th>`).join('')}</tr></thead><tbody>${
          filas.map(([i, , m, rotulo, aviso], n) => `<tr><th scope="row">${esc(rotulo)}${aviso ? `<br><small class="mal">${esc(aviso)}</small>` : ''}</th>${campos.map((c, j) =>
            `<td><input id="${u === 'vehicle' ? 'v' : u}-${n}-${j}" inputmode="decimal" autocomplete="off" aria-label="${esc(rotulo)}, ${nombres[j]}" data-celda='${JSON.stringify([...CRUCE, 'accesses', i, 'volumes', u, m, c])}'></td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
      }).join('');
  },
  Parámetros() {
    const p = c => [...CRUCE, 'parameters', c];
    return h2('Carriles BRT y bici') +
      num('Longitud del bus BRT', p('longitud_brt'), 6, 40, 1, 'm', '27 m para un biarticulado') +
      num('Equivalencia del bus BRT', p('eq_brt'), 1, 10, 2, 'ADE') +
      num('Saturación del carril bici', p('saturacion_bici'), 500, 4000, 0, 'bici/h') +
      num('Velocidad de entrada, bicicletas', p('v_entrada_bicicleta'), 1, 10, 1, 'm/s', '5 m/s en RILSA 2.5.3') +
      marca('La derecha cede a la bicicleta que sigue derecho', p('giro_con_bicicletas'), 'Desactívela para darles fases separadas.') +
      panelParametros(p);
  },
  Proyecto() {
    const p = c => ['project', c];
    return h2('Identificación') + texto('Nombre', p('name')) + texto('Ciudad', p('city')) + texto('Analista', p('analyst')) +
      texto('Fecha', p('date')) + texto('Periodo', p('period')) + texto('Notas', p('notes'), true) +
      h2('Señalización de la intersección') +
      marca('Demarcación No Bloquear Cruce', [...CRUCE, 'signs', 'keep_clear']) + marca('Señal vertical SR-47', [...CRUCE, 'signs', 'sr47']) +
      parrafo(`HASIC ${esc(est.version)}. Lo que edita queda en este navegador. Use Archivo, Guardar archivo, para conservar una copia.`);
  },
  JSON() {
    return parrafo('Este es el proyecto completo. El dibujo y los cálculos salen de aquí. Puede editarlo y aplicar los cambios; <code>conflicts</code> es un resultado y se vuelve a calcular.') +
      `<div class="fila"><button data-aplicar-json>Aplicar cambios</button><button data-recargar-json>Descartar cambios</button></div>
      <textarea id="json" spellcheck="false" aria-label="Proyecto en JSON"></textarea>`;
  },
};

async function pintarJson(forzar) {
  const caja = $('json');
  if (!caja || (caja.dataset.sucio && !forzar)) return;
  delete caja.dataset.sucio;
  const t = await pedir('documento');
  if ($('json') && !$('json').dataset.sucio) $('json').value = t;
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
  pintarJson();
}

// Cambios en controles propios del editor. Devuelve true si ya se atendieron.
function cambioEditor(c) {
  const d = c.dataset;
  if (d.tipo) cambiar('operar', 'tipo_carril', ...JSON.parse(d.tipo), c.value);
  else if (d.mov) cambiar('operar', 'movimiento', ...JSON.parse(d.mov));
  else if (d.numop) {
    const {min, max, dec, op} = JSON.parse(d.numop), n = aNumero(c.value);
    if (n === null || n < min || n > max) {
      c.value = d.previo;
      nota(`Escriba un número entre ${min} y ${max}.`);
    } else cambiar('operar', ...op, +n.toFixed(dec));
  } else if (d.vertice) {
    const n = aNumero(c.value);
    if (n === null) { c.value = d.previo; nota('Escriba un número.'); } else fijar([JSON.parse(d.vertice), +n.toFixed(2)]);
  } else if (c.id === 'json') d.sucio = '1';
  else return c.id === 'angulo-nuevo';
  return true;
}

$('panel').addEventListener('click', e => {
  if (modo !== 'complejo') return;
  const b = e.target.closest('button'), tarjeta = e.target.closest('[data-carril]');
  if (b?.dataset.nuevoAcceso !== undefined) {
    const n = aNumero($('angulo-nuevo').value);
    if (n === null) nota('Escriba el ángulo en grados.'); else cambiar('operar', 'agregar_acceso', n);
  } else if (b?.dataset.verIsla) cambiar('seleccionar', `isla:${b.dataset.verIsla}`);
  else if (b?.dataset.aplicarJson !== undefined) {
    const t = $('json').value;
    cambiar('abrir', t).then(ok => { if (ok) { nota('Cambios aplicados.'); pintarJson(true); } });
  } else if (b?.dataset.recargarJson !== undefined) pintarJson(true);
  else if (!b && tarjeta && !e.target.closest('input,select,label')) cambiar('seleccionar', est.acceso, ...JSON.parse(tarjeta.dataset.carril));
});
