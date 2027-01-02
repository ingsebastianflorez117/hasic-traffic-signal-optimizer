'use strict';
// Prueba de aceptación de la versión 0.11.0 (complementos de Ingeniería de Tránsito), sin red.
// Uso: node tests/aceptacion_1g.js <carpeta de salida>      (requiere Playwright)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {iniciar} = require('./pagina');

const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');

(async () => {
  const {navegador, p, calculado, elegir, escribir, ver, foto, errores, red} = await iniciar(SALIDA);
  const titulos = () => p.evaluate(() => [...document.querySelectorAll('#pagina h2')].map(h => h.textContent));
  const saturacion = () => p.evaluate(() => {
    const c = res.carriles, i = c.columnas.findIndex(x => x.startsWith('Saturación'));
    return Object.fromEntries(c.filas.map(f => [f[0], +f[i]]));
  });
  const demora = () => p.evaluate(() => +res.planes[0].demora);
  const capacidad = async v => {
    await p.click('#p-datos [data-tab="Parámetros"]');
    await p.locator('#panel .campo').filter({has: p.locator('label', {hasText: /^Capacidad$/})}).locator('select').selectOption(v);
    await calculado();
  };
  const bajar = async selector => {
    const [d] = await Promise.all([p.waitForEvent('download', {timeout: 90000}), p.click(selector)]);
    const ruta = path.join(SALIDA, d.suggestedFilename());
    await d.saveAs(ruta);
    return fs.statSync(ruta).size;
  };

  await p.click('[data-ir=complejo]');
  await calculado();
  await p.evaluate(() => document.querySelector('[data-ejemplo=guia_avenida_y_calle], [data-ejemplo=avenida_por_mitades]').click());
  await calculado();
  await ver('Contraste');
  assert.strictEqual((await titulos()).length, 5);
  await foto('contraste');

  // Los peatones solo cambian la capacidad con la saturación ajustada.
  const peatones = async n => {
    await elegir('cebra', 'S');
    await p.locator('#inspector .campo').filter({has: p.locator('label', {hasText: /^Volumen peatonal/})}).locator('input').fill(String(n));
    await p.keyboard.press('Tab');
    await calculado();
  };
  await peatones(0);
  const antes = await saturacion();
  await peatones(800);
  assert.deepStrictEqual(await saturacion(), antes);
  await capacidad('ajustada');
  const con = await saturacion();
  await peatones(0);
  const sin = await saturacion();
  assert(Object.keys(con).some(k => con[k] < sin[k]) && Object.keys(con).every(k => con[k] <= sin[k]), JSON.stringify([con, sin]));

  // Llegadas en rojo y cola inicial.
  const base = await demora();
  await elegir('acceso', 'O');
  await p.click('.operacion summary');
  for (const [campo, v] of [['arrival_type', 1], ['initial_queue_per_lane', 6]]) {
    await escribir(`#inspector [id$="operation-${campo}"]`, v);
    await calculado();
  }
  assert(await demora() > base);
  await foto('operacion');
  await ver('Desempeño');
  assert(await p.evaluate(() => ['PF', 'd3 (s)'].every(c => res.planes[0].desglose.columnas.includes(c))));
  assert(await bajar('#b-pdf') > 1e4 && await bajar('#b-xlsx') > 1e4);

  await p.click('[data-ir=simple]');
  await calculado();
  await ver('Contraste');
  assert.strictEqual((await titulos()).length, 5);

  assert.deepStrictEqual(errores, []);
  assert.deepStrictEqual(red, []);
  fs.writeFileSync(path.join(SALIDA, 'resultados.json'), JSON.stringify({navegador: await p.evaluate(() => navigator.userAgent), correcto: true}, null, 2));
  await navegador.close();
  console.log('Aceptación 0.11.0: correcta');
})().catch(e => { console.error(e); process.exit(1); });
