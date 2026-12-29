'use strict';
// Prueba de aceptación de la Fase 1B (glorieta semaforizada y divergencias) sobre web/hasic.html, sin red.
// Uso: node tests/aceptacion_1b.js <carpeta de salida>      (requiere Playwright)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {RAIZ, iniciar} = require('./pagina');

const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');

(async () => {
  const {navegador, p, calculado, datos, elegir, foto, ver, arrastrar, errores, red} = await iniciar(SALIDA);
  const informe = {navegador: `Chromium ${navegador.version()}`};
  const medir = async () => ({...await datos(), ...await p.evaluate(() => ({
    D: res.divergencias, lugares: res.resumen_puntos.filas, entretiempos: res.entretiempos, matriz: res.conflictos,
    entre_grupos: res.entre_grupos, rotacionales: res.rotacionales}))});
  const nucleo = d => d.hallazgos.find(h => /\| Núcleo \|/.test(h));

  // 1. Crear una glorieta desde el menú: 4 ramales de doble sentido y 2 carriles en el anillo.
  await p.click('[data-ir=complejo]');
  await calculado();
  await p.click('#b-archivo');
  await p.click('#b-glorieta');
  await calculado();
  const nueva = await p.evaluate(() => est.inter.intersections[0]);
  assert.strictEqual(nueva.type, 'roundabout');
  assert.strictEqual(nueva.roundabout.ring_lanes.length, 2);
  assert.strictEqual(nueva.roundabout.signal_mode, 'per_access');
  assert(nueva.accesses.length === 4 && nueva.accesses.every(a => ['in', 'out'].every(s => a.lanes.some(c => c.direction === s))));

  // 2. El caso de aceptación, semaforizado por acceso.
  await p.setInputFiles('#archivo', path.join(RAIZ, 'data/v2/glorieta_semaforizada.json'));
  await calculado();
  await elegir('anillo');
  await p.click('#b-ajustar');
  await foto('01_glorieta');
  const base = informe.per_access = await medir();
  assert(base.X > 0 && base.M > 0 && base.D > 0);
  assert(/^Cumple/.test(nucleo(base)), nucleo(base));
  assert(!base.hallazgos.some(h => /fuera de la intersección|Seguridad del plan.*coinciden/.test(h)));
  await p.check('#ver-conflictos');
  await p.waitForTimeout(700);
  await foto('02_puntos_x_m_d');
  for (let i = 0; i < 4; i++) await p.click('#b-mas');
  await foto('02_anillo_de_cerca');
  await p.click('#b-ajustar');
  const letras = await p.evaluate(() => est.formas.filter(f => f[0] === 't' && /^[XMD]$/.test(f[3])).reduce((c, f) => ({...c, [f[3]]: (c[f[3]] ?? 0) + 1}), {}));
  assert.deepStrictEqual(letras, {X: base.X, M: base.M, D: base.D});
  await p.uncheck('#ver-conflictos');
  await ver('Conflictos');
  await foto('03_conflictos');
  await p.evaluate(() => [...document.querySelectorAll('#pagina h2')].find(h => /Matriz/.test(h.textContent)).scrollIntoView());
  await foto('04_matriz');
  await p.evaluate(() => [...document.querySelectorAll('#pagina h2')].find(h => /rotacionales/.test(h.textContent)).scrollIntoView());
  await foto('05_equivalentes_rilsa');
  await ver('Fases');
  await p.waitForSelector('#pagina img', {timeout: 60000});
  await p.waitForTimeout(3000);
  await foto('06_fases');
  await ver('Dibujo');

  // 3. Las tres divergencias pedidas, leídas del JSON que se guarda.
  const guardado = JSON.parse(await p.evaluate(() => pedir('documento'))).intersections[0].conflicts.filter(c => c.type === 'D');
  assert.strictEqual(guardado.length, base.D);
  const derechas = ['9(1)', '9(2)', '9(3)', '9(4)'], directos = ['1', '2', '3', '4'];
  const es = (c, f) => f(c.a, c.b) || f(c.b, c.a);
  informe.divergencias = {
    salida_del_anillo: guardado.filter(c => c.a.access !== c.b.access).length,
    derecha_y_directo: guardado.filter(c => c.a.access === c.b.access && c.a.lane === c.b.lane && es(c, (a, b) => derechas.includes(a.movement) && directos.includes(b.movement))).length,
    brt_y_mixto_en_la_aproximacion: guardado.filter(c => es(c, (a, b) => a.user === 'brt' && b.user === 'vehicle') && Math.hypot(c.x_m, c.y_m) > 60).length,
  };
  assert(Object.values(informe.divergencias).every(n => n > 0), JSON.stringify(informe.divergencias));

  // 4. Editar el anillo con números y con el mouse cambia el JSON y el cálculo.
  await elegir('anillo');
  const isla = () => p.evaluate(() => est.inter.intersections[0].roundabout.central_island_radius_m);
  await p.fill('#panel [data-num*="central_island_radius_m"]', '18');
  await p.press('#panel [data-num*="central_island_radius_m"]', 'Tab');
  await calculado();
  assert.strictEqual(await isla(), 18);
  informe.radio_18 = await datos();
  assert.notDeepStrictEqual(informe.radio_18.planeamiento, base.planeamiento);
  await arrastrar("c => c.tipo === 'radio_anillo'", (x, y) => [x * 20 / 18, y * 20 / 18]);
  await calculado();
  assert(Math.abs(await isla() - 20) <= 0.25);
  await p.click('#b-deshacer');
  await p.click('#b-deshacer');
  await calculado();
  assert.strictEqual(await isla(), 15);

  // 5. Los otros dos modos de semaforización.
  await elegir('anillo');
  await p.selectOption('#modo-semaforos', 'per_lane');
  await calculado();
  informe.per_lane = await medir();
  assert.strictEqual(informe.per_lane.entretiempos.indice.length, 13);
  await p.selectOption('#modo-semaforos', 'partial');
  await calculado();
  await p.click('#sem-O');
  await calculado();
  informe.partial = await medir();
  assert(informe.partial.hallazgos.some(h => /Entrada sin semáforo/.test(h)));
  await foto('07_parcial');
  for (let i = 0; i < 3; i++) await p.click('#b-deshacer');
  await calculado();
  assert.deepStrictEqual((await datos()).planeamiento, base.planeamiento);

  // 6. Guardar, recargar y exportar.
  const estado = () => p.evaluate(() => JSON.stringify([est.formas, est.inter, res]));
  await elegir('acceso', 'N');
  const antes = await estado();
  await p.click('#b-archivo');
  const [descarga] = await Promise.all([p.waitForEvent('download'), p.click('#b-guardar')]);
  await descarga.saveAs(path.join(SALIDA, 'aceptacion_1b.json'));
  await p.click('#b-archivo');
  await p.click('#b-nueva');
  await calculado();
  await p.setInputFiles('#archivo', path.join(SALIDA, 'aceptacion_1b.json'));
  await calculado();
  assert.strictEqual(await estado(), antes);
  informe.recarga_identica = true;
  for (const t of ['pdf', 'xlsx']) {
    const [d] = await Promise.all([p.waitForEvent('download', {timeout: 60000}), p.click(`#b-${t}`)]);
    await d.saveAs(path.join(SALIDA, `aceptacion_1b.${t}`));
  }

  // 7. El modo sencillo sigue funcionando.
  await p.click('[data-ir=simple]');
  await calculado();
  informe.modo_sencillo = {ciclo: (await p.evaluate(() => res.planes[0].ciclo))};
  assert(!await p.isVisible('#b-glorieta'));

  Object.assign(informe, {errores, solicitudes_de_red: red});
  assert.deepStrictEqual([errores, red], [[], []]);
  fs.writeFileSync(path.join(SALIDA, 'resultados.json'), JSON.stringify(informe, null, 1) + '\n');
  for (const n of ['per_access', 'per_lane', 'partial']) {
    const d = informe[n];
    console.log(n, d.X, d.M, d.D, JSON.stringify(d.lugares), d.ciclo, d.fases, d.saturacion, d.incumplimientos, '\n  ', d.planeamiento.filas.map(f => f.slice(1).join(' / ')).join('\n   '));
  }
  console.log(nucleo(base), JSON.stringify(informe.divergencias));
  await navegador.close();
})().catch(e => { console.error('FALLA', e.message.slice(0, 1500), e.stack.split('\n').filter(x => x.includes('aceptacion_')).join()); process.exit(1); });
