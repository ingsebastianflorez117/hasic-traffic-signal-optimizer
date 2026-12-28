'use strict';
// Une el editor geométrico con la página: qué paneles, resultados y menús usa este modo.
const PAGINAS_EDITOR = {
  ...PAGINAS,
  Conflictos: r => `<p><b>${r.cruces}</b> cruces (X) y <b>${r.convergencias}</b> convergencias (M), calculados desde el JSON.</p>` +
    h2('Por tipo de usuario') + tabla(r.por_usuario) +
    h2('Matriz de compatibilidad entre grupos') + parrafo(esc(r.nota_matriz)) + tabla(r.conflictos) +
    h2('Puntos de cruce y convergencia') + tabla(r.puntos) +
    h2('Vehículo y peatón, y proximidad') + tabla(r.otros_puntos) +
    h2('Planta') + figura('planta', 'Planta con los puntos de conflicto', 'media'),
  Desempeño: (r, p) => p && parrafo(esc(r.nota_bici)) + PAGINAS.Desempeño(r, p) + h2('Demanda por carril') + tabla(r.demanda),
};

const paraFirma = a => [a.id, a.crosswalk.enabled, a.splitter_island.enabled, a.splitter_island.refuge, a.splitter_island.shape,
  a.lanes.map(c => [c.direction, c.type])];

MODOS.complejo = {
  clave: 'hasic.v2.documento',
  // El inspector queda fijo sobre cualquier pestaña.
  paneles: Object.fromEntries(Object.entries(PANELES_EDITOR).map(([n, f]) => [n, () => inspector() + f()])),
  paginas: PAGINAS_EDITOR,
  leer: leerEditor,
  firma: () => [est.sel, est.accesos, est.giros[est.acceso], est.compartidos, est.demanda.map(f => f.slice(1)), cruce().max_accesses,
    cruce().accesses.map(paraFirma), cruce().islands.map(x => [x.id, x.kind, x.shape, x.access, x.vertices?.length]),
    est.inter.intersections.length, est.inter.connections.length],
  valores: valoresEditor,
  resumen: r => [['Cruces X', r.cruces], ['Convergencias M', r.convergencias]],
  nombre: () => est.inter.project.name,
  longitudCebra: () => rutaAcceso('crosswalk', 'length_m'),
  ayuda: 'Clic en un acceso, carril, cebra, separador o isla para ver sus datos en el inspector. Arrastre las islas y los controles azules: cambian el JSON y todo se recalcula. Clic derecho, o toque sostenido, para agregar y eliminar.',
  elegir: elegirEnPlano,
  menu: menuEditor,
  cambio: cambioEditor,
};
