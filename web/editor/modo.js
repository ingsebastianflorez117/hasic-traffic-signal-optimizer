'use strict';
// Une el editor geométrico con la página: qué paneles, resultados y menús usa este modo.
const sinSemaforos = parrafo('Todas las entradas de la glorieta ceden el paso: no hay ciclo, fases ni entretiempos. La capacidad y la demora están en Desempeño.');
const PAGINAS_EDITOR = {
  ...PAGINAS,
  Entretiempos: (r, p) => p?.sin_semaforos ? sinSemaforos : PAGINAS.Entretiempos(r, p),
  Planeamiento: (r, p) => p?.sin_semaforos ? sinSemaforos : PAGINAS.Planeamiento(r, p),
  Diagnóstico: (r, p) => {
    const lista = (t, l) => l.length ? `<p><b>${t}:</b> ${esc(l.map(f => `${f[2]} (${f[1]}, ${f[0].toLowerCase()})`).join('; '))}.</p>` : '';
    const u = plan === 0 && ultimoDiagnostico;
    return (p ? `<div id="por-grupo">${tabla(p.por_grupo)}</div>` : '') + (u && (u.aparecen.length || u.desaparecen.length) ?
      `<div id="diagnostico-cambio">${lista('Aparecen con el último cambio', u.aparecen)}${lista('Desaparecen con el último cambio', u.desaparecen)}</div>` : '') + PAGINAS.Diagnóstico(r, p);
  },
  Conflictos: r => `<p><b>${r.cruces}</b> cruces (X), <b>${r.convergencias}</b> convergencias (M) y <b>${r.divergencias}</b> divergencias (D), calculados desde el JSON.</p>` +
    tabla(r.resumen_puntos) + parrafo(esc(r.nota_puntos)) +
    h2('Por tipo de usuario') + tabla(r.por_usuario) +
    h2('Matriz de compatibilidad entre grupos') + parrafo(esc(r.nota_matriz)) + tabla(r.conflictos) +
    h2('Puntos X, M y D entre grupos') + tabla(r.entre_grupos) +
    (r.rotacionales ? h2('Movimientos rotacionales y equivalentes RILSA') + tabla(r.rotacionales) : '') +
    h2('Puntos de cruce, convergencia y divergencia') + tabla(r.puntos) +
    h2('Vehículo y peatón, y proximidad') + tabla(r.otros_puntos) +
    h2('Planta') + figura('planta', 'Planta con los puntos de conflicto', 'media'),
  Fases: (r, p) => p?.sin_semaforos ? sinSemaforos : (PAGINAS.Fases(r, p) || '') + h2('Semáforos y líneas de parada') + tabla(r.semaforos, [3, 6]),
  Desempeño: (r, p) => p && h2(`Por qué el nivel es ${p.nivel}`) + `<p id="explicacion">${esc(p.explicacion)}</p>` +
    h2('Desglose de la demora por carril') + tabla(p.desglose) + parrafo(esc(r.nota_demora)) +
    (p.ceden ? h2('Entradas que ceden el paso: aceptación de brechas') + tabla(p.ceden) : '') +
    (r.entrecruzamiento ? h2('Tramos de entrecruzamiento del anillo') + tabla(r.entrecruzamiento) + parrafo(esc(r.nota_secciones)) : '') +
    (p.sin_semaforos ? '' : h2('Demora por fase') + tabla(p.por_fase)) + h2('Demora por movimiento') + tabla(p.por_movimiento) +
    parrafo(esc(r.nota_bici)) + PAGINAS.Desempeño(r, p) + h2('Demanda por carril') + tabla(r.demanda),
};

const paraFirma = a => [a.id, a.crosswalk.enabled, a.splitter_island.enabled, a.splitter_island.refuge, a.splitter_island.shape, est.cabezas[a.id].map(c => c[1]),
  a.lanes.map(c => [c.direction, c.type])];
const paraFirmaAnillo = g => g && [g.ring_lanes.length, g.signal_mode, g.signalized_accesses, g.kind, g.bike_treatment, g.capacity_model, g.through_axis];
// Lo que cambia los campos de la cebra y del acceso elegidos.
const paraFirmaCruce = x => x && [x.crosswalk.split, !!x.crosswalk.bike_crossing, x.left_turn, x.right_turn_channel && x.right_turn_channel.crosswalk, x.side_paths.map(p => p.side), est.canales[x.id]];

MODOS.complejo = {
  clave: 'hasic.v2.documento',
  // El inspector queda fijo sobre cualquier pestaña.
  paneles: Object.fromEntries(Object.entries(PANELES_EDITOR).map(([n, f]) => [n, () => inspector() + f()])),
  paginas: PAGINAS_EDITOR,
  leer: leerEditor,
  firma: () => [est.sel, paraFirmaCruce(accesoActual()), est.accesos, est.giros[est.acceso], est.compartidos, est.demanda.map(f => f.slice(1)), cruce().max_accesses, cruce().type, paraFirmaAnillo(cruce().roundabout),
    cruce().accesses.map(paraFirma), cruce().islands.map(x => [x.id, x.kind, x.shape, x.access, x.vertices?.length]),
    est.inter.intersections.length, est.inter.connections.length],
  valores: valoresEditor,
  resumen: r => [['Cruces X', r.cruces], ['Convergencias M', r.convergencias], ['Divergencias D', r.divergencias]],
  nombre: () => est.inter.project.name,
  longitudCebra: () => rutaAcceso('crosswalk', 'length_m'),
  ayuda: 'Clic en un elemento para ver sus datos en el inspector. Arrastre las islas, los semáforos, las líneas de parada y los controles azules: cambian el JSON y todo se recalcula. Clic derecho, o toque sostenido, para agregar y eliminar.',
  elegir: elegirEnPlano,
  menu: menuEditor,
  cambio: cambioEditor,
  operar: operarEditor,
  avisos: avisosEditor,
  comparar: compararResultados,
};
