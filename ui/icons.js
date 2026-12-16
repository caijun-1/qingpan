/* Small, scalable line icons and the four illustrated tool shortcuts. */
const glyphs = {
  overview: '<rect x="3" y="3" width="7" height="7" rx="1.8"/><rect x="14" y="3" width="7" height="7" rx="1.8"/><rect x="3" y="14" width="7" height="7" rx="1.8"/><rect x="14" y="14" width="7" height="7" rx="1.8"/>',
  all: 'M4.5 8V5.5a1 1 0 0 1 1-1H8m8 0h2.5a1 1 0 0 1 1 1V8m0 8v2.5a1 1 0 0 1-1 1H16m-8 0H5.5a1 1 0 0 1-1-1V16M3 12h18',
  ai: '<rect x="3.5" y="6.5" width="17" height="13.5" rx="4"/><path d="M12 6V3m-1.2 0h2.4M8.5 12v2m7-2v2M1.5 12v3m21-3v3"/>',
  dev: '<rect x="2.5" y="4" width="19" height="16" rx="3"/><path d="m7 9 3 3-3 3m6 0h4"/>',
  project: 'M3 9V6q0-2 2-2h4l2.5 3H19q2 0 2 2v9q0 2-2 2H5q-2 0-2-2V9h18m-12 5-1.8 1.5L9 17m6-3 1.8 1.5L15 17',
  large: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5m3-18 5 5v2m-5-7v5h5"/><circle cx="15.5" cy="15.5" r="3.8"/><path d="m18.5 18.5 3 3"/>',
  duplicates: '<rect x="8.5" y="8.5" width="12.5" height="12.5" rx="2.5"/><path d="M15.5 5.5A2.5 2.5 0 0 0 13 3H5.5A2.5 2.5 0 0 0 3 5.5V13a2.5 2.5 0 0 0 2.5 2.5"/>',
  history: 'M3 5v5h5M3.5 9A9 9 0 1 1 4 16m8-9v5l3.3 2',
  settings: '<circle cx="12" cy="12" r="3.1"/><path d="m9 4 .55-1.4a1 1 0 0 1 1-.6h2.9a1 1 0 0 1 1 .6L15 4l1.7 1 1.65-.2a1 1 0 0 1 1 .5l1.55 2.8a1 1 0 0 1-.1 1.1L20 10.5v3l.8 1.3a1 1 0 0 1 .1 1.1l-1.55 2.8a1 1 0 0 1-1 .5L16.7 19 15 20l-.55 1.4a1 1 0 0 1-1 .6h-2.9a1 1 0 0 1-1-.6L9 20l-1.7-1-1.65.2a1 1 0 0 1-1-.5L3.1 15.9a1 1 0 0 1 .1-1.1l.8-1.3v-3l-.8-1.3a1 1 0 0 1-.1-1.1l1.55-2.8a1 1 0 0 1 1-.5L7.3 5Z"/>',
  shield: 'M12 2.7 20 6v5c0 5.2-3.3 8.4-8 10.5C7.3 19.4 4 16.2 4 11V6zM8.5 12l2.3 2.3 4.9-5',
  lock: '<rect x="4.5" y="10" width="15" height="11" rx="2.5"/><path d="M7.5 10V7a4.5 4.5 0 0 1 9 0v3M12 14v3"/>',
  refresh: 'M20 4v5h-5m-11 11v-5h5M4 9a8.5 8.5 0 0 1 15.7-.5M20 15a8.5 8.5 0 0 1-15.7.5',
  folder: 'M3 9V6q0-2 2-2h4l2.5 3H19q2 0 2 2v9q0 2-2 2H5q-2 0-2-2V9h18',
  file: 'M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V8l-5-5v5h5M8 12h7m-7 4h5',
  trash: 'M3 6h18M6 6l1 13q.2 2 2 2h6q1.8 0 2-2l1-13M9 6V4q0-1 1-1h4q1 0 1 1v2m-5 4v7m4-7v7',
  warn: '<path d="m10.42 4.7-8 13.6A1.8 1.8 0 0 0 4 21h16a1.8 1.8 0 0 0 1.58-2.7l-8-13.6a1.83 1.83 0 0 0-3.16 0ZM12 9v4.5m0 3.2v.1"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.2"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: 'M20.6 14A9 9 0 0 1 10 3.4 9 9 0 1 0 20.6 14Z',
  min: 'M4 12h16', max: '<rect x="4.5" y="4.5" width="15" height="15" rx="1"/>',
  restore: '<rect x="4" y="8" width="12" height="12" rx="1"/><path d="M8 5V4h12v12h-1"/>',
  close: 'm5 5 14 14M19 5 5 19', right: 'm9 5 7 7-7 7', left: 'm15 5-7 7 7 7',
  arrow: 'M4 12h16m-6-6 6 6-6 6', add: 'M12 4v16M4 12h16', check: 'm4.5 12.5 5 5 10-11',
  down: 'm6 9 6 6 6-6', back: 'M20 12H4l6-6m-6 6 6 6',
  disk: '<path d="M2.5 14 5 6q.5-1.5 2-1.5h10q1.5 0 2 1.5l2.5 8"/><rect x="2.5" y="12" width="19" height="7.5" rx="2.5"/><path d="M6 16h.1m3 0h.1"/>',
  search: '<circle cx="10.5" cy="10.5" r="7.3"/><path d="m16.2 16.2 5 5"/>',
  sparkle: 'M10 2.5c.8 5.6 2 7 7.5 8-5.5 1-6.7 2.5-7.5 8-1-5.5-2-7-7.5-8 5.5-1 6.5-2.4 7.5-8ZM19 15v6m-3-3h6',
  globe: '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
  app: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M3 9h18M7 6.5h.2"/>',
  layers: 'm2 8 10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5',
  timer: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  empty: 'm3 7 9-4.5L21 7v10l-9 4.5L3 17ZM3 7l9 4.5L21 7m-9 4.5v10M8 5l9 4.5',
};
function icon(name, size = 18) {
  const g = glyphs[name] || glyphs.folder;
  return '<svg class="ico" aria-hidden="true" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">'+
    (g.startsWith('<') ? g : '<path d="'+g+'"/>')+'</svg>';
}

function art(name) {
  const colors = {ai:['#ba9dff','#7354ec'],dev:['#56e0ce','#08a093'],large:['#65c1ff','#2870f8'],duplicates:['#ffca69','#ff8933']};
  const [a, b] = colors[name];
  const paint = 'url(#p-'+name+')';
  const shape = {
    ai: '<path d="M28 8v9" stroke="'+b+'" stroke-width="3"/><circle cx="28" cy="8" r="3.8" fill="'+a+'"/><rect x="3" y="25" width="50" height="15" rx="6" fill="'+b+'"/><rect x="8" y="14" width="40" height="34" rx="12" fill="'+paint+'"/><rect x="13" y="20" width="30" height="21" rx="8" fill="#fff"/><path d="M22 28v5m12-5v5" stroke="'+b+'" stroke-width="4" stroke-linecap="round"/><path fill="'+a+'" d="m46 2 1.8 4.9L53 9l-5.2 1.8L46 16l-2-5-5-2 5-2Z"/>',
    dev: '<rect x="4" y="7" width="46" height="36" rx="8" fill="'+a+'" transform="rotate(-9 27 25)"/><rect x="6" y="13" width="46" height="35" rx="8" fill="'+paint+'"/><path d="m19 25-6 6 6 6m19-12 6 6-6 6m-7-15-5 18" fill="none" stroke="white" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>',
    large: '<path fill="'+b+'" d="M4 16q0-7 7-7h12l6 6h15q6 0 6 6v19q0 6-6 6H10q-6 0-6-6Z"/><rect x="10" y="16" width="34" height="19" rx="3" fill="#fff"/><path fill="'+paint+'" d="M6 28q1-6 7-6h35q6 0 5 6l-2 13q-1 6-7 6H10q-7 0-6-7Z"/><path d="M34 40h9" stroke="white" stroke-width="3" stroke-linecap="round"/>',
    duplicates: '<rect x="8" y="5" width="32" height="39" rx="6" fill="'+a+'" transform="rotate(-12 24 25)"/><rect x="15" y="10" width="32" height="39" rx="7" fill="#fff" opacity=".8"/><rect x="18" y="13" width="32" height="39" rx="6" fill="'+paint+'"/><path d="M26 25h16m-16 7h16m-16 7h9" stroke="#fff" stroke-width="3" stroke-linecap="round"/>',
  }[name];
  return '<svg viewBox="0 0 56 56" class="art" aria-hidden="true"><defs><linearGradient id="p-'+name+'" x1=".25" x2=".8" y2="1"><stop stop-color="'+a+'"/><stop offset="1" stop-color="'+b+'"/></linearGradient></defs>'+shape+'</svg>';
}

function diskArt(i, system) {
  return '<svg class="disk-art" viewBox="0 0 52 44" aria-hidden="true"><defs><linearGradient id="metal'+i+'" x2=".2" y2="1"><stop stop-color="#f4f7fc"/><stop offset="1" stop-color="#c3d0e2"/></linearGradient></defs><rect x="3" y="24" width="46" height="15" rx="5" fill="#8798b4"/><path d="m3 28 5-18q1-4 6-4h24q5 0 6 4l5 18Z" fill="url(#metal'+i+')" stroke="#bfcee2"/><rect x="3" y="26" width="46" height="11" rx="4" fill="#a8b8ce"/><path d="M10 31.5h15" stroke="#697f9f" stroke-linecap="round" stroke-width="2.6"/><circle cx="41.5" cy="31.5" r="2" fill="#b0ffdb"/>'+
    (system?'<path d="M19 12h6v5h-7Zm7.5 0h6l1 5h-7Zm-8.8 6.3H25v5h-8.4Zm8.8 0h7.3l1.2 5h-8.5Z" fill="#347cf6"/>':'')+'</svg>';
}
