/* La planta: pestañas internas */
function activarPestana(id) {
  $$('.pestana').forEach(b => { const on = b.dataset.p === id; b.classList.toggle('activa', on); b.setAttribute('aria-selected', on); });
  $$('.panel-pest').forEach(p => p.hidden = p.id !== 'p-' + id);
  history.replaceState(null, '', '#' + id);
}
$$('.pestana').forEach(b => b.onclick = () => activarPestana(b.dataset.p));
activarPestana(['ejes', 'arquitectura', 'hardware', 'tarjeta', 'avance'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'ejes');

/* Esquema del brazo: articulaciones (centro) y etiquetas (posición de la llamada) */
const ARTIC = [
  { c: [170, 254], t: [66, 254] },  { c: [170, 208], t: [66, 196] },  { c: [252, 106], t: [196, 40] },
  { c: [331, 152], t: [398, 112] }, { c: [338, 174], t: [398, 160] }, { c: [341, 203], t: [398, 214] },
];
$('#esquemaPuntos').innerHTML = ARTIC.map(({ c: [x, y], t: [tx, ty] }, i) => `
  <g class="eje-pt" data-eje="${i + 1}" tabindex="0" role="button" aria-label="J${i + 1}: ${EJES[i].nombre}">
    <path class="guia" d="M${x} ${y} L${tx + (tx < x ? 20 : -20)} ${ty}"/>
    <circle class="cubo" cx="${x}" cy="${y}" r="9"/><circle class="eje-c" cx="${x}" cy="${y}" r="3"/>
    <g transform="translate(${tx} ${ty})"><rect x="-20" y="-11" width="40" height="22" rx="6"/><text>J${i + 1}</text></g>
  </g>`).join('');
$('#listaEjes').innerHTML = EJES.map(e => `<button role="tab" data-eje="${e.n}"><b>J${e.n}</b><span>${e.nombre}<small>${e.rango}</small></span></button>`).join('');

function elegirEje(n) {
  const e = EJES[n - 1];
  $$('[data-eje]').forEach(x => x.classList.toggle('sel', +x.dataset.eje === n));
  $$('[data-mov]').forEach(x => x.classList.toggle('visible', +x.dataset.mov === n));
  $$('#listaEjes [data-eje]').forEach(x => x.setAttribute('aria-selected', +x.dataset.eje === n));
  const filas = [
    ['Rango de giro', e.rango], ['Lazo ISA', `<code>Lazo ${e.lazo}</code>`],
    ['Driver', `${e.driver} · <code>${e.tagDriver}</code>`], ['Motor', e.motor], ['Transmisión', e.trans],
    ['Sensor de referencia', `<code>${e.sensor}</code>`], ['Pin del PIC', `<code>${e.pin}</code>`],
    ['Pulsadores manuales', e.mando], ['Señal de mando', 'STEP / DIR por el PIC16F1946'],
    ['Realimentación', e.n === 1 ? 'Encoder ZT-101 (sin cablear)' : 'Sólo sensor de referencia'],
  ];
  $('#detalleEje').innerHTML = `
    <header><span class="num-eje">J${e.n}</span><div><small class="sobre">Articulación ${e.n} de 6 · Lazo ${e.lazo}</small><h2>${e.nombre}</h2><p>${e.mov}</p></div>
      <span class="etiqueta etiqueta--aviso">Lazo abierto</span></header>
    <div class="datos">${filas.map(([k, v]) => `<div class="dato"><small>${k}</small><span>${v}</span></div>`).join('')}</div>
    <div class="nota nota--info">${icono('rayo', 18)}<div><b>Observación</b><br>${e.nota}</div></div>`;
}
$$('[data-eje]').forEach(x => {
  x.addEventListener('click', () => elegirEje(+x.dataset.eje));
  x.addEventListener('keydown', ev => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); elegirEje(+x.dataset.eje); } });
});
elegirEje(1);

/* Fotos ampliables con el visor */
$$('.foto-tarjeta img').forEach(img => img.onclick = () => {
  const r = img.dataset.ruta; if (r) abrirVisor(r);
});
indiceListo.then(() => {
  const foto = TODOS.find(a => a.seccion === 'FOTOS' && /tarjeta|pic|placa/i.test(a.nombre));
  if (foto) $('#imgTarjeta').dataset.ruta = foto.ruta;
  const pin = TODOS.find(a => a.seccion === 'PINAJE PIC16F1946' && a.ext === 'pdf');
  if (pin) $('#verPinaje').innerHTML = `<a class="boton boton--primario boton--chico" href="${urlVer(pin.ruta)}" data-ver="${escapar(pin.ruta)}">${icono('ojo', 16)} Ver el pinaje completo (PDF)</a>`;
}).catch(() => {});
