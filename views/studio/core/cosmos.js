const GLYPHS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#/%*ΔΩ';
const TITLE_TEXT = 'MIMO TTS VOICE STUDIO';
const SUB_TEXT = 'ORBITAL ACOUSTIC TELEMETRY // LINK SYNC';

const STAGES = [
  [0.0, 'STAGE 01 // IGNITING STARFIELD'],
  [0.35, 'STAGE 02 // MAPPING GALACTIC ORBITS'],
  [0.70, 'STAGE 03 // LOADING VOICE PLANETS'],
  [0.95, 'STAGE 04 // DEPLOYING COMMAND DECK']
];

function renderCipher(el, target, progress) {
  if (!el) return;
  if (progress >= 1) {
    el.textContent = target;
    return;
  }
  const locked = Math.floor(progress * target.length);
  let html = '';
  for (let i = 0; i < target.length; i++) {
    const ch = target[i];
    if (ch === ' ') {
      html += ' ';
      continue;
    }
    if (i < locked) {
      html += ch;
    } else {
      html += `<span class="noise">${GLYPHS[(Math.random() * GLYPHS.length) | 0]}</span>`;
    }
  }
  el.innerHTML = html;
}

export function createCosmosController() {
  const starCanvas = document.getElementById('starfield');
  const sctx = starCanvas ? starCanvas.getContext('2d') : null;
  const orbA = document.getElementById('orb-a');
  const orbB = document.getElementById('orb-b');
  const planetFar = document.getElementById('planet-far');
  const bootHud = document.getElementById('boot-hud');
  const bootPct = document.getElementById('boot-pct');
  const bootStageLabel = document.getElementById('boot-stage-label');
  const progressFill = document.getElementById('progress-fill');
  const cipherMain = document.getElementById('cipher-main');
  const cipherSub = document.getElementById('cipher-sub');
  const stageTicks = Array.from(document.querySelectorAll('#stage-ticks span'));

  const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const lenA = 2 * Math.PI * 480;
  const lenB = 2 * Math.PI * 320;
  if (orbA) orbA.style.strokeDasharray = `${lenA}`;
  if (orbB) orbB.style.strokeDasharray = `${lenB}`;

  let sw = 0;
  let sh = 0;
  let currentP = 0;
  let targetP = 0.08;
  let booted = false;
  let starRaf = 0;
  let bootRaf = 0;
  let cachedStarRgb = '198, 232, 255';
  let warpBoost = 0;
  let warpDir = 1;

  const stars = Array.from({ length: 78 }, (_, i) => ({
    x: ((i * 73 + 17) % 997) / 997,
    y: ((i * 191 + 43) % 991) / 991,
    r: 0.55 + (i % 3) * 0.45,
    threshold: (i / 78) * 0.85,
    vx: (((i * 29) % 11) - 5) * 0.000012,
    vy: (((i * 37) % 11) - 5) * 0.000012,
    baseA: 0.25 + (i % 5) * 0.14
  }));

  function refreshStarColor() {
    const val = getComputedStyle(document.documentElement).getPropertyValue('--star-rgb').trim();
    if (val) cachedStarRgb = val;
  }

  function resizeStars() {
    if (!starCanvas) return;
    sw = starCanvas.width = window.innerWidth;
    sh = starCanvas.height = window.innerHeight;
  }

  function drawStars() {
    if (!sctx) return;
    sctx.clearRect(0, 0, sw, sh);
    if (warpBoost > 0.004) {
      warpBoost *= 0.88;
    } else {
      warpBoost = 0;
    }
    const boostDx = warpBoost * -0.0038 * warpDir;
    for (const s of stars) {
      if (!reducedMotion) {
        s.x = (s.x + s.vx + boostDx * (0.45 + s.r * 0.55) + 1) % 1;
        s.y = (s.y + s.vy + 1) % 1;
      }
      const vis = Math.max(0, Math.min(1, (currentP - s.threshold) / 0.25));
      if (vis <= 0.02) continue;
      const sx = s.x * sw;
      const sy = s.y * sh;
      if (!reducedMotion && warpBoost > 0.06) {
        const streakLen = Math.min(26, warpBoost * (8 + s.r * 9));
        const alpha = Math.min(0.85, s.baseA * vis * (0.65 + warpBoost * 0.55));
        sctx.strokeStyle = `rgba(${cachedStarRgb}, ${alpha.toFixed(3)})`;
        sctx.lineWidth = s.r * 1.15;
        sctx.beginPath();
        sctx.moveTo(sx, sy);
        sctx.lineTo(sx - streakLen * warpDir, sy);
        sctx.stroke();
      } else {
        sctx.fillStyle = `rgba(${cachedStarRgb}, ${(s.baseA * vis).toFixed(3)})`;
        sctx.beginPath();
        sctx.arc(sx, sy, s.r, 0, Math.PI * 2);
        sctx.fill();
      }
    }
    if (!reducedMotion) {
      starRaf = requestAnimationFrame(drawStars);
    }
  }

  function applyProgress(p) {
    currentP = Math.max(0, Math.min(1, p));
    document.documentElement.style.setProperty('--p', currentP.toFixed(4));

    if (orbA) {
      const drawA = Math.max(0, Math.min(1, (currentP - 0.12) / 0.72));
      orbA.style.strokeDashoffset = `${lenA * (1 - drawA)}`;
    }
    if (orbB) {
      const drawB = Math.max(0, Math.min(1, (currentP - 0.28) / 0.65));
      orbB.style.strokeDashoffset = `${lenB * (1 - drawB)}`;
    }
    if (planetFar) {
      const op = Math.max(0, Math.min(0.78, (currentP - 0.52) / 0.4));
      planetFar.setAttribute('opacity', op.toFixed(2));
    }

    if (bootPct) bootPct.textContent = String(Math.round(currentP * 100)).padStart(2, '0') + '%';
    if (progressFill) progressFill.style.width = (currentP * 100).toFixed(1) + '%';

    if (bootStageLabel) {
      let label = STAGES[0][1];
      for (const [at, txt] of STAGES) {
        if (currentP >= at) label = txt;
      }
      bootStageLabel.textContent = label;
    }

    for (const sp of stageTicks) {
      const at = parseFloat(sp.dataset.at || '0');
      sp.classList.toggle('lit', currentP >= at);
    }

    renderCipher(cipherMain, TITLE_TEXT, Math.min(1, currentP / 0.85));
    renderCipher(cipherSub, SUB_TEXT, Math.min(1, Math.max(0, (currentP - 0.12) / 0.82)));
    if (reducedMotion) drawStars();
  }

  resizeStars();
  refreshStarColor();
  window.addEventListener('resize', resizeStars);

  const themeObserver = new MutationObserver(() => {
    refreshStarColor();
    if (reducedMotion) drawStars();
  });
  themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

  function onWarpEvent(ev) {
    if (reducedMotion || !booted) return;
    const dir = ev && ev.detail && Number(ev.detail.dir) < 0 ? -1 : 1;
    warpDir = dir;
    warpBoost = 1;
  }
  window.addEventListener('studio:warp', onWarpEvent);

  const startedAt = performance.now();
  const minDurationMs = reducedMotion ? 80 : 1150;
  let lastCipherTick = 0;

  function tickBoot(now) {
    if (booted) return;
    const elapsed = now - startedAt;
    const minCap = Math.min(1, elapsed / minDurationMs);
    const desired = Math.min(targetP, targetP >= 1 ? minCap : Math.max(0.12, targetP));
    const next = currentP + (desired - currentP) * 0.14;

    if (now - lastCipherTick > 36 || next >= 0.995) {
      lastCipherTick = now;
      applyProgress(next);
    }

    if (targetP >= 1 && minCap >= 1 && currentP >= 0.985) {
      booted = true;
      applyProgress(1);
      if (cipherMain) cipherMain.textContent = TITLE_TEXT;
      if (cipherSub) cipherSub.textContent = SUB_TEXT;
      setTimeout(() => {
        if (bootHud) bootHud.classList.add('deploying');
        document.body.classList.add('bridge-active');
        setTimeout(() => {
          if (bootHud) bootHud.classList.add('hidden');
        }, 720);
      }, reducedMotion ? 0 : 180);
      return;
    }
    bootRaf = requestAnimationFrame(tickBoot);
  }

  applyProgress(0.06);
  drawStars();
  bootRaf = requestAnimationFrame(tickBoot);

  return {
    setProgress(p) {
      targetP = Math.max(targetP, Math.min(0.96, p));
    },
    complete() {
      targetP = 1;
    },
    destroy() {
      if (starRaf) cancelAnimationFrame(starRaf);
      if (bootRaf) cancelAnimationFrame(bootRaf);
      window.removeEventListener('resize', resizeStars);
      window.removeEventListener('studio:warp', onWarpEvent);
      themeObserver.disconnect();
    }
  };
}
