/* Galería: fotos y videos de la planta */
let filtroGal = 'Todas';
const grupoGal = a => a.seccion === 'DOCUMENTACION ANTERIOR' ? `Semestre ${a.ruta.split('/')[1]}` : `Gestión ${SITIO.version}`;
function pintarGal(lista) {
  const vis = lista.filter(a => filtroGal === 'Todas' || grupoGal(a) === filtroGal);
  const grupos = {};
  for (const a of vis) (grupos[grupoGal(a)] ||= []).push(a);
  const actual = `Gestión ${SITIO.version}`;
  const orden = [actual, ...Object.keys(grupos).filter(g => g !== actual).sort().reverse()].filter(g => grupos[g]);
  $('#galeria').innerHTML = orden.map(g => `
    <div class="titulo-seccion"><div><h2>${escapar(g)}</h2><p>${grupos[g].length} elemento${grupos[g].length === 1 ? '' : 's'}</p></div></div>
    <div class="galeria" data-grupo>${grupos[g].map(a => `
      <a class="foto-gal" href="${urlVer(a.ruta)}" data-ver="${escapar(a.ruta)}" title="${escapar(a.nombre)}">
        ${a.tipo === 'video' ? `<img alt="" src="img/brazo.jpg" style="filter:grayscale(1) brightness(.6)">` : `<img loading="lazy" src="${urlRaw(a.ruta)}" alt="${escapar(a.nombre)}">`}
        <span>${a.tipo === 'video' ? '▶ ' : ''}${escapar(a.nombre.replace(/\.[^.]+$/, ''))}</span></a>`).join('')}</div>`).join('')
    || '<p class="vacio">Todavía no hay fotos. Súbelas a la carpeta <code>FOTOS/</code> del repositorio.</p>';
}
indiceListo.then(() => {
  const lista = TODOS.filter(a => (a.tipo === 'img' || a.tipo === 'video') && !a.compilacion);
  const grupos = ['Todas', ...new Set(lista.map(grupoGal))];
  const pild = () => $('#pildorasGal').innerHTML = grupos.map(g => `<button class="pildora ${g === filtroGal ? 'activa' : ''}" data-g="${escapar(g)}">${escapar(g)}</button>`).join('');
  pild();
  $('#pildorasGal').onclick = ev => { const b = ev.target.closest('[data-g]'); if (!b) return; filtroGal = b.dataset.g; pild(); pintarGal(lista); };
  pintarGal(lista);
}).catch(() => { $('#galeria').innerHTML = '<p class="vacio">No se pudo cargar el índice de archivos.</p>'; });
