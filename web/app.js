'use strict';
// Página de HASIC. Aquí solo hay interfaz: los datos y el cálculo están en Python (trabajador.js).
// Este archivo tiene lo común y el modo sencillo; el editor geométrico está en editor/.
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const recordar = (k, v) => { try { localStorage.setItem(k, v); } catch { /* sin almacenamiento */ } };
const recordado = k => { try { return localStorage.getItem(k); } catch { return null; } };

let est = null;        // último estado que envió Python
let res = null;        // últimos resultados
let plan = 0;          // plan elegido
let ejemplos = {};
let descargas = null;
let modo = 'simple';   // 'simple' o 'complejo' (editor geométrico)
const tabs = {simple: {datos: 'Acceso', resultados: 'Dibujo'}, complejo: {datos: 'Elementos', resultados: 'Dibujo'}};
let tab = tabs.simple;

// --- comunicación con Python ----------------------------------------------------------
let trabajador;
try {
  trabajador = typeof crearTrabajador === 'function' ? crearTrabajador() : new Worker('trabajador.js');
} catch (e) {
  $('carga-texto').textContent = location.protocol === 'file:'
    ? 'Este archivo necesita un servidor web. Para abrir HASIC con doble clic use el archivo hasic.html.'
    : 'Este navegador no permite iniciar el motor de cálculo.';
  throw e;
}
const espera = new Map();
let numero = 0;
function pedir(metodo, ...args) {
  return new Promise((ok, mal) => {
    espera.set(++numero, {ok, mal});
    trabajador.postMessage({id: numero, metodo, args, modo});
  });
}
trabajador.onmessage = ({data}) => {
  if (data.avance !== undefined) {
    $('carga-barra').value = data.avance;
    $('carga-texto').textContent = data.avance < 1
      ? `${typeof crearTrabajador === 'function' ? 'Cargando' : 'Descargando'} el motor de cálculo: ${Math.round(data.avance * data.mb)} de ${Math.round(data.mb)} MB. La primera vez tarda más.`
      : 'Iniciando el motor de cálculo…';
    return;
  }
  const p = espera.get(data.id);
  espera.delete(data.id);
  if ('error' in data) p.mal(Object.assign(new Error(data.error), {detalle: data.detalle}));
  else p.ok(data.valor);
};
trabajador.onerror = () => {
  $('carga-texto').textContent = 'No se pudo iniciar el motor de cálculo. Recargue la página; si se repite, use una versión reciente de Edge, Chrome o Firefox.';
};

let relojNota;
function nota(texto, ms = 5000) {
  $('nota').textContent = texto;
  $('nota').hidden = false;
  clearTimeout(relojNota);
  relojNota = setTimeout(() => { $('nota').hidden = true; }, ms);
}

// Pide un cambio a Python y muestra el estado que devuelve.
async function cambiar(metodo, ...args) {
  try {
    recibir(JSON.parse(await pedir(metodo, ...args)));
    return true;
  } catch (e) {
    nota(e.message);
    if (est) recibir(JSON.parse(await pedir('estado')));
    return false;
  }
}
// Operación que cambia la estructura. El editor pregunta antes si deja movimientos sin carril.
const operar = (...op) => MODOS[modo].operar ? MODOS[modo].operar(op) : cambiar('operar', ...op);
const fijar = (...cambios) => cambiar('fijar', JSON.stringify(cambios));

let previo = '';
function recibir(nuevo) {
  est = nuevo;
  const doc = JSON.stringify(est.inter);
  $('b-deshacer').disabled = !est.deshacer;
  $('b-rehacer').disabled = !est.rehacer;
  pintarPlano();
  pintarPanel();
  pintarAvisos();
  if (doc !== previo) {
    previo = doc;
    recordar(MODOS[modo].clave, doc);
    programarCalculo();
  }
}

// --- cálculo ----------------------------------------------------------------------------
let relojCalculo, version = 0;
let otroDocumento = false, cambio = '';  // no se comparan los resultados de dos documentos distintos
// Avisos entre el resumen y las pestañas: datos por corregir y resultados que no son del dibujo actual.
function pintarAvisos() {
  const lista = MODOS[modo].avisos?.() ?? [];
  $('viejo').hidden = !res || !est || res.firma === est.firma;
  $('avisos').innerHTML = lista.join('');
  $('avisos').hidden = !lista.length;
}
$('b-recalcular').onclick = () => calcular();
function programarCalculo() {
  version++;
  $('resumen').classList.add('viejo');
  $('pagina').classList.add('viejo');
  clearTimeout(relojCalculo);
  relojCalculo = setTimeout(calcular, 150);
}
async function calcular() {
  clearTimeout(relojCalculo);
  const v = version, nombre = res?.planes[plan]?.nombre, antes = res;
  try {
    const r = JSON.parse(await pedir('calcular'));
    if (v !== version) return;
    res = r;
  } catch (e) {
    if (v !== version) return;
    res = {error: e.message, planes: [], firma: est.firma};
  }
  plan = Math.max(0, res.planes.findIndex(p => p.nombre === nombre));
  if (otroDocumento) { cambio = ''; MODOS[modo].comparar?.(null, res); }
  else if (antes?.firma !== res.firma) cambio = MODOS[modo].comparar?.(antes, res) ?? '';
  otroDocumento = false;
  $('b-pdf').disabled = $('b-xlsx').disabled = !!res.error;
  $('b-sig').disabled = $('b-plan').disabled = !res.planes.some(p => p.fases);
  $('resumen').classList.remove('viejo');
  $('pagina').classList.remove('viejo');
  olvidarFiguras();
  pintarAvisos();
  pintarResumen();
  pintarPagina();
}

function pintarResumen() {
  const p = res.planes[plan];
  if (!p) {
    $('resumen').innerHTML = `<p class="mal">${esc(res.error || 'Ninguna secuencia cumple los mínimos. Revise los movimientos y el máximo de fases.')}</p>`;
    return;
  }
  const dato = (n, v, mal) => `<div><dt>${n}</dt><dd${mal ? ' class="mal"' : ''}>${esc(v)}</dd></div>`;
  $('resumen').innerHTML = `<select id="plan" class="plan" aria-label="Plan">${res.planes.map((x, i) =>
    `<option value="${i}"${i === plan ? ' selected' : ''}>${esc(x.nombre)}</option>`).join('')}</select><dl>` +
    MODOS[modo].resumen(res).map(x => dato(...x)).join('') + (p.sin_semaforos ? dato('Control', 'Ceda el paso') : dato('Ciclo', `${p.ciclo} s`) + dato('Fases', p.fases)) + dato('Saturación', p.saturacion, p.saturacion > 1) +
    dato('Demora', `${p.demora} s/veh`) + dato('Nivel', p.nivel, p.malo) +
    `<div><dt>Incumplimientos</dt><dd${p.incumple ? ' class="mal"' : ''}><button id="b-incumple" title="Ver el detalle en Diagnóstico">${p.incumple}</button></dd></div>` +
    (p.advierte === undefined ? '' : `<div><dt>Advertencias</dt><dd><button id="b-advierte" title="Ver el detalle en Diagnóstico">${p.advierte}</button></dd></div>`) + '</dl>' +
    (MODOS[modo].comparar ? `<p class="suave" id="cambio" title="${esc(cambio)}">${esc(cambio) || '&nbsp;'}</p>` : '') +
    (res.aviso ? `<p class="mal">${esc(res.aviso)}</p>` : '');
  $('b-incumple').onclick = () => { filtro = p.incumple ? 'No cumple' : ''; verPagina('Diagnóstico'); };
  if ($('b-advierte')) $('b-advierte').onclick = () => { filtro = p.advierte ? 'Advertencia' : ''; verPagina('Diagnóstico'); };
  $('plan').onchange = e => { plan = +e.target.value; pintarResumen(); pintarPagina(); };
}

// --- páginas de resultados ------------------------------------------------------------------
const FONDO = {'X': 't-malo', 'I': 't-malo', 'M': 't-aviso', 'D': 't-diverge', 'No cumple': 't-malo', 'P': 't-aviso', 'Advertencia': 't-aviso', '—': 't-nada', 'Cumple': 't-bien'};
function tabla(t, anchas = []) {
  const celda = (v, j) => `<td class="${/^Nivel/.test(t.columnas[j]) ? '' : FONDO[v] ?? ''}${anchas.includes(j) ? ' texto' : ''}">${esc(v)}</td>`;
  return `<div class="scroll"><table class="tabla${t.indice ? ' matriz' : ''}"><thead><tr>${t.indice ? '<th></th>' : ''}${
    t.columnas.map(c => `<th scope="col">${esc(c)}</th>`).join('')}</tr></thead><tbody>${
    t.filas.map((f, i) => `<tr>${t.indice ? `<th scope="row">${esc(t.indice[i])}</th>` : ''}${f.map(celda).join('')}</tr>`).join('')}</tbody></table></div>`;
}
const h2 = t => `<h2>${t}</h2>`;
const parrafo = t => `<p class="suave">${t}</p>`;
const figura = (nombre, texto, clase = '') => `<div data-figura="${nombre}" data-texto="${texto}" class="${clase}"><div class="hueco">Preparando la figura…</div></div>`;
const PAGINAS = {
  Dibujo: null,
  Diagnóstico: (r, p) => {
    const t = p ? p.hallazgos : r.hallazgos, n = x => t.filas.filter(f => f[0] === x).length;
    const filas = t.filas.filter(f => !filtro || f[0] === filtro);
    return `<div class="fila" role="group" aria-label="Resultado">${[['', 'Todos', t.filas.length], ['No cumple', 'No cumple', n('No cumple')], ['Advertencia', 'Advertencias', n('Advertencia')], ['Cumple', 'Cumple', n('Cumple')]].map(([v, r, c]) =>
      `<button data-filtro="${v}" aria-pressed="${v === filtro}">${r} (${c})</button>`).join('')}</div>` +
      (filas.length ? tabla({...t, filas}, [3, 4]) : parrafo('No hay ninguno.'));
  },
  Conflictos: r => parrafo('X exige fases separadas. P se permite cediendo el paso.') + tabla(r.conflictos) +
    h2('Puntos de conflicto') + figura('planta', 'Planta con los puntos de conflicto', 'media'),
  Entretiempos: r => parrafo('Segundos desde el fin del verde de la fila hasta el verde de la columna.') + tabla(r.entretiempos) +
    h2('Cálculo que rige en cada par') + tabla(r.detalle),
  Fases: (r, p) => p && h2('Movimientos por fase') + figura('fases', 'Diagrama de fases') +
    h2('Tiempos en el ciclo') + figura('tiempos', 'Diagrama de tiempos'),
  Planeamiento: (r, p) => p && h2(`Ciclo total: ${p.ciclo} s`) + tabla(p.planeamiento, [1]) +
    h2('Tiempos por grupo semafórico') + tabla(p.grupos, [1]),
  Desempeño: (r, p) => p && h2('Capacidad y nivel de servicio') + tabla(p.desempeno) + h2('Carga por carril') + tabla(r.carriles),
  Contraste: (r, p) => p?.contraste.length ? parrafo('Lo que dan las fórmulas de Ingeniería de Tránsito (Cal y Mayor y Cárdenas, 9.ª edición) para el plan elegido. Sirve para comparar: el plan no cambia con esta página.') +
    p.contraste.map(([titulo, nota, t], i) => h2(titulo) + tabla(t, i ? [] : [0]) + parrafo(esc(nota))).join('') : p && parrafo('Este plan opera sin semáforos: no hay un ciclo para contrastar.'),
  Alternativas: r => tabla(r.alternativas, [9]),
  Vissim: (r, p) => {
    if (!p) return '';
    const nuevo = h2('Archivo .sig nuevo') + (p.vissim
    ? parrafo('Lleva un programa por alternativa, con el plan elegido arriba como programa 1, y la matriz de entretiempos. Los números son los grupos de señales que se asignan a las cabezas en Vissim.') +
      '<div class="fila"><button data-sig="nuevo" class="descarga">Exportar .sig nuevo</button></div>' + tabla(p.vissim, [3])
    : parrafo('Este plan opera sin semáforos: no hay un programa de señales para exportar.'));
    const existente = h2('Completar un .sig existente') + sigExistente(r.sig);
    return r.sig ? existente + nuevo : nuevo + existente;
  },
};
function sigExistente(s) {
  const abrir = t => `<button data-sig="abrir">${t}</button>`;
  if (!s) return parrafo('HASIC empareja los grupos por su código (1, 5, 91, 21, 31…), revisa los tiempos de cada programa y agrega la matriz de entretiempos. No cambia los programas que trae el archivo.') + abrir('Abrir .sig existente');
  const lista = (t, l) => l.length ? `<p><b>${t}:</b> ${esc(l.join(', '))}.</p>` : '';
  return `<p id="sig-nombre"><b>${esc(s.nombre)}</b></p><div class="fila">${s.con_pareja ? '<button data-sig="completo" class="descarga">Guardar .sig completado</button>' : ''}${abrir('Abrir otro .sig')}<button data-sig="quitar">Quitar</button></div>` +
    (s.con_pareja ? parrafo(s.con_plan ? 'El archivo completado lleva la matriz y, como un programa más, el plan elegido arriba.'
      : 'El archivo completado lleva la matriz. El plan de HASIC no se agrega porque los grupos de los dos no coinciden uno a uno.')
      : parrafo('Ningún grupo del archivo tiene el código de un grupo de esta intersección.')) +
    lista('Grupos del .sig que no están en esta intersección, sin entretiempo', s.ajenos) + lista('Grupos de HASIC que el .sig no tiene', s.sueltos) +
    h2('Tiempos por revisar') + (s.filas ? parrafo('Dependen de la geometría, las velocidades y los movimientos permitidos que tenga el dibujo: confírmelos antes de concluir que el programa incumple.') + tabla(s.filas, [1, 2])
      : parrafo(s.con_pareja ? 'Los programas del archivo cumplen los entretiempos y los verdes mínimos calculados.' : 'No hay grupos para comparar.')) +
    h2('Emparejamiento de grupos') + tabla(s.parejas, [2]);
}
let filtro = '';  // del Diagnóstico: un resultado, o todos
const verPagina = n => $('p-resultados').querySelector(`[data-tab="${n}"]`).click();
$('pagina').addEventListener('click', e => {
  const sig = e.target.dataset.sig;
  if (sig === 'abrir') $('archivo-sig').click();
  else if (sig === 'quitar') pedir('cargar_sig').then(calcular);
  else if (sig) exportarSig(sig === 'completo');
  if (e.target.dataset.filtro !== undefined) { filtro = e.target.dataset.filtro; pintarPagina(); }
});
function pintarPagina() {
  const enDibujo = tab.resultados === 'Dibujo';
  $('dibujo').hidden = !enDibujo;
  $('pagina').hidden = enDibujo;
  if (enDibujo || !res) return;
  $('pagina').innerHTML = res.error ? parrafo('Corrija los datos para ver los resultados.')
    : MODOS[modo].paginas[tab.resultados](res, res.planes[plan]) || parrafo('No hay un plan para mostrar.');
  $('pagina').querySelectorAll('[data-figura]').forEach(mostrarFigura);
}

const figuras = new Map();
function olvidarFiguras() {
  for (const u of figuras.values()) u.then(URL.revokeObjectURL, () => {});
  figuras.clear();
}
async function mostrarFigura(caja) {
  const nombre = caja.dataset.figura, clave = nombre === 'planta' ? nombre : `${nombre}-${plan}`;
  if (!figuras.has(clave)) {
    figuras.set(clave, pedir('figura', nombre, plan).then(b => URL.createObjectURL(new Blob([b], {type: 'image/png'}))));
  }
  try {
    const img = new Image();
    img.src = await figuras.get(clave);
    img.alt = caja.dataset.texto;
    img.className = `figura ${caja.className}`;
    caja.replaceChildren(img);
  } catch (e) {
    figuras.delete(clave);
    caja.firstChild.textContent = `No se pudo preparar la figura. ${e.message}`;
  }
}

function pestanas(lugar, nombres, alCambiar) {
  const caja = $(`p-${lugar}`);
  caja.innerHTML = nombres.map(n => `<button role="tab" data-tab="${n}">${n}</button>`).join('');
  const marcar = () => caja.querySelectorAll('button').forEach(b => b.setAttribute('aria-selected', b.dataset.tab === tab[lugar]));
  caja.onclick = e => {
    const n = e.target.dataset.tab;
    if (n) { tab[lugar] = n; marcar(); alCambiar(); }
  };
  marcar();
}

// --- formularios ---------------------------------------------------------------------------
const TIPOS = ['livianos', 'buses', 'camiones', 'motos', 'bicicletas'];
// número: [título, ruta, mínimo, máximo, decimales, unidad, ayuda]
const num = (titulo, ruta, min, max, dec = 2, unidad = '', ayuda = '') => {
  const id = `f-${ruta.join('-')}`;
  return `<div class="campo"><label for="${id}">${titulo}${ayuda ? `<small>${ayuda}</small>` : ''}</label><div class="valor">
    <input id="${id}" inputmode="decimal" autocomplete="off" data-num='${JSON.stringify({ruta, min, max, dec})}'><span>${unidad}</span></div></div>`;
};
const marca = (titulo, ruta, ayuda = '') =>
  `<label class="marca"><input type="checkbox" id="f-${ruta.join('-')}" data-marca='${JSON.stringify(ruta)}'>${titulo}${ayuda ? `<small class="suave"><br>${ayuda}</small>` : ''}</label>`;
const texto = (titulo, ruta, area) => `<div class="campo ancho"><label for="f-${ruta.join('-')}">${titulo}</label>${
  area ? `<textarea rows="4" id="f-${ruta.join('-')}" data-texto='${JSON.stringify(ruta)}'></textarea>`
       : `<input id="f-${ruta.join('-')}" autocomplete="off" data-texto='${JSON.stringify(ruta)}'>`}</div>`;
const lista = (titulo, ruta, opciones) => `<div class="campo"><label for="f-${ruta.join('-')}">${titulo}</label>
  <select id="f-${ruta.join('-')}" data-texto='${JSON.stringify(ruta)}'>${Object.entries(opciones).map(([v, t]) => `<option value="${v}">${t}</option>`).join('')}</select></div>`;
const accion = (titulo, ...op) => `<button data-op='${JSON.stringify(op)}'>${titulo}</button>`;
const leer = ruta => MODOS[modo].leer(ruta);

const panelParametros = (p, fases = 6) => h2('Organización de fases') +
      marca('Izquierda permisiva (cede ante el directo opuesto)', p('izquierda_permisiva'), 'El Manual 2024 (4.4.1) exige flecha verde en vías de doble sentido.') +
      marca('Giros junto con peatones paralelos', p('giro_con_peatones'), 'Los vehículos que giran ceden el paso a los peatones de la cebra de salida.') +
      marca('Fase peatonal exclusiva (todo rojo vehicular)', p('fase_peatonal_exclusiva')) +
      num('Máximo de fases', p('max_fases'), 2, fases, 0) +
      h2('Ciclo y verdes') +
      lista('Método', p('metodo_ciclo'), {webster: 'Webster', rilsa: 'RILSA, saturación objetivo', fijo: 'Ciclo fijo'}) +
      num('Ciclo fijo', p('ciclo_fijo'), 20, 240, 0, 's') + num('Ciclo mínimo', p('ciclo_minimo'), 20, 120, 0, 's') +
      num('Ciclo máximo', p('ciclo_maximo'), 60, 240, 0, 's') + num('Redondear a múltiplos de', p('multiplo_ciclo'), 1, 10, 0, 's') +
      num('Saturación objetivo', p('saturacion_objetivo'), 0.5, 1) +
      num('Verde mínimo vehicular', p('verde_minimo_vehicular'), 5, 30, 0, 's') + num('Verde mínimo peatonal', p('verde_minimo_peatonal'), 4, 30, 0, 's') +
      num('Pérdida al arranque', p('perdida_arranque'), 0, 6, 0, 's') + num('Ganancia en amarillo', p('ganancia_amarillo'), 0, 6, 0, 's') +
      h2('Entretiempos (Manual 2024, 4.4.4, y RILSA 2.5)') +
      lista('Amarillo', p('metodo_amarillo'), {rilsa: 'RILSA, por velocidad', cinematico: 'Reacción y frenado'}) +
      num('Tiempo de reacción', p('tiempo_reaccion'), 0.5, 3, 1, 's') + num('Desaceleración', p('desaceleracion'), 1.5, 4.5, 1, 'm/s²') +
      num('Rojo y amarillo', p('rojo_amarillo'), 0, 3, 0, 's', 'Aviso antes del verde, dentro del entretiempo') +
      num('Sobrepaso, directo', p('sobrepaso_directo'), 0, 6, 1, 's') + num('Sobrepaso, giros', p('sobrepaso_giro'), 0, 6, 1, 's') +
      num('Sobrepaso, bicicletas', p('sobrepaso_bicicleta'), 0, 6, 1, 's') + num('Sobrepaso, peatones', p('sobrepaso_peaton'), 0, 6, 1, 's') +
      num('Despeje, directo', p('v_despeje_directo'), 3, 20, 1, 'm/s') + num('Despeje, giros', p('v_despeje_giro'), 2, 15, 1, 'm/s') +
      num('Despeje, giros cerrados', p('v_despeje_giro_cerrado'), 2, 15, 1, 'm/s', 'Radio menor a 10 m. El Manual fija 5 m/s') +
      num('Longitud del vehículo', p('longitud_vehiculo'), 0, 25, 1, 'm') +
      num('Velocidad de entrada', p('v_entrada_vehiculo'), 10, 80, 1, 'km/h', '25.2 km/h (7 m/s) en el Manual; 40 km/h en RILSA') +
      num('Velocidad del peatón', p('v_peaton'), 0.6, 1.5, 2, 'm/s') +
      marca('Calcular el despeje de las bicicletas', p('despeje_bicicletas'), 'Desactívela solo si los ciclistas tienen semáforo propio.') +
      num('Despeje, bicicletas', p('v_despeje_bicicleta'), 1, 10, 1, 'm/s') +
      h2('Demanda y capacidad') +
      lista('Capacidad', p('metodo_capacidad'), {webster: 'Radios de giro (Webster)', ajustada: 'Saturación ajustada (Ingeniería de Tránsito)'}) +
      parrafo('La saturación ajustada tiene en cuenta el ancho del carril, los peatones, el flujo opuesto, el estacionamiento y los paraderos. La pestaña Contraste compara los dos métodos.') +
      TIPOS.map(t => num(`Equivalencia, ${t}`, p(`eq_${t}`), 0, 6)).join('') +
      num('Equivalencia, izquierda opuesta', p('eq_izquierda_opuesta'), 1, 5) +
      num('Saturación base por carril', p('saturacion_base'), 800, 2400, 0, 'ADE/hv') +
      num('Factor del sitio', p('factor_sitio'), 0.5, 1.2, 2, '', '1.20 bueno; 1.00 promedio; 0.85 pobre');

// Datos de operación de un acceso. `r` da la ruta de cada uno: llegadas, cola, anterior, estacionamiento, maniobras y buses.
const camposOperacion = r => num('Tipo de llegada', r.llegadas, 1, 6, 0, '', '1: grupos densos en rojo. 3: al azar. 5: grupos densos en verde. 6: progresión excepcional') +
  num('Cola inicial por carril', r.cola, 0, 500, 0, 'veh', 'La que ya espera al empezar los 15 minutos') +
  num('Saturación de la intersección anterior', r.anterior, 0, 1, 2, '', '0 si está aislada') +
  marca('Estacionamiento junto al carril derecho', r.estacionamiento, 'A menos de 76 m de la línea de parada.') +
  num('Maniobras de estacionamiento', r.maniobras, 0, 180, 0, 'por hora') +
  num('Buses que paran junto al carril derecho', r.buses, 0, 250, 0, 'por hora', 'A menos de 76 m de la línea de parada') +
  parrafo('El estacionamiento y los buses solo cuentan con la saturación ajustada, en Parámetros, Capacidad.');

const PANELES = {
  Acceso() {
    const a = est.acceso, r = (...x) => ['accesos', a, ...x], acc = est.inter.accesos[a];
    return `<div class="campo ancho" style="margin-top:12px"><label for="elegir">Acceso</label><select id="elegir">${
      est.accesos.map(([k, n]) => `<option value="${k}"${k === a ? ' selected' : ''}>${n}</option>`).join('')}</select></div>` +
      h2('Carriles de entrada, del separador al andén') +
      acc.carriles.map((c, i) => `<div class="carril">${num(`Carril ${i + 1}, ancho`, r('carriles', i, 'ancho'), 2, 7, 2, 'm')}
        <div class="giros">${est.giros[a].map(([g, rotulo]) => `<label><input type="checkbox" id="g-${i}-${g}" data-giro='${JSON.stringify([a, i, g])}'>${esc(rotulo)}</label>`).join('')}</div></div>`).join('') +
      `<div class="fila">${accion('Agregar carril', 'agregar_carril', a)}${accion('Quitar carril', 'quitar_carril', a)}</div>` +
      h2('Calzada') +
      num('Carriles de salida', r('carriles_salida'), 0, 6, 0) +
      num('Ancho por carril de salida', r('ancho_carril_salida'), 2, 7, 2, 'm') +
      num('Separador', r('separador'), 0, 30, 2, 'm') +
      num('Radio de esquina', r('radio_esquina'), 0, 40, 1, 'm', 'Esquina a la derecha de quien entra') +
      num('Velocidad', r('velocidad'), 10, 100, 0, 'km/h') +
      num('Pendiente', r('pendiente'), -15, 15, 1, '%', 'Positiva si el vehículo sube al llegar') +
      h2('Operación') +
      camposOperacion({llegadas: r('tipo_llegada'), cola: r('cola_inicial'), anterior: r('saturacion_aguas_arriba'), estacionamiento: r('estacionamiento'), maniobras: r('maniobras'), buses: r('buses_paradero')}) +
      h2('Cruce peatonal') +
      marca('Tiene cebra', r('cebra', 'existe')) +
      num('Ancho de la cebra', r('cebra', 'ancho'), 1, 12, 2, 'm') +
      `<label class="marca"><input type="checkbox" id="medir">Medir la longitud sobre el dibujo</label>` +
      num('Longitud del cruce', r('cebra', 'longitud'), 1, 80, 2, 'm') +
      num('Retranqueo', r('cebra', 'retranqueo'), 0, 15, 2, 'm', 'Del borde de la calzada que se cruza al inicio de la cebra') +
      num('Volumen peatonal', r('cebra', 'volumen'), 0, 20000, 0, 'peat/h') +
      marca('El separador sirve de refugio', r('cebra', 'refugio')) +
      h2('Semáforos y señales') +
      num('Caras vehiculares', r('caras_semaforo'), 0, 8, 0) +
      num('Caras peatonales', r('cebra', 'caras_peatonales'), 0, 8, 0) +
      num('Línea de detención a cebra', r('distancia_detencion'), 0, 15, 2, 'm') +
      num('Ancho de la línea', r('ancho_linea_detencion'), 0.1, 1, 2, 'm') +
      num('Distancia de la señal SP-23', r('distancia_sp23'), 0, 500, 0, 'm', 'Déjela vacía si no hay señal') +
      h2('Accesos') + `<div class="fila">${est.faltan.map(([k, n]) => accion(`Agregar acceso ${n}`, 'agregar_acceso', k)).join('')}${
        est.accesos.length > 2 ? accion('Quitar este acceso', 'quitar_acceso', a) : ''}</div>` +
      h2('Islas') + parrafo('Se dibujan, pero no cambian las trayectorias ni los tiempos.') +
      est.inter.islas.map((_, i) => `<div class="carril"><b>Isla ${i + 1}</b>${
        num('Largo', ['islas', i, 'largo'], 0.5, 60, 1, 'm') + num('Ancho', ['islas', i, 'ancho'], 0.3, 30, 1, 'm') +
        num('Rotación', ['islas', i, 'rotacion'], -360, 360, 0, 'grados')}<div class="fila">${accion('Eliminar isla', 'quitar_isla', i)}</div></div>`).join('') +
      `<div class="fila">${accion('Agregar isla rectangular', 'agregar_isla', 14, 14, 'rectangular')}${accion('Agregar isla triangular', 'agregar_isla', 14, 14, 'triangular')}</div>`;
  },
  Volúmenes() {
    return parrafo('Vehículos por hora. Puede pegar un bloque copiado de Excel desde cualquier celda.') +
      `<div class="scroll"><table class="rejilla" id="volumenes"><thead><tr><th>Movimiento</th><th>Livianos</th><th>Buses</th><th>Camiones</th><th>Motos</th><th>Bicis</th><th>FHP</th><th>Total</th></tr></thead><tbody>${
      est.movimientos.map(([a, g, rotulo], i) => `<tr><th scope="row">${esc(rotulo)}</th>${[...TIPOS, 'fhp'].map((t, j) =>
        `<td><input id="v-${i}-${j}" inputmode="decimal" autocomplete="off" aria-label="${esc(rotulo)}, ${t}" data-celda='${JSON.stringify(['accesos', a, 'volumenes', g, t])}'></td>`).join('')}<td class="total" data-total="${a} ${g}"></td></tr>`).join('')}</tbody></table></div>`;
  },
  Parámetros: () => panelParametros(c => ['parametros', c]),
  'Plan existente'() {
    return parrafo('Ingrese las fases del plan que opera hoy para revisar su seguridad y compararlo. Escriba los movimientos separados por comas, por ejemplo: 1, 9(1), 2, 9(2), 23, 24.') +
      `<div class="scroll"><table class="rejilla"><thead><tr><th>Fase</th><th>Movimientos</th><th>Verde</th><th>Amarillo</th><th>Todo rojo</th><th></th></tr></thead><tbody>${
      est.inter.plan_existente.map((_, i) => `<tr><th scope="row">${i + 1}</th><td><input class="largo" id="pm-${i}" autocomplete="off" aria-label="Movimientos de la fase ${i + 1}" data-movs="${i}"></td>${
        ['verde', 'amarillo', 'todo_rojo'].map(c => `<td><input id="p-${i}-${c}" inputmode="decimal" autocomplete="off" aria-label="${c.replace('_', ' ')} de la fase ${i + 1}" data-celda='${JSON.stringify(['plan_existente', i, c])}'></td>`).join('')}<td>${accion('Quitar', 'quitar_fase', i)}</td></tr>`).join('')}</tbody></table></div>
      <div class="fila">${accion('Agregar fase', 'agregar_fase')}</div>`;
  },
  Proyecto() {
    return h2('Identificación') + texto('Nombre', ['nombre']) + texto('Ciudad', ['ciudad']) + texto('Analista', ['analista']) +
      texto('Fecha', ['fecha']) + texto('Periodo', ['periodo']) + texto('Notas', ['notas'], true) +
      h2('Señalización de la intersección') +
      marca('Demarcación No Bloquear Cruce', ['demarcacion_no_bloquear']) + marca('Señal vertical SR-47', ['senal_sr47']) +
      parrafo(`HASIC ${esc(est.version)}. Lo que edita queda en este navegador. Use Archivo, Guardar archivo, para conservar una copia; se abre también en la versión de escritorio. HASIC es software libre (MIT); usa Pyodide, NumPy, Matplotlib, openpyxl y ReportLab.`);
  },
};

// Rehace el formulario solo si cambió su estructura; si no, actualiza los valores en su sitio
// para no perder el foco ni un clic a medio hacer.
let estructura = '';
function pintarPanel() {
  const m = MODOS[modo], firma = JSON.stringify([tab.datos, modo, ...m.firma()]);
  if (firma !== estructura) {
    const foco = document.activeElement?.id, cambio = !estructura || JSON.parse(estructura)[0] !== tab.datos;
    estructura = firma;
    $('panel').innerHTML = m.paneles[tab.datos]();
    if (cambio) $('panel').scrollTop = 0;
    if (foco && !$(foco)?.matches?.(':focus')) $('panel').querySelector(`#${CSS.escape(foco)}`)?.focus();
  }
  const poner = (e, v) => {
    if (e.value !== v && !(e === document.activeElement && e.dataset.sucio)) e.value = v;
    e.dataset.previo = v;
  };
  const p = $('panel');
  p.querySelectorAll('[data-num]').forEach(e => {
    const {ruta} = JSON.parse(e.dataset.num);
    let v = leer(ruta);
    if (/^(cebra,longitud|crosswalk,length_m)$/.test(ruta.slice(-2))) { e.disabled = v === null; v ??= est.cebras[est.acceso]; }
    poner(e, v === null ? '' : String(+(+v).toFixed(3)));
  });
  p.querySelectorAll('[data-celda]').forEach(e => {
    const ruta = JSON.parse(e.dataset.celda);
    poner(e, String(leer(ruta) ?? (/fhp|phf/.test(ruta.at(-1)) ? 1 : 0)));
  });
  p.querySelectorAll('[data-texto]').forEach(e => poner(e, leer(JSON.parse(e.dataset.texto)) ?? ''));
  m.valores(p, poner);
  p.querySelectorAll('[data-movs]').forEach(e => poner(e, est.inter.plan_existente[e.dataset.movs].movimientos.join(', ')));
  p.querySelectorAll('[data-marca]').forEach(e => { e.checked = leer(JSON.parse(e.dataset.marca)); });
}

const MODOS = {simple: {
  clave: 'hasic.documento',
  paneles: PANELES,
  paginas: PAGINAS,
  leer: ruta => ruta.reduce((o, k) => o?.[k], est.inter),
  firma: () => [est.acceso, est.accesos, est.giros[est.acceso], est.movimientos,
    est.inter.accesos[est.acceso].carriles.length, est.inter.islas.length, est.inter.plan_existente.length],
  valores(p) {
    p.querySelectorAll('[data-giro]').forEach(e => {
      const [a, i, g] = JSON.parse(e.dataset.giro);
      e.checked = est.inter.accesos[a].carriles[i].giros.includes(g);
    });
    p.querySelectorAll('[data-total]').forEach(e => {
      const [a, g] = e.dataset.total.split(' '), v = est.inter.accesos[a].volumenes[g];
      e.textContent = v ? +TIPOS.reduce((s, t) => s + v[t], 0).toFixed(2) : 0;
    });
    if ($('medir')) $('medir').checked = est.inter.accesos[est.acceso].cebra.longitud === null;
  },
  resumen: () => [],
  nombre: () => est.inter.nombre,
  longitudCebra: () => ['accesos', est.acceso, 'cebra', 'longitud'],
  ayuda: 'Clic en una vía para elegirla. Arrastre los cuadros azules para cambiar medidas y el círculo para girar. Clic derecho, o toque sostenido, para carriles, accesos e islas.',
  elegir: donde => cambiar('seleccionar', donde[0]),
  menu: menuSimple,
  cambio: () => false,
}};

// Acepta coma o punto decimal.
function aNumero(s) {
  const n = /^\s*[-+]?(\d+([.,]\d*)?|[.,]\d+)\s*$/.test(s) ? Number(s.trim().replace(',', '.')) : NaN;
  return Math.abs(n) < 1e9 ? n : null;
}
const celdaValida = (ruta, n) => n !== null && (/fhp|phf/.test(ruta.at(-1)) ? n > 0 && n <= 1 : n >= 0);

$('panel').addEventListener('input', e => { e.target.dataset.sucio = '1'; });
$('panel').addEventListener('change', e => {
  const c = e.target, d = c.dataset;
  delete d.sucio;
  if (MODOS[modo].cambio(c)) return;
  if (c.id === 'elegir') cambiar('seleccionar', c.value);
  else if (c.id === 'medir') {
    fijar([MODOS[modo].longitudCebra(), c.checked ? null : est.cebras[est.acceso]]);
  } else if (d.num) {
    const {ruta, min, max, dec} = JSON.parse(d.num), campo = ruta.at(-1);
    let n = aNumero(c.value);
    if (/^(distancia_sp23|sp23_m)$/.test(campo) && (!c.value.trim() || n === 0)) { fijar([ruta, null]); return; }
    if (n === null) { c.value = d.previo; nota('Escriba un número.'); return; }
    if (n < min || n > max) nota(`El valor debe estar entre ${min} y ${max}. Se ajustó.`);
    n = +Math.min(max, Math.max(min, n)).toFixed(dec);
    c.value = String(n);
    if (campo === 'carriles_salida') cambiar('operar', 'salidas', ruta[1], n);
    else fijar([ruta, n]);
  } else if (d.celda) {
    const ruta = JSON.parse(d.celda), n = aNumero(c.value);
    if (celdaValida(ruta, n)) { c.value = String(n); fijar([ruta, n]); }
    else { c.value = d.previo; nota(/fhp|phf/.test(ruta.at(-1)) ? 'El FHP debe estar entre 0 y 1.' : 'Escriba un número mayor o igual a cero.'); }
  } else if (d.movs) {
    fijar([['plan_existente', +d.movs, 'movimientos'], c.value.split(',').map(s => s.trim()).filter(Boolean)]);
  } else if (d.marca) fijar([JSON.parse(d.marca), c.checked]);
  else if (d.giro) cambiar('operar', 'giro', ...JSON.parse(d.giro));
  else if (d.texto) fijar([JSON.parse(d.texto), c.value]);
});
$('panel').addEventListener('click', e => {
  const b = e.target.closest('[data-op]');
  if (b) operar(...JSON.parse(b.dataset.op));
});
$('panel').addEventListener('keydown', e => {
  if (e.key !== 'Enter' || !e.target.matches('input')) return;
  const m = e.target.id.match(/^v-(\d+)-(\d+)$/), abajo = m && $(`v-${+m[1] + 1}-${m[2]}`);
  if (abajo) { abajo.focus(); abajo.select(); } else e.target.blur();
});
$('panel').addEventListener('paste', e => {
  const m = e.target.id?.match(/^v-(\d+)-(\d+)$/), t = e.clipboardData.getData('text');
  if (!m || !/[\t\n]/.test(t.trim())) return;
  e.preventDefault();
  const cambios = [];
  let malas = 0;
  t.replace(/\s+$/, '').split(/\r?\n/).forEach((f, i) => f.split('\t').forEach((s, j) => {
    const c = $(`v-${+m[1] + i}-${+m[2] + j}`);
    if (!c) return;
    const ruta = JSON.parse(c.dataset.celda), n = aNumero(s);
    if (celdaValida(ruta, n)) cambios.push([ruta, n]); else malas++;
  }));
  delete e.target.dataset.sucio;
  if (cambios.length) fijar(...cambios);
  nota(`Valores pegados: ${cambios.length}.${malas ? ` Omitidos por no ser números válidos: ${malas}.` : ''}`);
});

// --- dibujo ----------------------------------------------------------------------------------
const plano = $('plano');
let regla = null;  // herramienta Medir, mientras está activa (editor/medir.js)
let vista = null;  // {x, y, r}: centro y media anchura visible, en metros
let ajustada = true;
const escala = () => Math.min(plano.clientWidth, plano.clientHeight) / (2 * vista.r) || 1;  // píxeles por metro
function encuadrar() {
  if (!est) return;
  // Durante un arrastre la vista no se ajusta: si no, el elemento se escaparía del cursor.
  if ((ajustada && !gesto?.control) || !vista) vista = {x: 0, y: 0, r: est.radio};
  const k = escala(), w = plano.clientWidth / k, h = plano.clientHeight / k;
  if (w && h) plano.setAttribute('viewBox', `${vista.x - w / 2} ${vista.y - h / 2} ${w} ${h}`);
}
// Borde claro para que los rótulos se lean sobre la calzada.
const HALO = ' stroke="#eef1ea" stroke-width=".5" stroke-linejoin="round" paint-order="stroke"';
const FORMA = {
  p: ([, pts, relleno, borde]) => `<polygon points="${pts.join(' ')}" fill="${relleno}"${borde ? ` stroke="${borde}" stroke-width=".12"` : ''}/>`,
  l: ([, pts, color, ancho, trazos]) => `<polyline points="${pts.join(' ')}" fill="none" stroke="${color}" stroke-width="${ancho}"${trazos ? ' stroke-dasharray="1.7 1.4"' : ''}/>`,
  c: ([, x, y, r, relleno, borde]) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${relleno}"${borde ? ` stroke="${borde}" stroke-width=".15"` : ''}/>`,
  s: ([, x, y]) => {  // tres luces, con un tamaño mínimo en pantalla
    const h = Math.max(2.4, 17 / escala()), r = h * 0.12;
    return `<rect x="${x - h * 0.21}" y="${y - h / 2}" width="${h * 0.42}" height="${h}" rx="${h * 0.1}" fill="#1f2328" stroke="#fff" stroke-width="${h * 0.05}"/>${
      ['#e5484d', '#ffc20e', '#30a46c'].map((c, i) => `<circle cx="${x}" cy="${y + (i - 1) * h * 0.29}" r="${r}" fill="${c}"/>`).join('')}`;
  },
  t: ([, x, y, s, alto, negrita, acceso, color]) => `<text x="${x}" y="${y}" font-size="${alto * 1.25}"${color ? '' : HALO} fill="${color ?? (acceso === est.acceso ? '#1f66bd' : '#1f2328')}"${negrita ? ' font-weight="800"' : ''}>${esc(s)}</text>`,
};
// Rótulos junto a un borde: nunca más pequeños de lo legible, y separados entre sí.
function rotulos(formas) {
  const k = escala(), cajas = [], choca = (a, b) => Math.abs(a[0] - b[0]) < (a[2] + b[2]) / 2 && Math.abs(a[1] - b[1]) < (a[3] + b[3]) / 2;
  for (const f of formas) if (f[0] === 's') { const h = Math.max(2.4, 17 / k); cajas.push([f[1], f[2], h * 0.5, h]); }
  return formas.filter(f => f[0] === 'r').map(([, x, y, dx, dy, s, alto, negrita, acceso]) => {
    const t = Math.max(alto * 1.25, (negrita ? 15 : 13) / k), w = s.length * t * 0.56, h = t * 1.15, m = 5 / k;
    let d = m + Math.abs(dx) * w / 2 + Math.abs(dy) * h / 2;
    const caja = () => [x + dx * d, y + dy * d, w + m, h + m / 2];
    for (let i = 0; i < 12 && cajas.some(c => choca(c, caja())); i++) d += t / 2;
    const c = caja();
    cajas.push(c);
    return `<text class="rotulo" x="${c[0]}" y="${c[1]}" font-size="${t}"${HALO.replace('.5"', `${t * 0.22}"`)} fill="${acceso === est.acceso ? '#1f66bd' : '#1f2328'}"${negrita ? ' font-weight="800"' : ''}>${esc(s)}</text>`;
  }).join('');
}
function pintarPlano() {
  encuadrar();
  const r = Math.max(0.65, 6 / escala());
  const pintar = l => l.map(f => FORMA[f[0]]?.(f) ?? '').join(''), cabeza = f => f[0] === 's';
  // Los semáforos van encima de las islas y de los puntos de conflicto.
  plano.innerHTML = pintar(est.formas.filter(f => !cabeza(f))) + pintar(est.formas.filter(cabeza)) + rotulos(est.formas) + est.controles.filter(c => !c.zona).map(c => {
    const redondo = ['rumbo', 'isla', 'vertice'].includes(c.tipo);
    return `<rect class="control ${c.tipo}" x="${c.x - r}" y="${c.y - r}" width="${2 * r}" height="${2 * r}" rx="${redondo ? r : 0}" stroke-width="${r / 4}"><title>${esc(c.ayuda)}</title></rect>`;
  }).join('') + (regla?.dibujo() ?? '');
}
new ResizeObserver(() => { if (est && plano.clientWidth) pintarPlano(); }).observe(plano);

function mundo(e) {
  const c = plano.getBoundingClientRect(), k = escala();
  return [vista.x + (e.clientX - c.left - c.width / 2) / k, vista.y + (e.clientY - c.top - c.height / 2) / k];
}
function controlEn(e) {
  const [x, y] = mundo(e), limite = (e.pointerType === 'touch' ? 24 : 12) / escala();
  const d = c => Math.hypot(c.x - x, c.y - y);
  // Sobre la isla elegida, sus controles y ella misma van antes que un semáforo o una línea de parada.
  const tomada = est.controles.some(c => c.elegida && dentro(x, y, c.zona));
  const cerca = est.controles.filter(c => d(c) <= limite && !(tomada && ['semaforo', 'linea'].includes(c.tipo))).sort((a, b) => d(a) - d(b))[0];
  if (cerca) return cerca;
  // La superficie de una isla también se arrastra, desde donde se tome.
  const isla = est.controles.findLast(c => c.zona && dentro(x, y, c.zona));
  return isla && {...isla, dx: x - isla.x, dy: y - isla.y};
}
function dentro(x, y, puntos) {
  let si = false;
  puntos.forEach(([x0, y0], i) => {
    const [x1, y1] = puntos[(i + 1) % puntos.length];
    if ((y0 > y) !== (y1 > y) && x < x0 + (y - y0) * (x1 - x0) / (y1 - y0)) si = !si;
  });
  return si;
}
function acercar(f, x = vista.x, y = vista.y) {
  const r = Math.min(200, Math.max(5, vista.r / f));
  f = vista.r / r;
  vista = {x: x + (vista.x - x) / f, y: y + (vista.y - y) / f, r};
  ajustada = false;
  pintarPlano();
}

const dedos = new Map();
let gesto = null;  // {control} | {pan} mientras se arrastra
let relojToque;
let enviando = false, pendiente = null;
async function mover(args) {  // un solo envío a la vez; si llegan más, queda el último
  pendiente = args;
  if (enviando) return;
  enviando = true;
  while (pendiente) {
    const a = pendiente;
    pendiente = null;
    try { est = JSON.parse(await pedir('mover', ...a)); } catch (e) { nota(e.message); break; }
    pintarPlano(); pintarPanel(); pintarAvisos();
    const c = est.controles.find(c => c.tipo === a[0] && c.indice === a[1]);
    if (c) nota(c.ayuda, 1500);
  }
  enviando = false;
}
plano.addEventListener('pointerdown', e => {
  if (!est || e.button === 2) return;
  cerrarMenus();
  plano.setPointerCapture(e.pointerId);
  dedos.set(e.pointerId, e);
  clearTimeout(relojToque);
  if (dedos.size > 1) { if (!gesto?.control) gesto = {pellizco: true}; return; }
  const control = regla ? null : controlEn(e);
  gesto = control ? {control} : {pan: e, movido: false};
  if (e.pointerType === 'touch') {
    relojToque = setTimeout(() => {
      if (gesto && !gesto.movido && !regla) { gesto = null; menuDibujo(e); }
    }, 550);
  }
});
plano.addEventListener('pointermove', e => {
  if (!est) return;
  const antes = dedos.get(e.pointerId);
  if (!antes && regla) { regla.mover(...mundo(e)); return; }
  if (!antes) { plano.style.cursor = controlEn(e) ? 'move' : ''; return; }
  if (!gesto) return;
  if (gesto.pellizco && dedos.size === 2) {
    const otro = [...dedos.entries()].find(([k]) => k !== e.pointerId)[1];
    const d = p => Math.hypot(p.clientX - otro.clientX, p.clientY - otro.clientY);
    acercar(d(e) / Math.max(1, d(antes)), ...mundo(otro));
  } else if (!gesto.pellizco) {
    const ini = gesto.inicio ??= antes;
    if (!gesto.movido && Math.hypot(e.clientX - ini.clientX, e.clientY - ini.clientY) < 4) return;
    gesto.movido = true;
    clearTimeout(relojToque);
    if (gesto.control) {
      const {tipo, indice, dx = 0, dy = 0} = gesto.control, [x, y] = mundo(e);
      mover([tipo, indice, x - dx, y - dy]);
    }
    else {
      const k = escala();
      vista = {...vista, x: vista.x - (e.clientX - gesto.pan.clientX) / k, y: vista.y - (e.clientY - gesto.pan.clientY) / k};
      gesto.pan = e;
      ajustada = false;
      encuadrar();
    }
  }
  dedos.set(e.pointerId, e);
});
async function levantar(e) {
  clearTimeout(relojToque);
  if (!dedos.delete(e.pointerId) || dedos.size) return;
  const g = gesto;
  gesto = null;
  if (g?.control && g.movido) {
    while (enviando) await new Promise(r => setTimeout(r, 10));
    cambiar('soltar');
  } else if (regla && g?.pan && !g.movido && e.type === 'pointerup') regla.clic(...mundo(e));
  else if ((g?.pan || g?.control?.zona) && !g.movido && e.type === 'pointerup') {
    const donde = JSON.parse(await pedir('bajo', ...mundo(e)));
    if (donde) MODOS[modo].elegir(donde);
  }
}
plano.addEventListener('pointerup', levantar);
plano.addEventListener('pointercancel', levantar);
plano.addEventListener('wheel', e => {
  e.preventDefault();
  if (est) acercar(Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.0015)), ...mundo(e));
}, {passive: false});
$('b-mas').onclick = () => est && acercar(1.3);
$('b-menos').onclick = () => est && acercar(1 / 1.3);
$('b-ajustar').onclick = () => { ajustada = true; if (est) pintarPlano(); };
$('ver-conflictos').onchange = e => { document.body.classList.toggle('puntos', e.target.checked); cambiar('conflictos', e.target.checked); };

// --- menús ------------------------------------------------------------------------------------
function cerrarMenus() {
  $('contexto').hidden = $('m-archivo').hidden = true;
  $('b-archivo').setAttribute('aria-expanded', 'false');
}
plano.addEventListener('contextmenu', e => { e.preventDefault(); if (est && e.pointerType !== 'touch') menuDibujo(e); });
async function menuDibujo(e) {
  const lista = [];
  const boton = (t, op, activa) => lista.push(`<button data-op='${JSON.stringify(op)}'${
    activa === undefined ? ' role="menuitem"' : ` role="menuitemcheckbox" aria-checked="${activa}"`}>${esc(t)}</button>`);
  await MODOS[modo].menu(e, lista, boton);
  const m = $('contexto');
  m.innerHTML = lista.join('');
  m.hidden = false;
  m.style.left = `${Math.max(8, Math.min(e.clientX, innerWidth - m.offsetWidth - 8))}px`;
  m.style.top = `${Math.max(8, Math.min(e.clientY, innerHeight - m.offsetHeight - 8))}px`;
  m.querySelector('button').focus();
}
async function menuSimple(e, lista, boton) {
  const [x, y] = mundo(e), control = controlEn(e);
  const donde = control?.tipo === 'isla' ? null : JSON.parse(await pedir('bajo', x, y));
  if (control?.tipo === 'isla') {
    lista.push('<b>Isla</b>');
    boton('Eliminar isla', ['quitar_isla', control.indice]);
  } else if (donde) {
    const [a, i] = donde;
    if (a !== est.acceso) await cambiar('seleccionar', a);
    const acc = est.inter.accesos[a];
    if (i !== null) {
      lista.push(`<b>Carril ${a}${i + 1}</b>`);
      for (const [g, rotulo] of est.giros[a]) boton(rotulo, ['giro', a, i, g], acc.carriles[i].giros.includes(g));
    }
    lista.push(`<b>Acceso ${esc(est.accesos.find(([k]) => k === a)[1])}</b>`);
    boton('Agregar carril de entrada', ['agregar_carril', a]);
    boton('Quitar carril de entrada', ['quitar_carril', a]);
    boton('Agregar carril de salida', ['salidas', a, acc.carriles_salida + 1]);
    boton('Quitar carril de salida', ['salidas', a, acc.carriles_salida - 1]);
    lista.push(`<button role="menuitemcheckbox" aria-checked="${acc.cebra.existe}" data-cebra="${a}">Cebra peatonal</button>`);
    boton('Quitar este acceso', ['quitar_acceso', a]);
  } else {
    for (const [a, n] of est.faltan) boton(`Agregar acceso ${n}`, ['agregar_acceso', a]);
    boton('Agregar isla rectangular', ['agregar_isla', x, y, 'rectangular']);
    boton('Agregar isla triangular', ['agregar_isla', x, y, 'triangular']);
  }
}
$('contexto').onclick = e => {
  const b = e.target.closest('button');
  if (!b) return;
  cerrarMenus();
  if (b.dataset.op) operar(...JSON.parse(b.dataset.op));
  else if (b.dataset.cebra) fijar([['accesos', b.dataset.cebra, 'cebra', 'existe'], b.getAttribute('aria-checked') !== 'true']);
  else fijar([JSON.parse(b.dataset.alternar), b.getAttribute('aria-checked') !== 'true']);
};
$('b-archivo').onclick = () => {
  const abrir = $('m-archivo').hidden;
  cerrarMenus();
  $('m-archivo').hidden = !abrir;
  $('b-archivo').setAttribute('aria-expanded', abrir);
};
addEventListener('pointerdown', e => { if (!e.target.closest('.flotante, .menu, #plano')) cerrarMenus(); });

// --- archivos ------------------------------------------------------------------------------------
async function reemplazar(metodo, mensaje, ...args) {
  cerrarMenus();
  ajustada = true;
  otroDocumento = true;
  if (await cambiar(metodo, ...args)) nota(`${mensaje} Deshacer recupera la anterior.`);
}
$('b-nueva').onclick = () => reemplazar('nueva', 'Intersección nueva.');
$('b-glorieta').onclick = () => reemplazar('nueva', 'Glorieta nueva.', 'glorieta');
$('b-glorieta-basica').onclick = () => reemplazar('nueva', 'Glorieta básica nueva.', 'glorieta_basica');
$('b-miniglorieta').onclick = () => reemplazar('nueva', 'Miniglorieta nueva.', 'miniglorieta');
document.querySelectorAll('[data-ejemplo]').forEach(b => {
  b.onclick = () => abrirTexto(ejemplos[b.dataset.ejemplo], 'Ejemplo abierto.');
});
$('b-abrir').onclick = () => { cerrarMenus(); $('archivo').click(); };
// El contenido dice a qué modo pertenece: los del editor tienen "intersections".
async function abrirTexto(texto, mensaje) {
  cerrarMenus();
  let datos = null;
  try { datos = JSON.parse(texto); } catch { /* el error lo informa Python */ }
  if (datos) await cambiarModo(datos.intersections ? 'complejo' : 'simple');
  reemplazar('abrir', mensaje, texto);
}
async function abrirArchivo(archivo) {
  if (/\.sig$/i.test(archivo?.name)) return abrirSig(archivo);
  if (archivo) abrirTexto(await archivo.text(), `Se abrió ${archivo.name}.`);
}
$('archivo').onchange = async e => { await abrirArchivo(e.target.files[0]); e.target.value = ''; };
$('archivo-sig').onchange = async e => { if (e.target.files[0]) await abrirSig(e.target.files[0]); e.target.value = ''; };
async function abrirSig(archivo) {
  try {
    await pedir('cargar_sig', archivo.name, await archivo.text());
    await calcular();
    verPagina('Vissim');
    nota(`Se abrió ${archivo.name}.`);
  } catch (e) { nota(e.message); }
}
addEventListener('dragover', e => e.preventDefault());
addEventListener('drop', e => { e.preventDefault(); if (est) abrirArchivo(e.dataTransfer.files[0]); });

const nombreArchivo = () => (MODOS[modo].nombre() || 'interseccion').normalize('NFD').replace(/[^\w ]/g, '').trim().replace(/\s+/g, '_').toLowerCase().slice(0, 60) || 'interseccion';
async function guardar(filename, data) {
  try {
    await descargas.save({filename, data});
    nota(`Se guardó ${filename}.`);
    return true;
  } catch (e) {
    if (e.code === 'rejected_extension' && filename.endsWith('.sig')) await guardarComoTexto(filename, data);
    else if (e.code !== 'declined') nota(e.code === 'host_unavailable' ? 'Esta aplicación no permite guardar archivos. Abra el enlace en un navegador.' : 'No se pudo guardar el archivo. Intente de nuevo.');
  }
}
// La página de claude.ai no deja guardar archivos .sig: se entrega el mismo contenido como texto.
async function guardarComoTexto(filename, data) {
  if (await guardar(`${filename}.txt`, data)) {
    nota(`Se guardó como ${filename}.txt, porque esta página no permite archivos .sig. Quítele el .txt final al nombre para abrirlo en Vissim. El archivo hasic.html sí lo guarda como .sig.`, 20000);
  }
}
$('b-guardar').onclick = async () => { cerrarMenus(); guardar(`${nombreArchivo()}.json`, await pedir('documento')); };
async function exportar(tipo) {
  const botones = [$('b-pdf'), $('b-xlsx'), $('b-plan')];
  botones.forEach(b => { b.disabled = true; });
  nota('Preparando el archivo…', 60000);
  try {
    await calcular();
    if (res.error) nota('Corrija los datos antes de exportar.');
    else {
      const datos = await pedir('exportar', tipo, plan);
      nota('Archivo listo. Confirme para guardarlo.');
      await guardar(tipo === 'planeamiento' ? `${nombreArchivo()}_planeamiento.pdf` : `${nombreArchivo()}_informe.${tipo}`, datos);
    }
  } catch (e) { nota(e.message); }
  botones.forEach(b => { b.disabled = !!res.error; });
  $('b-plan').disabled = !res.planes.some(p => p.fases);
}
async function exportarSig(completar) {
  try {
    await calcular();
    if (res.error) { nota('Corrija los datos antes de exportar.'); return; }
    const texto = await pedir('exportar_sig', plan, completar);
    await guardar(completar ? res.sig.nombre.replace(/(\.sig)?$/i, '_hasic.sig') : `${nombreArchivo()}.sig`, texto);
  } catch (e) { nota(e.message); }
}
$('b-sig').onclick = () => exportarSig(false);
$('b-pdf').onclick = () => exportar('pdf');
$('b-plan').onclick = () => exportar('planeamiento');
$('b-xlsx').onclick = () => exportar('xlsx');

// --- teclado y arranque ------------------------------------------------------------------------------
$('b-deshacer').onclick = () => cambiar('historia', -1);
$('b-rehacer').onclick = () => cambiar('historia', 1);
addEventListener('keydown', e => {
  if (e.key === 'Escape') { if (regla && $('contexto').hidden) regla.escapar(); cerrarMenus(); }
  if (!est || !(e.ctrlKey || e.metaKey) || e.target.dataset?.sucio) return;
  const k = e.key.toLowerCase(), paso = k === 'z' && !e.shiftKey ? -1 : k === 'y' || k === 'z' ? 1 : 0;
  if (paso) { e.preventDefault(); cambiar('historia', paso); }
});
function verVista(v) {
  document.body.dataset.vista = v;
  document.querySelectorAll('#vistas button').forEach(b => b.setAttribute('aria-pressed', b.dataset.vista === v));
}
$('vistas').onclick = e => { if (e.target.dataset.vista) verVista(e.target.dataset.vista); };
verVista('resultados');

// --- modos -------------------------------------------------------------------------------------------
function prepararModo() {
  tab = tabs[modo];
  document.body.dataset.modo = modo;
  document.querySelectorAll('[data-ir]').forEach(b => b.setAttribute('aria-pressed', b.dataset.ir === modo));
  document.querySelector('.ayuda').textContent = MODOS[modo].ayuda;
  pestanas('datos', Object.keys(MODOS[modo].paneles), () => est && pintarPanel());
  pestanas('resultados', Object.keys(MODOS[modo].paginas), pintarPagina);
}
async function cambiarModo(nuevo) {
  if (nuevo === modo || !est) return;
  document.body.inert = true;  // un clic a mitad del cambio iría al modo anterior
  const estado = await pedir('entrar', nuevo, recordado(MODOS[nuevo].clave)).finally(() => { document.body.inert = false; });
  modo = nuevo;
  recordar('hasic.modo', modo);
  previo = '';
  otroDocumento = true;
  regla?.cerrar();
  vista = null;
  ajustada = true;
  $('ver-conflictos').checked = false;
  document.body.classList.remove('puntos');
  prepararModo();
  recibir(JSON.parse(estado));
  await cambiar('conflictos', false);
  pintarPagina();
}
document.querySelectorAll('[data-ir]').forEach(b => { b.onclick = () => cambiarModo(b.dataset.ir); });

const sinDescargas = () => document.querySelectorAll('.descarga').forEach(b => { b.hidden = true; });
if (window.claude?.use) window.claude.use('downloads').then(d => { descargas = d; if (!d) sinDescargas(); }, sinDescargas);
else descargas = {save({filename, data}) {  // fuera de claude.ai: descarga normal del navegador
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([data]));
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}};
