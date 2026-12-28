'use strict';
// Prueba de aceptación de la Fase 1A.2 (núcleo y carriles compartidos) sobre web/hasic.html, sin red.
// Uso: node tests/aceptacion_1a2.js <carpeta de salida>      (requiere Playwright)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {RAIZ, iniciar} = require('./pagina');

const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');

(async () => {
  const {navegador, p, calculado, datos, elegir, foto, ver, pixel, errores, red} = await iniciar(SALIDA);
  const informe = {navegador: `Chromium ${navegador.version()}`};
  const cargar = async archivo => {
    await p.setInputFiles('#archivo', path.join(RAIZ, 'data/v2', archivo));
    await calculado();
    await p.click('#b-ajustar');
  };
  // Distancias al centro de lo que revisó Sebastian: puntos X y M, y los que tocan la cebra 25.
  const alcance = async () => {
    const [puntos, otros] = await p.evaluate(() => [res.puntos, res.otros_puntos].map(t => {
      const i = t.columnas.findIndex(c => /^x/.test(c)), j = t.columnas.findIndex(c => /^y/.test(c));
      return t.filas.map(f => ({fila: f.join(' | '), r: Math.hypot(+f[i], +f[j])}));
    }));
    const mayor = l => +Math.max(...l.map(x => x.r)).toFixed(2);
    return {puntos: puntos.length, xm: mayor(puntos), cebra25: mayor(otros.filter(x => / 25 /.test(x.fila))), todos: mayor([...puntos, ...otros])};
  };
  const nucleo = d => d.hallazgos.find(h => /Núcleo/.test(h));

  // 1. El caso que falló: acceso a 45° sobre el ejemplo con un solo carril mixto.
  await p.click('[data-ir=complejo]');
  await cargar('cruce_brt_bici.json');
  await p.fill('#angulo-nuevo', '45');
  await p.click('[data-nuevo-acceso]');
  await calculado();
  await p.click('#b-ajustar');
  informe.un_carril = {datos: await datos(), alcance: await alcance(), aviso: await p.evaluate(() => res.aviso)};
  assert(/^Cumple/.test(nucleo(informe.un_carril.datos)));
  assert(informe.un_carril.alcance.todos < 22, JSON.stringify(informe.un_carril.alcance));
  assert(/N2, con N>NE, 5, 1, 9\(1\)/.test(informe.un_carril.aviso));
  await elegir('carril', 'N', 'in', 1);
  assert(await p.isVisible('#compartido'));
  await foto('01_advertencia_carril_compartido');

  // 2. El caso de aceptación con izquierda, directo y derecha separados, BRT y bici.
  await cargar('cruce_carriles_separados.json');
  informe.separados = {datos: await datos(), alcance: await alcance(), aviso: await p.evaluate(() => res.aviso)};
  assert(!informe.separados.aviso && /^Cumple/.test(nucleo(informe.separados.datos)));
  assert(informe.separados.alcance.todos < 23);
  await foto('02_carriles_separados');
  await p.check('#ver-conflictos');
  await p.waitForTimeout(600);
  await foto('03_puntos_en_el_nucleo');
  await p.uncheck('#ver-conflictos');
  await ver('Conflictos');
  await foto('04_conflictos');
  await ver('Dibujo');

  // 3. Una isla no se puede poner fuera de la intersección.
  await p.mouse.click(...await pixel(35, 35), {button: 'right'});
  await p.click('#contexto button:has-text("Agregar isla aquí")');
  await p.waitForFunction(() => /fuera de la intersección/.test(document.getElementById('nota').textContent));
  assert.strictEqual(await p.evaluate(() => est.inter.intersections[0].islands.length), 0);
  informe.isla_rechazada = await p.textContent('#nota');

  // 4. Guardar y volver a abrir.
  const estado = () => p.evaluate(() => JSON.stringify([est.formas, est.inter, res]));
  await elegir('acceso', 'N');
  const antes = await estado();
  await p.click('#b-archivo');
  const [descarga] = await Promise.all([p.waitForEvent('download'), p.click('#b-guardar')]);
  await descarga.saveAs(path.join(SALIDA, 'aceptacion_1a2.json'));
  await p.click('#b-archivo');
  await p.click('#b-nueva');
  await calculado();
  await p.setInputFiles('#archivo', path.join(SALIDA, 'aceptacion_1a2.json'));
  await calculado();
  assert.strictEqual(await estado(), antes);
  informe.recarga_identica = true;
  for (const t of ['pdf', 'xlsx']) {
    const [d] = await Promise.all([p.waitForEvent('download', {timeout: 60000}), p.click(`#b-${t}`)]);
    await d.saveAs(path.join(SALIDA, `aceptacion_1a2.${t}`));
  }

  Object.assign(informe, {errores, solicitudes_de_red: red});
  assert.deepStrictEqual([errores, red], [[], []]);
  fs.writeFileSync(path.join(SALIDA, 'resultados.json'), JSON.stringify(informe, null, 1) + '\n');
  for (const n of ['un_carril', 'separados']) {
    const {datos: d, alcance: a} = informe[n];
    console.log(n, d.X, d.M, d.ciclo, d.fases, d.saturacion, d.incumplimientos, JSON.stringify(a), JSON.stringify(d.planeamiento.filas));
  }
  await navegador.close();
})().catch(e => { console.error('FALLA', e.message.slice(0, 1500), e.stack.split('\n').filter(x => x.includes('aceptacion_')).join()); process.exit(1); });
