const ICONS = {
  overview: '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/>',
  microphone: '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><path d="M12 19v3"/>',
  planet: '<circle cx="12" cy="12" r="5"/><ellipse cx="12" cy="12" rx="10" ry="3.5" transform="rotate(-22 12 12)"/>',
  'user-circle': '<circle cx="12" cy="10" r="4"/><path d="M20 19a8 8 0 0 0-16 0"/>',
  settings: '<path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/><circle cx="12" cy="12" r="4"/>',
  messages: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  list: '<path d="M4 6h16M4 12h16M4 18h10"/>',
  'info-circle': '<circle cx="12" cy="12" r="9"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  adjustments: '<path d="M4 10h16"/><path d="M4 14h16"/><path d="M9 4v16"/><path d="M15 4v16"/>',
  scissors: '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M20 4L8.12 15.88"/><path d="M14.47 14.48L20 20"/><path d="M8.12 8.12L12 12"/>',
  sparkles: '<path d="M12 2l1.1 3.3L16 6l-2.9.7L12 10l-1.1-3.3L8 6l2.9-.7z"/><path d="M18 12l.6 1.8 1.8.6-1.8.6-.6 1.8-.6-1.8-1.8-.6 1.8-.6z"/><path d="M7 16l.4 1.2 1.2.4-1.2.4L7 19.2l-.4-1.2-1.2-.4 1.2-.4z"/>',
  copy: '<rect x="9" y="9" width="13" height="13"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  tool: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
  palette: '<circle cx="12" cy="12" r="9"/><circle cx="9" cy="10" r="1" fill="currentColor"/><circle cx="15" cy="10" r="1" fill="currentColor"/><circle cx="12" cy="15" r="1" fill="currentColor"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
  sun: '<circle cx="12" cy="12" r="5"/><path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"/>',
  moon: '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>',
  'alert-circle': '<circle cx="12" cy="12" r="10"/><path d="M12 8v4"/><path d="M12 16h.01"/>',
  'circle-check': '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><path d="M22 4L12 14.01l-3-3"/>',
  refresh: '<path d="M23 4v6h-6"/><path d="M1 20v-6h6"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10"/><path d="M20.49 15a9 9 0 0 1-14.85 3.36L1 14"/>',
  edit: '<path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.12 2.12 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/>',
  reset: '<path d="M1 4v6h6"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/>',
  trash: '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  save: '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><path d="M17 21v-8H7v8"/><path d="M7 3v5h8"/>',
  x: '<path d="M18 6L6 18"/><path d="M6 6l12 12"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M17 8l-5-5-5 5"/><path d="M12 3v12"/>',
  search: '<circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/>',
  github: '<path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22"/>',
  plus: '<path d="M12 5v14M5 12h14"/>'
};

export function icon(name, cls = '') {
  const svg = ICONS[name] || '';
  return `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" class="icon ${cls}">${svg}</svg>`;
}

const PLANET_PALETTES = [
  { c0: '#e0f2fe', c1: '#38bdf8', c2: '#1e3a8a', ring: '#5ce1e6' },
  { c0: '#d1fae5', c1: '#10b981', c2: '#064e3b', ring: '#34d399' },
  { c0: '#e0e7ff', c1: '#818cf8', c2: '#312e81', ring: '#38bdf8' },
  { c0: '#f1f5f9', c1: '#64748b', c2: '#0f172a', ring: '#94a3b8' },
  { c0: '#fef3c7', c1: '#f59e0b', c2: '#78350f', ring: '#fbbf24' },
  { c0: '#cffafe', c1: '#06b6d4', c2: '#164e63', ring: '#5ce1e6' }
];

function hashSeed(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h);
}

export function planetSvg(profile, uniquePrefix = 'pl') {
  const seed = hashSeed(String((profile && (profile.id || profile.name)) || 'planet'));
  const modes = Array.isArray(profile && profile.modes) ? profile.modes : [];
  let paletteIdx = seed % PLANET_PALETTES.length;
  if (modes.includes('clone') && !modes.includes('default')) paletteIdx = 1;
  else if (modes.includes('sing') && !modes.includes('default')) paletteIdx = 2;
  else if (modes.includes('design') && !modes.includes('default') && !modes.includes('clone')) paletteIdx = 3;

  const pal = PLANET_PALETTES[paletteIdx];
  const gid = `${uniquePrefix}_${seed.toString(36)}`;
  const hasRing = seed % 3 !== 2;
  const tilt = seed % 2 === 0 ? -20 : 16;
  const hasMoon = !hasRing || seed % 4 === 0;

  return `<svg class="p-planet-svg" viewBox="0 0 56 48" aria-hidden="true">
    <defs>
      <radialGradient id="${gid}" cx="32%" cy="28%" r="72%">
        <stop offset="0%" stop-color="${pal.c0}"/>
        <stop offset="45%" stop-color="${pal.c1}"/>
        <stop offset="92%" stop-color="${pal.c2}"/>
      </radialGradient>
    </defs>
    ${hasRing ? `<ellipse cx="28" cy="24" rx="23" ry="6.2" transform="rotate(${tilt} 28 24)" stroke="${pal.ring}" stroke-opacity="0.58" stroke-width="1.6" fill="none"/>` : ''}
    <circle cx="28" cy="24" r="12.2" fill="url(#${gid})"/>
    ${hasMoon ? `<circle cx="43" cy="${tilt < 0 ? 33 : 15}" r="2.2" fill="${pal.ring}"/>` : ''}
  </svg>`;
}
