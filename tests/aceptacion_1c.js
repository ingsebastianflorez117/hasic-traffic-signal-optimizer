'use strict';
// Prueba de aceptación de la Fase 1C (glorietas según la norma) sobre web/hasic.html, sin red.
// Uso: node tests/aceptacion_1c.js <carpeta de salida>      (requiere Playwright)
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const {RAIZ, iniciar} = require('./pagina');

const SALIDA = path.resolve(process.argv[2] ?? 'aceptacion');

(async () => {
  const {navegador, p, calculado, elegir, foto, ver, errores, red} = await iniciar(SALIDA);
  const informe = {navegador: await p.evaluate(() => navigator.userAgent), sistema: process.platform};
  const medir = () => p.evaluate(() => {
    const x = res.planes[plan];
    return {X: res.cruces, M: res.convergencias, D: res.divergencias, Ciclo: x.sin_semaforos ? 'sin semáforos' : x.ciclo,
      Saturación: x.saturacion, 'Demora (s/veh)': x.demora, Nivel: x.nivel, Incumplimientos: x.incumple};
  });
  const cruce = () => p.evaluate(() => est.inter.intersections[0]);
  const hallazgos = estado => p.evaluate(e => res.planes[plan].hallazgos.filas.filter(f => f[0] === e).map(f => f.slice(1).join(' | ')), estado);
  const abrir = async archivo => { await p.setInputFiles('#archivo', path.resolve(RAIZ, archivo)); await calculado(); };
  const nueva = async id => {
    await ver('Dibujo');
    await p.evaluate(id => document.getElementById(id).click(), id);
    await calculado();
    await p.click('#b-ajustar');
  };
  const poner = async (campo, valor) => {
    const s = `#inspector [data-num*='${campo}']`;
    await p.fill(s, String(valor));
    await p.press(s, 'Tab');
    await calculado();
  };
  const escoger = async (id, valor) => { await p.selectOption(`#${id}`, valor); await calculado(); };

  await p.click('[data-ir=complejo]');
  await calculado();

  // 1. La glorieta nueva cumple la tabla 6.5 del INVIAS y tiene la cebra a 20 m.
  await nueva('b-glorieta');
  const invias = (await hallazgos('Cumple')).filter(h => /tabla 6\.5/.test(h));
  assert.strictEqual(invias.length, 15);
  assert((await cruce()).accesses.every(a => a.crosswalk.offset_m === 20 && a.entry_radius_m === 30 && a.exit_radius_m === 40));
  assert(!(await hallazgos('No cumple')).some(h => /INVIAS/.test(h)));
  informe.glorieta_nueva = invias;
  await foto('01_glorieta_nueva');

  // 2. Cada medida que no cumple es un incumplimiento con su valor y su límite, y suma al contador.
  await elegir('anillo');
  const antes = (await medir()).Incumplimientos;
  await poner('central_island_radius_m', 12);
  let malos = await hallazgos('No cumple');
  assert(malos.some(h => h.includes('Diámetro de la isleta central (24.0 m, radio 12.0 m) < mínimo INVIAS (25 m)')), malos.join('\n'));
  assert(malos.some(h => /círculo inscrito \(42\.0 m\) < mínimo INVIAS \(50 m\)/.test(h)));
  const conFallas = await medir();
  assert(conFallas.Incumplimientos > antes);
  await p.click('#b-incumple');
  await p.waitForTimeout(500);
  await foto('02_incumplimientos');
  informe.incumplimientos = malos;
  // La misma glorieta como miniglorieta: se admite con advertencias.
  await escoger('clase-glorieta', 'mini');
  assert(!(await hallazgos('No cumple')).some(h => /INVIAS/.test(h)));
  assert((await hallazgos('Advertencia')).some(h => /24\.0 m, radio 12\.0 m.*Es una miniglorieta/.test(h)));
  await p.click('#b-deshacer'); await p.click('#b-deshacer'); await calculado();
  assert.strictEqual((await medir()).Incumplimientos, antes);
  await ver('Dibujo');

  // 3. La cebra se puede acercar, con la advertencia del Manual y la del bloqueo del anillo.
  await elegir('cebra', 'E');
  await poner('offset_m', 7);
  const cebra = (await hallazgos('Advertencia')).find(h => /Este.*Cebra en la glorieta/.test(h));
  assert.match(cebra, /A 7\.0 m del anillo.*20 m o más.*Manual de Señalización Vial de Colombia 2024, 6\.1\.3\.8/);
  assert((await hallazgos('Advertencia')).some(h => /Este.*Bloqueo del anillo por cola.*cabe 1 vehículo.*lo bloquea.*Criterio HASIC/.test(h)));
  informe.cebra_a_7_m = cebra;
  await foto('03_cebra_a_7_m');

  // 4. Glorieta sin semáforos: brechas, demora de control y nivel.
  await abrir('data/v2/glorieta_semaforizada.json');
  await p.click('#b-ajustar');
  informe.con_semaforos = await medir();
  await elegir('anillo');
  await escoger('modo-semaforos', 'yield');
  informe.sin_semaforos = await medir();
  assert.strictEqual(informe.sin_semaforos.Ciclo, 'sin semáforos');
  assert.match(await p.textContent('#resumen'), /Ceda el paso/);
  assert.strictEqual(await p.evaluate(() => est.controles.filter(c => c.tipo === 'semaforo').length), 0);
  await foto('04_sin_semaforos');
  for (const t of ['Entretiempos', 'Fases', 'Planeamiento']) {
    await ver(t);
    assert.match(await p.textContent('#pagina'), /ceden el paso: no hay ciclo/);
  }
  await ver('Desempeño');
  assert.match(await p.textContent('#pagina'), /aceptación de brechas.*NCHRP 672|NCHRP 672.*aceptación de brechas/s);
  await foto('05_desempeno');
  const filas = () => p.evaluate(() => res.planes[0].ceden);
  informe.entradas = await filas();
  const capacidad = async () => { const t = await filas(); return t.filas.map(f => +f[t.columnas.indexOf('Capacidad c')]); };
  const conHcm2010 = await capacidad();
  await escoger('modelo-capacidad', 'hcm6');
  assert((await capacidad()).every((c, i) => c > conHcm2010[i]));
  await p.click('#b-deshacer'); await calculado();

  // 5. Bicicletas: la senda cambia los conflictos y libera capacidad en el anillo.
  await nueva('b-glorieta');
  const doc = await cruce();
  for (const a of doc.accesses) {
    const mov = [...new Set(a.lanes.flatMap(c => c.movements))];
    for (const m of mov) { a.volumes.vehicle[m] = {cars: 120}; a.volumes.bici[m] = {bicycles: 60}; }
    a.lanes.push({direction: 'in', index: 9, type: 'bici', width_m: 1.5, movements: mov}, {direction: 'out', index: 9, type: 'bici', width_m: 1.5});
  }
  doc.roundabout.signal_mode = 'yield';
  const archivo = path.join(SALIDA, 'glorieta_bici.json');
  fs.writeFileSync(archivo, JSON.stringify({project: {name: 'Glorieta con carriles bici', version: '2.0'}, intersections: [doc], connections: []}));
  await abrir(archivo);
  await p.click('#b-ajustar');
  await ver('Dibujo');
  await p.check('#ver-conflictos');
  await p.waitForTimeout(500);
  await elegir('anillo');
  informe.bici_mezclada = await medir();
  const mezclada = await capacidad();
  await foto('06_bici_mezclada');
  await escoger('trato-bici', 'segregated');
  informe.bici_segregada = await medir();
  assert.notDeepStrictEqual([informe.bici_segregada.X, informe.bici_segregada.M], [informe.bici_mezclada.X, informe.bici_mezclada.M]);
  const segregada = await capacidad(), tipos = (await filas()).filas.map(f => f[1]);
  assert(tipos.every((t, i) => /Bici/.test(t) || segregada[i] > mezclada[i]), JSON.stringify([tipos, mezclada, segregada]));
  await foto('07_bici_segregada');

  // 6. Exportar y volver a abrir da lo mismo.
  const bajar = async (id, nombre) => {
    const [d] = await Promise.all([p.waitForEvent('download', {timeout: 90000}), p.evaluate(id => document.getElementById(id).click(), id)]);
    await d.saveAs(path.join(SALIDA, nombre));
  };
  await bajar('b-pdf', 'glorieta_sin_semaforos.pdf');
  await bajar('b-xlsx', 'glorieta_sin_semaforos.xlsx');
  await bajar('b-guardar', 'glorieta_sin_semaforos.json');
  const final = await medir();
  await abrir(path.join(SALIDA, 'glorieta_sin_semaforos.json'));
  assert.deepStrictEqual(await medir(), final);

  // 7. Miniglorieta nueva, con las medidas de la guía de la UPTC.
  await nueva('b-miniglorieta');
  assert(!(await hallazgos('No cumple')).length, (await hallazgos('No cumple')).join('\n'));
  assert((await hallazgos('Cumple')).some(h => /círculo inscrito \(30\.0 m\); la UPTC recomienda entre 23 y 32 m/.test(h)));
  await foto('08_miniglorieta');

  assert.deepStrictEqual([errores, red], [[], []]);
  informe.errores = errores; informe.solicitudes_de_red = red;
  fs.writeFileSync(path.join(SALIDA, 'informe.json'), JSON.stringify(informe, null, 2));
  console.log(JSON.stringify({...informe, glorieta_nueva: invias.length, entradas: undefined}, null, 1));
  await navegador.close();
})().catch(e => { console.error(e); process.exit(1); });
