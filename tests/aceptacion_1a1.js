'use strict';
// Prueba de aceptación de la Fase 1A.1 (islas, accesos, inspector y JSON) sobre web/hasic.html, sin red.
// Uso: node tests/aceptacion_1a1.js <carpeta de salida>      (requiere Playwright)
// Cada paso parte del ejemplo data/v2/cruce_brt_bici.json y usa solo la página.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {RAIZ, iniciar} = require('./pagina');

const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');

(async () => {
  const {navegador, p, calculado, escribir, elegir, datos, foto, ver, pixel, arrastrar, errores, red} = await iniciar(SALIDA);
  const informe = {navegador: `Chromium ${navegador.version()}`};
  const cargar = async () => {
    await p.setInputFiles('#archivo', path.join(RAIZ, 'data/v2/cruce_brt_bici.json'));
    await calculado();
  };
  const acceso = a => p.evaluate(a => est.inter.intersections[0].accesses.find(x => x.id === a), a);
  const formas = () => p.evaluate(() => JSON.stringify(est.formas));
  const peatones = a => p.evaluate(a => est.tramos[a], a);
  const operar = (...op) => p.click(`#inspector [data-op='${JSON.stringify(op)}']`);
  const distintos = (a, b) => a.hallazgos.filter(h => !b.hallazgos.includes(h));
  // Como un pegado. `fill` de Playwright tarda minutos con un texto de miles de líneas.
  const pegar = doc => p.evaluate(t => {
    const caja = document.getElementById('json');
    caja.value = t;
    caja.dispatchEvent(new Event('input', {bubbles: true}));
  }, JSON.stringify(doc, null, 2));
  const menu = async (x, y, opcion) => {
    await p.mouse.click(...await pixel(x, y), {button: 'right'});
    await p.click(`#contexto button:has-text("${opcion}")`);
    await calculado();
  };

  await p.click('[data-ir=complejo]');
  await cargar();
  informe.base = await datos();

  // 1. Separador en el acceso Norte, corrido 5 m a lo largo y 0,5 m de lado arrastrándolo por su cuerpo.
  await elegir('acceso', 'N');
  await operar('agregar_separador', 'N', false);
  await calculado();
  const antes = await datos(), dibujoAntes = await formas();
  const usual = await p.evaluate(() => est.estaciones.N);
  await foto('01_separador_creado');
  await p.selectOption('#paso-metros', '0.1');
  // El control ya no está bajo el puntero: se toma la isla 2,5 m más cerca del cruce.
  await arrastrar(c => c.tipo === 'isla', (x, y) => [x - 0.5, y - 5], [0, 2.5]);
  await calculado();
  let isla = (await acceso('N')).splitter_island;
  assert(Math.abs(isla.station_m - usual - 5) < 0.051 && Math.abs(isla.lateral_m - 0.5) < 0.051, JSON.stringify([usual, isla]));
  const movido = await datos();
  assert.notStrictEqual(await formas(), dibujoAntes);
  informe.separador = {antes, movido, usual, json: isla, nuevos: distintos(movido, antes)};
  assert(informe.separador.nuevos.some(h => /No cumple.*Invade/.test(h)), informe.separador.nuevos.join('\n'));
  await foto('02_separador_movido');
  // La invasión desaparece si se amplía el espacio entre calzadas.
  await escribir('#f-intersections-0-accesses-0-splitter_island-median_width_m', 3);
  await calculado();
  informe.separador.ampliado = await datos();
  assert(!informe.separador.ampliado.hallazgos.some(h => /Invade/.test(h)));
  await foto('03_separador_ampliado');

  // 2. Refugio en la cebra Norte.
  await cargar();
  await elegir('cebra', 'N');
  informe.refugio = {tramos_antes: await peatones('N')};
  await operar('agregar_separador', 'N', true);
  await calculado();
  Object.assign(informe.refugio, {tramos: await peatones('N'), datos: await datos(), json: (await acceso('N')).splitter_island});
  informe.refugio.nuevos = distintos(informe.refugio.datos, informe.base);
  assert(informe.refugio.tramos_antes.length === 1 && informe.refugio.tramos.length === 2);
  assert(informe.refugio.nuevos.some(h => /Refugio peatonal/.test(h)), informe.refugio.nuevos.join('\n'));
  await foto('04_refugio');
  await ver('Diagnóstico');
  await p.locator('td', {hasText: 'Refugio peatonal'}).first().scrollIntoViewIfNeeded();
  await foto('05_refugio_diagnostico');
  await ver('Dibujo');

  // 3. Quitar y volver a poner un giro que converge con otros movimientos.
  await cargar();
  await elegir('carril', 'N', 'in', 1);
  await p.click('[id="m-9(1)"]');
  // Desde la 1B.1 el diálogo pregunta por su volumen; Deshacer lo recupera.
  await p.click('#impacto button:text-is("Aplicar y recalcular")');
  await calculado();
  informe.sin_derecha = await datos();
  await foto('06_sin_derecha_norte');
  await p.click('#b-deshacer');
  await calculado();
  informe.con_derecha = await datos();
  assert(informe.sin_derecha.M < informe.con_derecha.M);
  assert.deepStrictEqual(informe.con_derecha, informe.base);

  // 4. Girar el acceso Norte.
  await elegir('acceso', 'N');
  await arrastrar(c => c.tipo === 'rumbo', (x, y) => {
    const radio = Math.hypot(x, y), g = 73 * Math.PI / 180;
    return [radio * Math.cos(g), -radio * Math.sin(g)];
  });
  await calculado();
  assert.strictEqual((await acceso('N')).angle_deg, 75, 'El ajuste de 15° lleva 73° a 75°');
  informe.angulo_75 = await datos();
  assert(informe.angulo_75.X !== informe.base.X && informe.angulo_75.ciclo !== informe.base.ciclo);
  await foto('07_norte_a_75');

  // 5. Accesos quinto y sexto desde el dibujo; el séptimo no cabe hasta ampliar el máximo.
  await cargar();
  await p.click('#b-ajustar');
  await menu(28, -28, 'Agregar acceso a 45°');
  await menu(-28, 28, 'Agregar acceso a 225°');
  await elegir('acceso', 'NE');
  informe.seis = await datos();
  assert.strictEqual(await p.evaluate(() => est.accesos.length), 6);
  assert(await p.isDisabled('[data-nuevo-acceso]'));
  await foto('08_seis_accesos');
  await operar('agregar_carril', 'NE', 'in', 'bici');
  await calculado();
  assert.strictEqual((await acceso('NE')).lanes.length, 3);
  await elegir('acceso', 'SO');
  await operar('quitar_acceso', 'SO');
  await p.click('#impacto button:text-is("Aplicar y recalcular")');
  await calculado();
  assert.strictEqual(await p.evaluate(() => est.accesos.length), 5);

  // 6. Isla triangular en la esquina, asociada a un acceso.
  await menu(11, 10.5, 'Agregar isla aquí');
  await p.selectOption('#forma-isla', 'triangle');
  await calculado();
  await p.selectOption('#acceso-isla', 'E');
  await calculado();
  informe.isla = await p.evaluate(() => est.inter.intersections[0].islands[0]);
  assert(informe.isla.shape === 'triangle' && informe.isla.access === 'E');
  await foto('09_isla_triangular');

  // 7. Editar en Red / JSON, con una segunda intersección y una conexión que se deben conservar.
  await p.click('#p-datos [data-tab="Red / JSON"]');
  await p.waitForFunction(() => document.getElementById('json').value);
  const bueno = JSON.parse(await p.inputValue('#json'));
  bueno.intersections.push({id: 'I2', level: 1, accesses: []});
  bueno.connections.push({from: 'I1', to: 'I2', length_m: 180});
  bueno.intersections[0].accesses[0].lanes[0].width_m = 99;
  await pegar(bueno);
  await p.click('[data-json=aplicar]');
  await p.waitForFunction(() => document.getElementById('json-estado').className === 'mal');
  informe.json_rechazado = await p.textContent('#json-estado');
  bueno.intersections[0].accesses[0].lanes[0].width_m = 3.6;
  await pegar(bueno);
  await p.click('[data-json=aplicar]');
  await calculado();
  assert.strictEqual((await acceso('N')).lanes[0].width_m, 3.6);
  await foto('10_red_json');

  // 8. Exportar, empezar otra intersección, importar y comparar.
  await elegir('acceso', 'N');
  const estado = () => p.evaluate(() => JSON.stringify([est.formas, est.inter, res]));
  const final = await estado();
  const [descarga] = await Promise.all([p.waitForEvent('download'), p.click('[data-json=exportar]')]);
  const archivo = path.join(SALIDA, 'aceptacion_1a1.json');
  await descarga.saveAs(archivo);
  const guardado = JSON.parse(fs.readFileSync(archivo, 'utf8'));
  assert.deepStrictEqual([guardado.intersections[1].id, guardado.connections[0].length_m], ['I2', 180]);
  await p.click('#b-archivo');
  await p.click('#b-nueva');
  await calculado();
  assert.notStrictEqual(await estado(), final);
  await p.setInputFiles('#archivo', archivo);
  await calculado();
  assert.strictEqual(await estado(), final, 'El dibujo, el JSON y los cálculos deben ser idénticos');
  informe.final = await datos();
  informe.recarga_identica = true;
  await p.click('#p-datos [data-tab="Elementos"]');
  await foto('11_json_recargado');
  for (const t of ['pdf', 'xlsx']) {
    const [d] = await Promise.all([p.waitForEvent('download', {timeout: 60000}), p.click(`#b-${t}`)]);
    await d.saveAs(path.join(SALIDA, `aceptacion_1a1.${t}`));
  }

  Object.assign(informe, {errores, solicitudes_de_red: red});
  assert.deepStrictEqual([errores, red], [[], []]);
  fs.writeFileSync(path.join(SALIDA, 'resultados.json'), JSON.stringify(informe, null, 1) + '\n');
  const {separador: s, refugio: f} = informe;
  for (const [n, d] of Object.entries({base: informe.base, separador: s.antes, movido: s.movido, ampliado: s.ampliado,
    refugio: f.datos, sin_derecha: informe.sin_derecha, giro: informe.angulo_75, seis: informe.seis, final: informe.final})) {
    console.log(n.padEnd(12), d.X, d.M, d.ciclo, d.fases, d.saturacion, d.incumplimientos, JSON.stringify(d.planeamiento.filas));
  }
  console.log(s.usual, JSON.stringify(s.json), s.nuevos, f.tramos_antes, f.tramos, f.nuevos, informe.isla, informe.json_rechazado);
  await navegador.close();
})().catch(e => { console.error('FALLA', e.message.slice(0, 1500), e.stack.split('\n').filter(x => x.includes('aceptacion_')).join()); process.exit(1); });
