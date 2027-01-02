'use strict';
// Prueba de aceptación de la Fase 1B.1 (reactividad, semáforos, regla y diagnóstico) sobre web/hasic.html, sin red.
// Uso: node tests/aceptacion_1b1.js <carpeta de salida>      (requiere Playwright)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {RAIZ, iniciar} = require('./pagina');

const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');

(async () => {
  const {navegador, p, calculado, elegir, foto, ver, arrastrar, pixel, errores, red} = await iniciar(SALIDA);
  const informe = {navegador: await p.evaluate(() => navigator.userAgent), sistema: process.platform};
  const medir = () => p.evaluate(() => {
    const x = res.planes[plan];
    return {'Demanda BRT (buses/h)': res.brt, X: res.cruces, M: res.convergencias, D: res.divergencias, Fases: x.fases, 'Ciclo (s)': x.ciclo,
      Saturación: x.saturacion, 'Demora (s/veh)': x.demora, Nivel: x.nivel, Incumplimientos: x.incumple};
  });
  const todo = () => p.evaluate(() => JSON.stringify([est.inter, est.formas, {...res}]));
  const cruce = () => p.evaluate(() => est.inter.intersections[0]);
  const hallazgos = () => p.evaluate(() => res.planes[plan].hallazgos.filas.map(f => f.join(' | ')));
  const boton = (texto, donde = '#panel') => p.click(`${donde} button:text-is("${texto}")`);
  const poner = async (campo, valor) => {
    const s = `#inspector [data-num*='${campo}']`;
    await p.fill(s, String(valor));
    await p.press(s, 'Tab');
    await calculado();
  };
  const abrir = async archivo => { await p.setInputFiles('#archivo', path.join(RAIZ, archivo)); await calculado(); };

  await p.click('[data-ir=complejo]');
  await calculado();
  await abrir('data/v2/glorieta_semaforizada.json');
  await p.click('#b-ajustar');
  await foto('01_antes');
  const antes = informe.antes = await medir();

  // 1. Eliminar el BRT del Norte y del Sur. El diálogo pregunta; Cancelar no cambia nada.
  await elegir('carril', 'N', 'in', 0);
  const inicio = await todo();
  await boton('Eliminar');
  await p.waitForSelector('#impacto[open]');
  await foto('02_dialogo');
  assert.match(await p.textContent('#impacto'), /1 BRT/);
  await boton('Cancelar', '#impacto');
  await p.waitForTimeout(300);
  assert.strictEqual(await todo(), inicio);
  await boton('Eliminar');
  await boton('Aplicar y recalcular', '#impacto');
  await calculado();
  informe.sin_brt_norte = await medir();
  assert.deepStrictEqual((await cruce()).accesses.map(a => Object.keys(a.volumes.brt)), [[], [], [], []]);
  await elegir('carril', 'S', 'out', 0);
  await boton('Eliminar');  // ya no tiene movimientos: no hay nada que preguntar
  await calculado();
  const despues = informe.despues = await medir();
  assert.strictEqual(despues['Demanda BRT (buses/h)'], 0);
  assert(despues.X < antes.X && despues.M < antes.M && despues.D < antes.D && despues.Fases < antes.Fases);
  assert(despues['Ciclo (s)'] < antes['Ciclo (s)'] && +despues['Demora (s/veh)'] < +antes['Demora (s/veh)']);
  assert(!(await hallazgos()).some(h => /BRT/.test(h)));
  assert(!await p.evaluate(() => JSON.stringify([res.por_usuario, res.demanda, res.carriles, res.planes])).then(t => /brt/i.test(t)));
  await foto('03_despues');

  // 2. Deshacer y rehacer recalculan y devuelven exactamente lo mismo.
  const sinBrt = await todo();
  await p.click('#b-deshacer'); await p.click('#b-deshacer'); await calculado();
  assert.deepStrictEqual(await medir(), antes);
  await p.click('#b-rehacer'); await p.click('#b-rehacer'); await calculado();
  assert.deepStrictEqual(await medir(), despues);
  assert.deepStrictEqual(JSON.parse(await todo())[0], JSON.parse(sinBrt)[0]);

  // 3. El BRT también se puede conservar por los carriles mixtos.
  await p.click('#b-deshacer'); await p.click('#b-deshacer'); await calculado();
  await elegir('carril', 'N', 'in', 0);
  await boton('Eliminar');
  await p.selectOption('#impacto select', 'mantener');
  await boton('Aplicar y recalcular', '#impacto');
  await calculado();
  informe.brt_por_mixto = await medir();
  assert.strictEqual(informe.brt_por_mixto['Demanda BRT (buses/h)'], antes['Demanda BRT (buses/h)']);
  await p.click('#b-deshacer'); await calculado();

  // 4. Cambio de tipo, isla, semáforo y acceso: cada uno recalcula y Deshacer lo revierte.
  informe.deshacer = {};
  const probar = async (nombre, accion) => {
    const resultados = () => p.evaluate(() => JSON.stringify({...res, firma: 0}));
    const antesDe = await resultados(), a = await medir(), doc = JSON.stringify(await cruce());
    await accion();
    if (await p.isVisible('#impacto[open]')) await boton('Aplicar y recalcular', '#impacto');
    await calculado();
    const b = await medir(), doc2 = JSON.stringify(await cruce());
    assert.notStrictEqual(doc2, doc, nombre);
    assert.notStrictEqual(await resultados(), antesDe, nombre);
    await p.click('#b-deshacer'); await calculado();
    assert.deepStrictEqual([await medir(), JSON.stringify(await cruce())], [a, doc], `deshacer ${nombre}`);
    await p.click('#b-rehacer'); await calculado();
    assert.deepStrictEqual([await medir(), JSON.stringify(await cruce())], [b, doc2], `rehacer ${nombre}`);
    await p.click('#b-deshacer'); await calculado();
    informe.deshacer[nombre] = [a, b].map(x => `${x.X}/${x.M}/${x.D}, ${x['Ciclo (s)']} s, ${x['Demora (s/veh)']} s/veh`).join(' a ');
  };
  await probar('cambiar el BRT a mixto', async () => { await elegir('carril', 'N', 'in', 0); await p.selectOption('#tipo-carril', 'mixed'); await p.waitForTimeout(400); });
  await probar('eliminar el refugio', async () => { await elegir('separador', 'E'); await boton('Eliminar'); });
  await probar('quitar el semáforo del Oeste', async () => { await elegir('semaforos', 'O'); await boton('Quitar el semáforo del acceso'); });
  await probar('eliminar el acceso Oeste', async () => { await elegir('acceso', 'O'); await boton('Eliminar acceso'); await p.waitForSelector('#impacto[open]'); });
  await probar('eliminar la cebra del Sur', async () => { await elegir('cebra', 'S'); await boton('Eliminar cebra'); });

  // 5. Semáforo y línea de parada: van juntos, se guardan en el JSON y cambian el despeje.
  const linea = a => p.evaluate(a => est.inter.intersections[0].accesses.find(x => x.id === a), a).then(x => x.crosswalk.offset_m);  // la línea va con la cebra
  const entretiempos = () => p.evaluate(() => JSON.stringify(res.entretiempos.filas));
  const tz = await entretiempos();
  await elegir('anillo');
  await arrastrar("c => c.tipo === 'semaforo' && /^Semáforo E-1/.test(c.ayuda)", (x, y) => [x + 8, y]);
  await calculado();
  const celdas = JSON.parse(tz).flat(), nuevas = JSON.parse(await entretiempos()).flat();
  informe.semaforo_movido = {cebra_al_anillo: [20, await linea('E')], entretiempos_que_cambian: nuevas.filter((v, i) => v !== celdas[i]).length, ...await medir()};
  assert(Math.abs(await linea('E') - 28) <= 0.25, await linea('E'));
  assert.notStrictEqual(await entretiempos(), tz);
  await p.click('#b-deshacer'); await calculado();
  assert.strictEqual(await entretiempos(), tz);
  await arrastrar("c => c.tipo === 'linea' && /parada O/.test(c.ayuda)", (x, y) => [x - 6, y]);
  await calculado();
  assert(Math.abs(await linea('O') - 26) <= 0.25);
  assert.notStrictEqual(await entretiempos(), tz);
  await foto('04_linea_movida');
  await p.click('#b-deshacer'); await calculado();
  assert(await p.evaluate(() => { const f = [...plano.children].map(e => e.outerHTML); return f.findLastIndex(h => /e5484d/.test(h)) > f.findLastIndex(h => /<polygon/.test(h)); }), 'Los semáforos van encima de las islas');
  informe.cabezas = await p.evaluate(() => res.semaforos.filas);
  await elegir('semaforos', 'N');
  for (let i = 0; i < 4; i++) await p.click('#b-mas');
  const [cx, cy] = await pixel(0, 0), [dx, dy] = await pixel(0, 45);
  await p.mouse.move(cx, cy); await p.mouse.down(); await p.mouse.move(cx, cy + dy - cy, {steps: 5}); await p.mouse.up();
  await foto('05_semaforos_de_cerca');
  await p.click('#b-ajustar');

  // 6. Regla: no toca el JSON ni el cálculo.
  const previo = await todo();
  await p.click('#b-medir');
  const dato = () => p.textContent('#regla-dato');
  const rapida = async nombre => { await p.focus('#regla-rapida'); await p.selectOption('#regla-rapida', nombre); return +(await dato()).match(/: ([\d.]+) m/)[1]; };
  informe.regla = {};
  for (const [n, v] of Object.entries({'Radio de la isla central': 15, 'Ancho del anillo': 8, 'Ancho del carril de entrada N1': 3.5, 'Separador N, longitud': 26,
    'Cebra N, ancho': 2, 'Cebra N, longitud de borde a borde': 18.7, 'Entre los semáforos E-1 y E-2': null})) {
    informe.regla[n] = await rapida(n);
    if (v) assert.strictEqual(informe.regla[n], v, n);
  }
  await foto('06_medidas_de_elementos');
  await p.click('#regla-limpiar');
  assert.strictEqual(await p.locator('#mediciones line').count(), 0);
  const clic = async (x, y) => p.mouse.click(...await pixel(x, y));
  await clic(0.1, 0.1); await clic(15.05, 0.1);
  assert.match(await dato(), /^15\.00 m, Δx 15\.00/);
  await p.uncheck('#regla-iman');
  await p.selectOption('#regla-paso', '1');
  await p.check('#regla-cadena');
  await clic(30.2, -30.1); await clic(40.3, -29.8); await clic(40.1, -50.2);
  assert.match(await dato(), /Total: 30\.00 m/);
  await p.keyboard.press('Escape');
  await foto('07_regla');
  await p.click('#regla-limpiar');
  await p.click('#b-medir');
  assert.strictEqual(await todo(), previo);

  // 7. Leyenda, puntos y rótulos de cebra que no se tapan.
  await p.check('#ver-conflictos');
  await p.waitForTimeout(500);
  informe.leyenda = await p.$$eval('.leyenda li', l => l.filter(e => e.offsetParent).map(e => e.textContent));
  for (const t of ['Semáforo', 'Cebra', 'Línea de parada', 'Cruce', 'Convergencia', 'Divergencia']) assert(informe.leyenda.includes(t), t);
  await foto('08_leyenda_y_puntos');
  await p.uncheck('#ver-conflictos');
  // En un solo paso: con $$eval el dibujo puede rehacerse entre buscar los rótulos y medirlos.
  const choques = await p.evaluate(() => { const c = [...document.querySelectorAll('#plano .rotulo')].map(e => e.getBoundingClientRect()); return c.flatMap((a, i) => c.slice(i + 1).filter(b => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom)).length; });
  assert.strictEqual(choques, 0);
  const altos = await p.evaluate(() => [...document.querySelectorAll('#plano .rotulo')].map(e => e.getBoundingClientRect().height));
  assert(altos.every(h => h >= 11), String(altos));

  // 8. Incumplimientos: lleva al detalle. Desempeño explica el nivel.
  await p.click('#b-incumple');
  assert.strictEqual(await p.locator('#pagina > .scroll tbody tr').count(), antes.Incumplimientos);
  await foto('09_incumplimientos');
  await p.click('[data-filtro=""]');
  await ver('Desempeño');
  informe.explicacion = await p.textContent('#explicacion');
  informe.desglose = await p.evaluate(() => res.planes[plan].desglose);
  await foto('10_por_que_nivel_f');
  await ver('Dibujo');

  // 9. Aviso de resultados viejos mientras no se ha recalculado, y de demanda sin carril al abrir un archivo.
  await p.evaluate(() => { clearTimeout(relojCalculo); });
  const avisado = await p.evaluate(async () => { await fijar([['intersections', 0, 'accesses', 0, 'speed_kmh'], 60]); clearTimeout(relojCalculo); return !document.getElementById('viejo').hidden; });
  assert(avisado);
  await foto('14_cambios_sin_recalcular');
  await p.click('#b-recalcular');
  await calculado();
  assert(await p.isHidden('#viejo'));
  const doc = JSON.parse(fs.readFileSync(path.join(RAIZ, 'data/v2/glorieta_semaforizada.json')));
  doc.intersections[0].accesses.find(a => a.id === 'E').lanes = doc.intersections[0].accesses.find(a => a.id === 'E').lanes.map(l => ({...l, movements: l.movements.filter(m => m !== '8')}));
  fs.writeFileSync(path.join(SALIDA, 'huerfano.json'), JSON.stringify(doc));
  await p.setInputFiles('#archivo', path.join(SALIDA, 'huerfano.json'));
  await calculado();
  assert.match(await p.textContent('#avisos'), /8\s+E→/);
  await p.click('#b-resolver');
  await foto('11_movimiento_huerfano');
  await boton('Aplicar y recalcular', '#impacto');
  await calculado();
  assert(await p.isHidden('#avisos'));
  fs.unlinkSync(path.join(SALIDA, 'huerfano.json'));

  // 10. Glorieta básica creada desde cero: 1 carril por sentido, 2 en el anillo.
  await p.click('#b-archivo');
  await p.click('#b-glorieta-basica');
  await calculado();
  const g = await cruce();
  assert.strictEqual(g.roundabout.ring_lanes.length, 2);
  assert(g.accesses.length === 4 && g.accesses.every(a => a.lanes.length === 2 && a.crosswalk.enabled && a.splitter_island.enabled));
  await p.click('#p-datos [data-tab="Volúmenes"]');
  for (const [i, v] of [60, 220, 50, 60, 200, 50, 40, 180, 40, 40, 170, 40].entries()) { await p.fill(`#v-${i}-0`, String(v)); await p.press(`#v-${i}-0`, 'Tab'); }
  await calculado();
  informe.basica = await medir();
  assert(informe.basica.X > 0 && informe.basica.M > 0 && informe.basica.D > 0);
  const nucleo = (await hallazgos()).find(h => /\| Núcleo \|/.test(h));
  assert.match(nucleo, /^Cumple/);
  informe.basica_planeamiento = await p.evaluate(() => res.planes[0].planeamiento.filas);
  await p.click('#p-datos [data-tab="Elementos"]');
  await p.check('#ver-conflictos');
  await p.waitForTimeout(500);
  await foto('12_glorieta_basica');
  await p.uncheck('#ver-conflictos');
  await ver('Conflictos');
  await foto('13_glorieta_basica_conflictos');
  await p.click('#b-archivo');
  const [descarga] = await Promise.all([p.waitForEvent('download'), p.click('#b-guardar')]);
  await descarga.saveAs(path.join(SALIDA, 'glorieta_basica.json'));
  const guardado = JSON.parse(fs.readFileSync(path.join(SALIDA, 'glorieta_basica.json'))).intersections[0].conflicts;
  for (const t of ['X', 'M', 'D']) assert.strictEqual(guardado.filter(c => c.type === t).length, informe.basica[t]);
  for (const t of ['pdf', 'xlsx']) {
    const [d] = await Promise.all([p.waitForEvent('download', {timeout: 120000}), p.click(`#b-${t}`)]);
    await d.saveAs(path.join(SALIDA, `glorieta_basica.${t}`));
  }
  await abrir(path.relative(RAIZ, path.join(SALIDA, 'glorieta_basica.json')));
  assert.deepStrictEqual(await medir(), informe.basica);

  // En una ventana baja, el dibujo conserva la mitad del alto.
  await p.setViewportSize({width: 1340, height: 626});
  await p.click('#p-resultados [data-tab="Dibujo"]');
  await p.click('#b-ajustar');
  await foto('15_ventana_baja');
  informe.alto_del_dibujo = await p.evaluate(() => plano.clientHeight);
  assert(informe.alto_del_dibujo >= 313, informe.alto_del_dibujo);

  // 11. El modo sencillo sigue igual.
  await p.click('[data-ir=simple]');
  await calculado();
  informe.modo_sencillo = await p.evaluate(() => ({ciclo: res.planes[0].ciclo, demora: res.planes[0].demora}));
  assert(await p.isHidden('#b-medir'));

  Object.assign(informe, {errores, solicitudes_de_red: red});
  assert.deepStrictEqual([errores, red], [[], []]);
  fs.writeFileSync(path.join(SALIDA, 'resultados.json'), JSON.stringify(informe, null, 1) + '\n');
  console.table({antes, 'sin BRT en N': informe.sin_brt_norte, 'sin BRT en N y S': despues, 'BRT por mixto': informe.brt_por_mixto, 'glorieta básica': informe.basica});
  console.log(informe.deshacer, informe.semaforo_movido, informe.regla, informe.explicacion, informe.sistema, informe.navegador);
  await navegador.close();
})().catch(e => { console.error('FALLA', e.message.slice(0, 1500), e.stack.split('\n').filter(x => x.includes('aceptacion_')).join()); process.exit(1); });
