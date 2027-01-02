'use strict';
// Pestañas del editor geométrico: la lista de elementos, los volúmenes y el proyecto en JSON.
const USUARIOS = {
  vehicle: ['Vehículos en carriles mixtos', ['cars', 'buses', 'trucks', 'motorcycles', 'bicycles', 'phf'], ['Livianos', 'Buses', 'Camiones', 'Motos', 'Bicis', 'FHP']],
  brt: ['Buses BRT', ['buses', 'phf'], ['Buses', 'FHP']],
  bici: ['Bicicletas en carril bici', ['bicycles', 'phf'], ['Bicicletas', 'FHP']],
};

const PANELES_EDITOR = {
  Elementos() {
    const lleno = est.accesos.length >= cruce().max_accesses;
    return h2('Accesos y carriles') + parrafo('Elija un elemento aquí o en el dibujo. Sus datos aparecen arriba.') +
      elementos().map(([g, lista]) => `<div class="carril"><b>${esc(g)}</b><div class="fila chica">${lista.map(([sel, t, clase]) =>
        `<button class="${clase}${mismaSel(sel) ? ' elegido' : ''}" data-sel='${JSON.stringify(sel)}'>${esc(t)}</button>`).join('')}</div></div>`).join('') +
      h2('Agregar') +
      `<div class="fila"><label for="angulo-nuevo">Acceso a</label><input id="angulo-nuevo" class="corto" inputmode="decimal" value="45"><span>grados</span><button data-nuevo-acceso${lleno ? ' disabled' : ''}>+ Acceso</button></div>` +
      parrafo(`Tiene ${est.accesos.length} de ${cruce().max_accesses} accesos. El máximo se cambia en Parámetros.`) +
      `<div class="fila"><label for="giro-todo">Girar toda la intersección</label><input id="giro-todo" class="corto" inputmode="decimal" value="15"><span>grados</span><button data-girar-todo>Girar</button></div>` +
      parrafo('Positivo en sentido antihorario. Conserva los ángulos entre accesos y los códigos.') +
      `<div class="fila">${Object.entries({island: 'Isla', separator: 'Separador', refuge: 'Refugio'}).map(([k, n]) => accion(`+ ${n}`, 'agregar_isla', null, null, k)).join('')}</div>` +
      parrafo('Aparecen en la esquina del acceso elegido; arrástrelos a su sitio. Con clic derecho en el dibujo se agregan donde haga clic. Una isla no puede quedar fuera de la intersección.');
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
      h2('Forma de la intersección') +
      listaOp('Tipo', 'tipo-cruce', ['tipo_interseccion'], TIPO_CRUCE, cruce().roundabout ? 'roundabout' : 'orthogonal') +
      (cruce().roundabout ? `<div class="fila">${irA('Editar isla central, anillo y semáforos', 'anillo')}</div>` : '') +
      num('Máximo de accesos', [...CRUCE, 'max_accesses'], 2, 8, 0, '', 'Los códigos 1 a 10 cubren N, S, O y E; los demás se nombran por origen y destino') +
      panelParametros(p, 8);
  },
  Proyecto() {
    const p = c => ['project', c];
    return h2('Identificación') + texto('Nombre', p('name')) + texto('Ciudad', p('city')) + texto('Analista', p('analyst')) +
      texto('Fecha', p('date')) + texto('Periodo', p('period')) + texto('Notas', p('notes'), true) +
      h2('Señalización de la intersección') +
      marca('Demarcación No Bloquear Cruce', [...CRUCE, 'signs', 'keep_clear']) + marca('Señal vertical SR-47', [...CRUCE, 'signs', 'sr47']) +
      parrafo(`HASIC ${esc(est.version)}. Lo que edita queda en este navegador. Use Archivo, Guardar archivo, para conservar una copia.`);
  },
  'Red / JSON'() {
    const otras = est.inter.intersections;
    return h2('Red') +
      `<div class="scroll"><table class="tabla"><thead><tr><th>Intersección</th><th>Nivel</th><th>Accesos</th><th>Estado</th></tr></thead><tbody>${otras.map((x, i) =>
        `<tr><td>${esc(x?.id ?? i + 1)}</td><td>${esc(x?.level ?? 0)}</td><td>${esc(x?.accesses?.length ?? 0)}</td><td>${i ? 'Se conserva sin calcular' : 'En edición'}</td></tr>`).join('')}</tbody></table></div>` +
      parrafo(`Conexiones: ${est.inter.connections.length}. <code>intersections</code> y <code>connections</code> se conservan completas; por ahora se calcula la primera intersección.`) +
      h2('JSON del proyecto') +
      parrafo('El dibujo y los cálculos salen de aquí. <code>conflicts</code> es un resultado y se vuelve a calcular.') +
      `<div class="fila"><button data-json="validar">Validar</button><button data-json="aplicar">Aplicar cambios</button><button data-json="descartar">Descartar cambios</button><button data-json="importar">Importar…</button><button data-json="exportar">Exportar</button></div>
      <p id="json-estado" role="status"></p>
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
function estadoJson(texto, mal) {
  $('json-estado').textContent = texto;
  $('json-estado').className = mal ? 'mal' : 'suave';
}
const ACCION_JSON = {
  async validar() {
    try {
      const v = JSON.parse(await pedir('validar', $('json').value));
      estadoJson(`El JSON es válido: ${v.accesos} accesos, ${v.carriles} carriles, ${v.islas} islas, ${v.intersecciones} en la red y ${v.conexiones} conexiones.` +
        (v.problema ? ` Falta para calcular: ${v.problema}` : ''), v.problema);
      return true;
    } catch (e) { estadoJson(`No se puede aplicar. ${e.message}`, true); return false; }
  },
  async aplicar() {
    if (!await ACCION_JSON.validar()) return;
    if (await cambiar('abrir', $('json').value)) { await pintarJson(true); nota('Cambios aplicados.'); }
  },
  async descartar() { await pintarJson(true); estadoJson(''); },
  importar() { $('b-abrir').click(); },
  exportar() { $('b-guardar').click(); },
};

$('panel').addEventListener('input', e => { if (e.target.id === 'json') e.target.dataset.sucio = '1'; });
$('panel').addEventListener('click', e => {
  if (modo !== 'complejo') return;
  const b = e.target.closest('button');
  if (!b) return;
  if (b.dataset.nuevoAcceso !== undefined) {
    const n = aNumero($('angulo-nuevo').value);
    if (n === null) nota('Escriba el ángulo en grados.'); else cambiar('operar', 'agregar_acceso', n);
  } else if (b.dataset.girarTodo !== undefined) {
    const n = aNumero($('giro-todo').value);
    if (n === null) nota('Escriba el giro en grados.'); else cambiar('operar', 'girar_todo', n);
  } else if (b.dataset.sel) cambiar('seleccionar', ...JSON.parse(b.dataset.sel));
  else if (b.dataset.json) ACCION_JSON[b.dataset.json]();
});
