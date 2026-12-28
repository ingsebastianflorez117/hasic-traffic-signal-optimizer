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

MODOS.complejo = {
  clave: 'hasic.v2.documento',
  paneles: PANELES_EDITOR,
  paginas: PAGINAS_EDITOR,
  leer: ruta => ruta[2] === 'parameters' ? est.parametros[ruta[3]] : ruta.reduce((o, k) => o?.[k], est.inter),
  firma: () => [est.acceso, est.accesos, est.faltan, est.giros[est.acceso], est.carril, est.isla,
    est.demanda.map(f => f.slice(1)), accesoActual().lanes.map(c => [c.direction, c.type]),
    cruce().islands.map(x => [x.id, x.vertices.length])],
  valores: valoresEditor,
  resumen: r => [['Cruces X', r.cruces], ['Convergencias M', r.convergencias]],
  nombre: () => est.inter.project.name,
  longitudCebra: () => rutaAcceso('crosswalk', 'length_m'),
  ayuda: 'Clic en un carril o una isla para elegirlos. Arrastre los controles azules: cambian el JSON y el dibujo se rehace. Clic derecho, o toque sostenido, para carriles, accesos e islas.',
  elegir: elegirEnPlano,
  menu: menuEditor,
  cambio: cambioEditor,
};
