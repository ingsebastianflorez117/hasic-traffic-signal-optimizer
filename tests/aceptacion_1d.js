'use strict';
// Prueba de aceptación de la versión 0.7.0 (cebras por mitades, cicloruta, canal de la derecha, calzada
// lateral, izquierda por acceso y glorietas con semáforo en las cebras o con una avenida), sin red.
// Uso: node tests/aceptacion_1d.js <carpeta de salida>      (requiere Playwright)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {RAIZ, iniciar} = require('./pagina');

const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');

(async () => {
  const {navegador, p, calculado, elegir, foto, escribir, errores, red} = await iniciar(SALIDA);
  const informe = {navegador: await p.evaluate(() => navigator.userAgent), sistema: process.platform};
  const acceso = a => p.evaluate(a => est.inter.intersections[0].accesses.find(x => x.id === a), a);
  const grupos = () => p.evaluate(() => [...res.entretiempos.columnas]);
  const tiene = async (...g) => { const t = await grupos(); for (const x of g) assert(t.includes(x), `falta ${x} en ${t}`); };
  const faltan = async (...g) => { const t = await grupos(); for (const x of g) assert(!t.includes(x), `sobra ${x} en ${t}`); };
  const opcion = async (id, valor) => { await p.selectOption(`#${id}`, valor); await calculado(); };
  const deshacer = async () => { await p.click('#b-deshacer'); await calculado(); };
  const abrir = async archivo => { await p.setInputFiles('#archivo', path.join(RAIZ, archivo)); await calculado(); await p.click('#b-ajustar'); };

  // Un cruce corriente: la cebra del Norte pasa a cruzarse por mitades.
  await p.click('[data-ir=complejo]');
  await calculado();
  await abrir('data/v2/cruce_brt_bici.json');
  await elegir('cebra', 'N');
  await tiene('21');
  await faltan('32');
  await p.check('#mitades');
  await calculado();
  await tiene('21', '32');
  assert((await acceso('N')).splitter_island.refuge);
  assert.match(await p.textContent('#tramos'), /32, la salida.*21, la entrada/);
  await foto('mitades');

  // Cicloruta junto a la cebra; con semáforo propio aparece su grupo.
  await p.check('#cicloruta');
  await calculado();
  await faltan('43-44 (N)');
  await p.check("#inspector [data-marca*='own_signal']");
  await calculado();
  await tiene('43-44 (N)');
  await foto('cicloruta');
  await deshacer();
  await faltan('43-44 (N)');

  // Canal de la derecha: la cebra suma un cruce, el 293.
  await abrir('data/v2/cruce_carriles_separados.json');
  await elegir('acceso', 'O');
  await p.click("#inspector [data-op*='canal_derecha']");
  await calculado();
  await tiene('293');
  assert(await p.evaluate(() => est.canales.O));
  await foto('canal');
  await p.check("#inspector [data-marca*='yield']");
  await calculado();
  assert(await p.evaluate(() => res.planes[plan].ceden.filas.length === 1));  // el canal se calcula por brechas
  await opcion('izquierda', 'protected');
  assert.strictEqual((await acceso('O')).left_turn, 'protected');

  // Calzada lateral: un separador antes del segundo carril.
  await elegir('carril', 'S', 'in', 1);
  await escribir("#inspector [data-num*='gap_m']", 3);
  await calculado();
  assert.strictEqual((await acceso('S')).lanes.filter(c => c.direction === 'in')[1].gap_m, 3);
  await foto('calzada_lateral');

  // Los ejemplos se abren, se calculan y se guardan iguales.
  for (const [nombre, esperados] of [['avenida_por_mitades', ['32', '21', '294', '43-44 (S)']],
    ['glorieta_cebras', ['Salida N', '21', '32']], ['glorieta_avenida', ['21', '24']]]) {
    await abrir(`data/v2/${nombre}.json`);
    await tiene(...esperados);
    await foto(nombre);
    const [descarga] = await Promise.all([p.waitForEvent('download'), p.evaluate(() => document.getElementById('b-pdf').click())]);
    await descarga.saveAs(path.join(SALIDA, `${nombre}.pdf`));
    const [xlsx] = await Promise.all([p.waitForEvent('download'), p.evaluate(() => document.getElementById('b-xlsx').click())]);
    await xlsx.saveAs(path.join(SALIDA, `${nombre}.xlsx`));
    informe[nombre] = {grupos: await grupos()};
  }

  // Desde una glorieta semaforizada, los dos modos nuevos con el inspector.
  await abrir('data/v2/glorieta_semaforizada.json');
  await elegir('anillo');
  await p.selectOption("#inspector select:has(option[value=crosswalk])", 'crosswalk');
  await calculado();
  await tiene('Salida N');
  await deshacer();
  await faltan('Salida N');
  await elegir('anillo');
  await opcion('avenida', 'N-S');
  assert.deepStrictEqual(await p.evaluate(() => est.inter.intersections[0].roundabout.through_axis), ['N', 'S']);
  await foto('avenida_desde_el_inspector');

  assert.deepStrictEqual(errores, []);
  assert.deepStrictEqual(red, []);
  informe.errores = errores; informe.solicitudes_de_red = red;
  fs.writeFileSync(path.join(SALIDA, 'informe.json'), JSON.stringify(informe, null, 2) + '\n');
  console.log('Aceptación 0.7.0: bien.', informe.sistema, informe.navegador);
  await navegador.close();
})().catch(e => { console.error(e); process.exit(1); });
