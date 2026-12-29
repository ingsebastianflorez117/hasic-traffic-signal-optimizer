'use strict';
// Prueba de aceptación de la Fase 1A sobre web/hasic.html, abierta como archivo y sin red.
// Uso: node tests/aceptacion_1a.js <carpeta de salida>      (requiere Playwright)
// Todo se hace con los botones, campos y arrastres de la página. Deja capturas y resultados.json.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {RAIZ, iniciar} = require('./pagina');

const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');
const EJEMPLO = JSON.parse(fs.readFileSync(path.join(RAIZ, 'data/v2/cruce_brt_bici.json'), 'utf8'));
const RUTA = 'intersections-0-accesses';

(async () => {
  const {navegador, p, abrir, calculado, escribir, elegir, datos, foto, ver, arrastrar, errores, red} = await iniciar(SALIDA);
  const informe = {navegador: `Chromium ${navegador.version()}`};

  // Paso 2: intersección nueva, cuatro accesos con mixto, BRT y bici, y cebras de 1,2 m.
  await p.click('[data-ir=complejo]');
  await p.click('#b-archivo');
  await p.click('#b-nueva');
  await calculado();
  const accesos = await p.evaluate(() => est.accesos.map(a => a[0]));
  for (const [i, a] of accesos.entries()) {
    for (const sentido of ['in', 'out']) for (const tipo of ['brt', 'bici']) {
      await elegir('acceso', a);
      await p.click(`[data-op='${JSON.stringify(['agregar_carril', a, sentido, tipo])}']`);
      await p.waitForTimeout(80);
    }
    await elegir('acceso', a);
    await escribir(`#f-${RUTA}-${i}-length_m`, 45);
    await elegir('cebra', a);
    await escribir(`#f-${RUTA}-${i}-crosswalk-width_m`, 1.2);
    await escribir(`#f-${RUTA}-${i}-crosswalk-pedestrians_per_hour`, 300);
  }
  await p.click('#p-datos [data-tab="Volúmenes"]');
  for (const [i, a] of accesos.entries()) {
    const v = EJEMPLO.intersections[0].accesses.find(x => x.id === a).volumes;
    for (const [usuario, movimientos] of Object.entries(v)) for (const [m, campos] of Object.entries(movimientos)) {
      for (const [campo, n] of Object.entries(campos)) {
        if (n) await escribir(`[data-celda='${JSON.stringify(['intersections', 0, 'accesses', i, 'volumes', usuario, m, campo])}']`, n);
      }
    }
  }
  await p.click('#p-datos [data-tab="Elementos"]');
  await elegir('acceso', 'N');
  await calculado();

  // Paso 3: resultados de partida.
  informe.base = await datos();
  await foto('01_base_dibujo');
  await p.check('#ver-conflictos');
  await p.waitForTimeout(500);
  await foto('02_base_conflictos');
  await p.uncheck('#ver-conflictos');
  await ver('Planeamiento');
  await foto('03_base_planeamiento');
  await ver('Dibujo');

  // Paso 4: el carril BRT del acceso Norte pasa a mixto.
  await elegir('carril', 'N', 'in', 0);
  await p.selectOption('#tipo-carril', 'mixed');
  await p.click('#impacto button:text-is("Aplicar y recalcular")');  // desde la 1B.1, pregunta por la demanda BRT
  await calculado();
  informe.brt_a_mixto = await datos();
  await foto('04_brt_a_mixto');
  await p.click('#b-deshacer');
  await calculado();
  assert.deepStrictEqual(await datos(), informe.base, 'Deshacer debe devolver los resultados de partida');

  // Paso 5: se arrastra el acceso Norte de 90° a 75° sobre el dibujo.
  await elegir('acceso', 'N');
  await arrastrar(c => c.tipo === 'rumbo', (x, y) => {
    const radio = Math.hypot(x, y), g = 75 * Math.PI / 180;
    return [radio * Math.cos(g), -radio * Math.sin(g)];
  });
  await calculado();
  assert.strictEqual(await p.evaluate(() => est.inter.intersections[0].accesses[0].angle_deg), 75);
  informe.angulo_75 = await datos();
  await foto('05_norte_a_75');

  // Paso 6: guardar, empezar otra intersección y volver a abrir el archivo.
  const estado = () => p.evaluate(() => JSON.stringify([est.formas, est.inter, res]));
  const antes = await estado();
  await p.click('#b-archivo');
  const [descarga] = await Promise.all([p.waitForEvent('download'), p.click('#b-guardar')]);
  const archivo = path.join(SALIDA, 'aceptacion.json');
  await descarga.saveAs(archivo);
  await p.click('#b-archivo');
  await p.click('#b-nueva');
  await calculado();
  assert.notStrictEqual(await estado(), antes);
  await p.setInputFiles('#archivo', archivo);
  await calculado();
  assert.strictEqual(await estado(), antes, 'El dibujo, el JSON y los cálculos deben ser idénticos');
  informe.recarga_identica = true;
  await foto('06_json_recargado');
  await ver('Conflictos');
  await p.waitForTimeout(1500);
  await foto('07_tabla_conflictos');

  for (const t of ['pdf', 'xlsx']) {
    const [d] = await Promise.all([p.waitForEvent('download', {timeout: 60000}), p.click(`#b-${t}`)]);
    await d.saveAs(path.join(SALIDA, `aceptacion.${t}`));
  }

  // Paso 1: el respaldo sigue abriendo sin conexión.
  await p.close();
  const v1 = await abrir('web/v1/hasic.html');
  await v1.waitForFunction(() => /Ciclo/.test(document.getElementById('resumen').textContent), null, {timeout: 60000});
  informe.v1 = await v1.evaluate(() => document.getElementById('resumen').innerText.replace(/\s+/g, ' '));
  await v1.screenshot({path: path.join(SALIDA, '00_respaldo_v1.png')});

  informe.errores = errores;
  informe.solicitudes_de_red = red;
  assert.deepStrictEqual([errores, red], [[], []]);
  const {base, brt_a_mixto: mixto, angulo_75: giro} = informe;
  assert(mixto.X !== base.X && mixto.ciclo !== base.ciclo && giro.X !== base.X);
  fs.writeFileSync(path.join(SALIDA, 'resultados.json'), JSON.stringify(informe, null, 1) + '\n');
  for (const [n, d] of Object.entries({base, mixto, giro})) console.log(n, d.X, d.M, d.ciclo, d.fases, d.saturacion, JSON.stringify(d.planeamiento.filas));
  console.log('v1', informe.v1);
  await navegador.close();
})().catch(e => { console.error('FALLA', e.message.slice(0, 1500), e.stack.split('\n').filter(x => x.includes('aceptacion_')).join()); process.exit(1); });
