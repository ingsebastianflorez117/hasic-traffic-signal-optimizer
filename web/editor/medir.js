'use strict';
// Regla del editor. Vive solo en la página: no escribe en el JSON ni pide cálculos.
const mediciones = [];  // {puntos: [[x, y], ...]} o {nombre}, que sigue a su elemento
const herramienta = {
  actual: null, cursor: null,
  clic(x, y) {
    const p = ajustarPunto(x, y);
    if (!this.actual) mediciones.push(this.actual = {puntos: [p]});
    else {
      const u = this.actual.puntos.at(-1);
      if (u[0] !== p[0] || u[1] !== p[1]) this.actual.puntos.push(p);
      if (this.actual.puntos.length > 1 && !$('regla-cadena').checked) this.actual = null;
    }
    this.mover(x, y);
  },
  mover(x, y) { this.cursor = ajustarPunto(x, y); pintarPlano(); decirMedida(); },
  terminar() {
    if (this.actual?.puntos.length < 2) mediciones.splice(mediciones.indexOf(this.actual), 1);
    this.actual = null;
  },
  escapar() { if (this.actual) { this.terminar(); pintarPlano(); decirMedida(); } else this.cerrar(); },
  cerrar() {
    this.terminar();
    mediciones.length = 0;
    this.cursor = regla = null;
    $('regla').hidden = true;
    $('b-medir').setAttribute('aria-pressed', 'false');
    plano.classList.remove('midiendo');
    if (est) pintarPlano();
  },
  dibujo() {
    const k = escala(), px = n => n / k, partes = [], textos = [], cajas = [];
    for (const m of mediciones) {
      const pts = m === this.actual && this.cursor ? [...m.puntos, this.cursor] : puntosDe(m);
      pts.forEach(([x, y], i) => {
        if (i) { partes.push(tramo(pts[i - 1], [x, y], px)); textos.push(etiqueta(pts[i - 1], [x, y], px, cajas)); }
        partes.push(`<circle cx="${x}" cy="${y}" r="${px(4)}" fill="#fff" stroke="#7a1fa2" stroke-width="${px(2)}"/>`);
      });
    }
    if (this.cursor) partes.push(`<circle cx="${this.cursor[0]}" cy="${this.cursor[1]}" r="${px(6)}" fill="none" stroke="#7a1fa2" stroke-width="${px(2)}"/>`);
    return `<g id="mediciones">${partes.join('')}${textos.join('')}</g>`;
  },
};
// Un elemento que ya no existe deja de dibujarse.
const puntosDe = m => m.puntos ?? est.medidas.find(x => x[1] === m.nombre)?.slice(2) ?? [];
const distancia = (p, q) => ({d: Math.hypot(q[0] - p[0], q[1] - p[1]), dx: q[0] - p[0], dy: p[1] - q[1]});
const decir = ({d, dx, dy}) => `${d.toFixed(2)} m, Δx ${dx.toFixed(2)}, Δy ${dy.toFixed(2)}`;

function tramo(p, q, px) {
  if (!distancia(p, q).d) return '';
  return `<line x1="${p[0]}" y1="${p[1]}" x2="${q[0]}" y2="${q[1]}" stroke="#fff" stroke-width="${px(5)}"/>
    <line x1="${p[0]}" y1="${p[1]}" x2="${q[0]}" y2="${q[1]}" stroke="#7a1fa2" stroke-width="${px(2.5)}"/>`;
}
// Al lado de su línea y sin tapar las demás etiquetas: prueba posiciones cada vez más lejos.
function etiqueta(p, q, px, cajas) {
  const m = distancia(p, q), w = px(125), h = px(38);
  if (!m.d) return '';
  let nx = (p[1] - q[1]) / m.d, ny = (q[0] - p[0]) / m.d;
  if (ny > 1e-9 || (Math.abs(ny) < 1e-9 && nx < 0)) { nx = -nx; ny = -ny; }
  const mx = (p[0] + q[0]) / 2, my = (p[1] + q[1]) / 2, base = Math.abs(nx) * w / 2 + Math.abs(ny) * h / 2 + px(6);
  let x, y;
  for (let i = 0; i < 24; i++) {
    const d = (i % 2 ? -1 : 1) * (base + px(14) * (i >> 1));
    x = mx + nx * d; y = my + ny * d;
    if (!cajas.some(c => Math.abs(c[0] - x) < w && Math.abs(c[1] - y) < h)) break;
  }
  cajas.push([x, y]);
  const fila = (t, dy, n) => `<text x="${x}" y="${y + px(dy)}" font-size="${px(n)}" fill="#4a0072" stroke="#fff" stroke-width="${px(4)}" stroke-linejoin="round" paint-order="stroke" font-weight="800">${t}</text>`;
  return fila(`${m.d.toFixed(2)} m`, -7, 15) + fila(`Δx ${m.dx.toFixed(2)}  Δy ${m.dy.toFixed(2)}`, 9, 11);
}

// Punto que toma la regla: primero un vértice o un centro, luego un borde y, si no hay, la cuadrícula.
function ajustarPunto(x, y) {
  if ($('regla-iman').checked) {
    const cerca = 10 / escala(), d = p => Math.hypot(p[0] - x, p[1] - y);
    const mejor = lista => lista.reduce((a, b) => (d(b) < d(a) ? b : a), [Infinity, Infinity]);
    const formas = est.formas.filter(f => f[0] === 'p' || f[0] === 'l');
    const g = cruce().roundabout;
    const fijos = [...(g ? [[0, 0]] : []), ...est.medidas.flatMap(m => m.slice(2)),
      ...est.formas.filter(f => f[0] === 's').map(f => [f[1], f[2]]), ...cruce().islands.length ? est.controles.filter(c => c.tipo === 'isla').map(c => [c.x, c.y]) : []];
    let p = mejor(fijos);
    if (d(p) > cerca) p = mejor(formas.flatMap(f => (f[1].length <= 8 ? f[1] : [])));
    if (d(p) > cerca) {
      const bordes = formas.flatMap(f => f[1].slice(f[0] === 'p' ? 0 : 1).map((b, i) => {
        const a = f[1][f[0] === 'p' ? (i + 1) % f[1].length : i], ux = b[0] - a[0], uy = b[1] - a[1];
        const t = Math.min(1, Math.max(0, ((x - a[0]) * ux + (y - a[1]) * uy) / (ux * ux + uy * uy || 1)));
        return [a[0] + t * ux, a[1] + t * uy];
      }));
      if (g) {  // los círculos se dibujan con segmentos; la regla usa su radio exacto
        const r = Math.hypot(x, y) || 1, radios = [g.central_island_radius_m];
        g.ring_lanes.forEach(c => radios.push(radios.at(-1) + c.width_m));
        for (const q of radios) if (Math.abs(q - r) <= cerca) return [x * q / r, y * q / r].map(v => +v.toFixed(3));
      }
      p = mejor(bordes);
    }
    if (d(p) <= cerca) return p.map(v => +v.toFixed(3));
  }
  const paso = +$('regla-paso').value;
  return [x, y].map(v => +(paso ? Math.round(v / paso) * paso : v).toFixed(3));
}

function decirMedida() {
  const h = herramienta, m = h.actual ?? mediciones.at(-1);
  const pts = m ? (m === h.actual && h.cursor ? [...m.puntos, h.cursor] : puntosDe(m)) : [];
  if (pts.length < 2) { $('regla-dato').textContent = m ? 'Clic en el segundo punto.' : 'Clic en el primer punto.'; return; }
  const total = pts.slice(1).reduce((s, p, i) => s + distancia(pts[i], p).d, 0);
  $('regla-dato').textContent = `${m.nombre ? `${m.nombre}: ` : ''}${decir(distancia(...pts.slice(-2)))}${pts.length > 2 ? `. Total: ${total.toFixed(2)} m` : ''}`;
}
function llenarMedidas() {
  const grupos = new Map();
  for (const [g, n] of est.medidas) grupos.set(g, [...(grupos.get(g) ?? []), n]);
  $('regla-rapida').innerHTML = '<option value="">Medir un elemento…</option>' + [...grupos].map(([g, l]) =>
    `<optgroup label="${esc(g)}">${l.map(n => `<option>${esc(n)}</option>`).join('')}</optgroup>`).join('');
}
$('b-medir').onclick = () => {
  if (regla) { herramienta.cerrar(); return; }
  regla = herramienta;
  $('regla').hidden = false;
  $('b-medir').setAttribute('aria-pressed', 'true');
  plano.classList.add('midiendo');
  plano.style.cursor = '';
  llenarMedidas();
  decirMedida();
};
$('regla-rapida').onfocus = llenarMedidas;
$('regla-rapida').onchange = e => {
  if (!e.target.value) return;
  herramienta.terminar();
  mediciones.push({nombre: e.target.value});
  e.target.value = '';
  pintarPlano();
  decirMedida();
};
$('regla-cadena').onchange = () => { herramienta.terminar(); pintarPlano(); decirMedida(); };
$('regla-limpiar').onclick = () => { herramienta.actual = null; mediciones.length = 0; pintarPlano(); decirMedida(); };
