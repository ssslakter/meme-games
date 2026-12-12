(function () {
  const KEY = 'meme-games.theme-preferences';
  const root = document.documentElement;
  const motionQuery = matchMedia('(prefers-reduced-motion: reduce)');
  const defaults = { effects: true, interactive: true, mascot: true, timers: true, motion: 'system', density: 60 };
  const scenes = new Set(['christmas', 'sakura', 'autumn-grove', 'deep-sea', 'retro', 'evangelion']);
  let preferences;

  try {
    preferences = { ...defaults, ...JSON.parse(localStorage.getItem(KEY) || '{}') };
  } catch {
    preferences = { ...defaults };
  }

  let scene = '';
  let canvas;
  let context;
  let mascot;
  let frame = 0;
  let previous = 0;
  let width = 0;
  let height = 0;
  let particles = [];
  let sparks = [];
  let reduced = false;
  let color = '';
  let speed = 1;
  let density = 60;
  let particleDensity = 0;
  let opacity = .8;
  let messageTimeout;
  const pointer = { x: -1000, y: -1000 };

  function loadControls() {
    for (const key of ['effects', 'interactive', 'mascot', 'timers']) {
      const input = document.getElementById(`theme-${key}`);
      if (input) input.checked = preferences[key] !== false;
    }

    const motion = document.getElementById('theme-motion');
    const amount = document.getElementById('theme-density');
    if (motion) motion.value = preferences.motion;
    if (amount) amount.value = preferences.density;
  }

  function makeParticle(index, burst = false) {
    return {
      x: burst ? width - 80 : Math.random() * width,
      y: burst ? height - 130 : Math.random() * height,
      size: (scene === 'christmas' ? 1.2 : 3) + Math.random() * (scene === 'deep-sea' ? 5 : 6),
      phase: Math.random() * Math.PI * 2,
      rotation: Math.random() * Math.PI * 2,
      drift: burst ? (Math.random() - .5) * 200 : 6 + Math.random() * 16,
      velocity: burst ? -100 - Math.random() * 160 : 10 + Math.random() * 18,
      alpha: .25 + Math.random() * .55,
      alternate: index % 3,
      life: burst ? 2 : Infinity,
    };
  }

  let snowflake;

  function makeSnowflake() {
    const sprite = document.createElement('canvas');
    sprite.width = sprite.height = 32;
    const pen = sprite.getContext('2d');
    pen.translate(16, 16);
    pen.strokeStyle = color || '#d4efff';
    pen.lineWidth = 2;
    pen.lineCap = 'round';

    for (let arm = 0; arm < 6; arm++) {
      pen.rotate(Math.PI / 3);
      pen.moveTo(0, 0);
      pen.lineTo(0, 14);
      pen.moveTo(-4, 6);
      pen.lineTo(0, 10);
      pen.lineTo(4, 6);
    }
    pen.stroke();
    return sprite;
  }

  function resize() {
    if (!canvas) return;
    width = innerWidth;
    height = innerHeight;
    const scale = Math.min(devicePixelRatio || 1, scene === 'christmas' ? 1 : 2);
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    context.setTransform(scale, 0, 0, scale, 0, 0);
    const count = Math.round((18 + density * .7) * Math.min(1, width / 1000));
    particles = Array.from({ length: count }, (_, index) => makeParticle(index));
    particleDensity = density;
    draw(0);
  }

  function drawHexagons() {
    const radius = 23;
    const rowHeight = Math.sqrt(3) * radius;
    const dark = root.classList.contains('dark');
    const time = reduced ? 0 : performance.now() / 2400;

    for (let column = 0; column < width / (radius * 1.5) + 1; column++) {
      for (let row = -1; row < height / rowHeight + 1; row++) {
        const x = column * radius * 1.5;
        const y = (row + (column % 2) / 2) * rowHeight;
        const distance = Math.hypot(x - pointer.x, y - pointer.y);
        const heat = preferences.interactive !== false ? Math.max(0, 1 - distance / 155) : 0;
        const ambient = Math.max(0, Math.sin(column * .4 + time) * Math.cos(row * .5 - time) - .55) * .16;
        context.beginPath();

        for (let side = 0; side < 6; side++) {
          const angle = side * Math.PI / 3;
          const px = x + Math.cos(angle) * (radius - 1);
          const py = y + Math.sin(angle) * (radius - 1);
          if (side === 0) context.moveTo(px, py);
          else context.lineTo(px, py);
        }

        context.closePath();
        context.fillStyle = `rgba(255, 104, 13, ${heat * .65 + ambient})`;
        context.fill();
        context.strokeStyle = heat > .1
          ? `rgba(255, 139, 34, ${.25 + heat * .6})`
          : `hsla(${240 - y / Math.max(height, 1) * 105}, ${dark ? 70 : 45}%, ${dark ? 43 : 35}%, ${dark ? .28 : .16})`;
        context.lineWidth = .7;
        context.stroke();

        if (heat > .5) {
          context.fillStyle = `rgba(255, 186, 98, ${heat * .45})`;
          for (let offset = -10; offset <= 10; offset += 4) context.fillRect(x + offset, y - 11, 1, 22);
        }
      }
    }
  }

  function drawParticle(particle, elapsed, burst = false) {
    const p = particle;
    if (elapsed) {
      p.phase += elapsed * .7;
      p.rotation += elapsed * .28;
      p.x += (p.drift + Math.sin(p.phase) * 12) * elapsed * speed;
      p.y += p.velocity * elapsed * speed * (scene === 'deep-sea' && !burst ? -1 : 1);

      if (burst) {
        p.velocity += elapsed * 100;
        p.life -= elapsed;
      } else {
        if (p.y > height + 20) p.y = -20;
        if (p.y < -20) p.y = height + 20;
        if (p.x > width + 20) p.x = -20;
      }
    }

    context.save();
    context.translate(p.x, p.y);
    context.rotate(p.rotation);
    context.globalAlpha = p.alpha * (burst ? Math.min(1, p.life) : 1);
    context.fillStyle = color || ({ christmas: '#e5f7ff', sakura: '#df8ba4', 'autumn-grove': ['#bb5824', '#d99932', '#b63e32'][p.alternate], 'deep-sea': '#61cacc', retro: '#e6c574' }[scene]);

    if (scene === 'christmas' || burst) {
      const radius = p.size + 1;
      context.drawImage(snowflake, -radius, -radius, 2 * radius, 2 * radius);
    } else if (scene === 'sakura') {
      const size = p.size;
      context.beginPath();
      context.moveTo(0, size);
      context.bezierCurveTo(-size * 1.3, 0, -size, -size, 0, -size * .55);
      context.bezierCurveTo(size, -size, size * 1.3, 0, 0, size);
      context.fill();
    } else if (scene === 'autumn-grove') {
      context.beginPath();
      context.moveTo(0, -p.size * 1.5);
      context.quadraticCurveTo(p.size * 1.5, 0, 0, p.size);
      context.quadraticCurveTo(-p.size * 1.5, 0, 0, -p.size * 1.5);
      context.fill();
      context.strokeStyle = '#ffe4aa99';
      context.lineWidth = .6;
      context.beginPath();
      context.moveTo(0, -p.size);
      context.lineTo(0, p.size * 1.4);
      context.stroke();
    } else if (scene === 'deep-sea') {
      context.strokeStyle = color || '#70d4d299';
      context.lineWidth = .8;
      context.beginPath();
      context.arc(0, 0, p.size, 0, Math.PI * 2);
      context.stroke();
      context.globalAlpha *= .7;
      context.beginPath();
      context.arc(-p.size * .3, -p.size * .3, p.size * .18, 0, Math.PI * 2);
      context.fill();
    } else {
      const size = p.alternate === 0 ? 3 : 2;
      context.fillRect(-size / 2, -size / 2, size, size);
      if (p.alternate === 0) {
        context.globalAlpha *= .3;
        context.fillRect(-5, -.5, 10, 1);
        context.fillRect(-.5, -5, 1, 10);
      }
    }

    context.restore();
  }

  function draw(elapsed) {
    if (!canvas || !context) return;
    context.clearRect(0, 0, width, height);
    if (scene === 'evangelion') drawHexagons();
    else particles.forEach(particle => drawParticle(particle, elapsed));
    sparks.forEach(particle => drawParticle(particle, elapsed, true));
    sparks = sparks.filter(particle => particle.life > 0);
  }

  function animate(now) {
    frame = 0;
    if (!canvas?.isConnected || reduced || document.hidden) return;
    const elapsed = now - previous;

    if (elapsed >= 32) {
      draw(Math.min(elapsed / 1000, .05));
      previous = now;
    }

    frame = requestAnimationFrame(animate);
  }

  function start() {
    cancelAnimationFrame(frame);
    frame = 0;
    previous = performance.now();
    if (canvas?.isConnected && !reduced && !document.hidden) frame = requestAnimationFrame(animate);
  }

  function syncMascot() {
    if (scene !== 'christmas' || preferences.mascot === false) {
      mascot?.remove();
      mascot = null;
      return;
    }

    if (mascot?.isConnected) return;
    mascot = document.createElement('aside');
    mascot.className = 'mg-theme-mascot';
    mascot.setAttribute('aria-label', 'Christmas companion');
    const message = document.createElement('span');
    message.className = 'mg-mascot-message';
    message.setAttribute('role', 'status');
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'mg-mascot-button';
    button.setAttribute('aria-label', 'Celebrate with the Christmas companion');
    const image = document.createElement('img');
    image.src = '/static/images/themes/christmas-mascot.webp';
    image.alt = '';
    image.width = 120;
    image.height = 144;
    image.draggable = false;
    button.append(image);

    button.addEventListener('click', () => {
      message.textContent = 'Padoru, padoru!';
      mascot.classList.remove('mg-mascot-cheer');
      void mascot.offsetWidth;
      mascot.classList.add('mg-mascot-cheer');
      clearTimeout(messageTimeout);
      messageTimeout = setTimeout(() => { message.textContent = ''; }, 2500);
      if (canvas && !reduced) sparks.push(...Array.from({ length: 24 }, (_, index) => makeParticle(index, true)));
    });

    const dismiss = document.createElement('button');
    dismiss.type = 'button';
    dismiss.className = 'mg-mascot-dismiss';
    dismiss.textContent = '×';
    dismiss.title = 'Hide companion (enable again in Settings)';
    dismiss.setAttribute('aria-label', dismiss.title);
    dismiss.addEventListener('click', () => {
      preferences.mascot = false;
      localStorage.setItem(KEY, JSON.stringify(preferences));
      refresh();
      loadControls();
    });

    mascot.append(message, button, dismiss);
    document.body.append(mascot);
  }

  function refresh() {
    if (!document.body) return;
    const style = getComputedStyle(root);
    const candidate = style.getPropertyValue('--mg-theme-scene').trim().replace(/["']/g, '');
    const nextScene = scenes.has(candidate) ? candidate : '';
    const changed = nextScene !== scene;
    scene = nextScene;
    reduced = preferences.motion === 'reduced' || (preferences.motion !== 'full' && motionQuery.matches);
    density = Math.max(10, Math.min(100, Number(preferences.density) || 60));
    const nextColor = style.getPropertyValue('--mg-scene-color').trim();
    if (changed || color !== nextColor) {
      color = nextColor;
      snowflake = scene === 'christmas' ? makeSnowflake() : null;
    }
    speed = Math.max(.1, Math.min(3, parseFloat(style.getPropertyValue('--mg-scene-speed')) || 1));
    const configuredOpacity = parseFloat(style.getPropertyValue('--mg-scene-opacity'));
    opacity = Number.isFinite(configuredOpacity) ? Math.max(0, Math.min(1, configuredOpacity)) : .8;
    root.dataset.themeScene = scene;
    root.dataset.themeMotion = reduced ? 'reduced' : 'full';
    root.dataset.themeTimers = String(preferences.timers !== false);

    if (!scene || preferences.effects === false) {
      canvas?.remove();
      canvas = null;
      context = null;
    } else {
      let created = false;
      if (!canvas?.isConnected) {
        created = true;
        canvas = document.createElement('canvas');
        canvas.className = 'mg-theme-scene';
        canvas.setAttribute('aria-hidden', 'true');
        context = canvas.getContext('2d');
        const page = document.querySelector('.mg-page');
        const background = page?.querySelector('.mg-background');
        if (background) background.after(canvas);
        else if (page) page.prepend(canvas);
        else document.body.prepend(canvas);
      }

      canvas.style.opacity = opacity;
      if (changed) sparks = [];
      if (created || changed || particleDensity !== density || width !== innerWidth || height !== innerHeight) resize();
      else draw(0);
    }

    syncMascot();
    start();
  }

  window.saveThemePreferences = function () {
    for (const key of ['effects', 'interactive', 'mascot', 'timers']) {
      const input = document.getElementById(`theme-${key}`);
      if (input) preferences[key] = input.checked;
    }

    preferences.motion = document.getElementById('theme-motion')?.value || 'system';
    preferences.density = Number(document.getElementById('theme-density')?.value || 60);
    localStorage.setItem(KEY, JSON.stringify(preferences));
    refresh();
  };

  document.addEventListener('pointermove', event => {
    pointer.x = event.clientX;
    pointer.y = event.clientY;
    if (reduced && scene === 'evangelion' && preferences.interactive !== false) draw(0);
  }, { passive: true });

  document.addEventListener('pointerout', event => {
    if (!event.relatedTarget) {
      pointer.x = -1000;
      pointer.y = -1000;
      if (reduced) draw(0);
    }
  }, { passive: true });

  document.addEventListener('theme:changed', refresh);
  document.addEventListener('DOMContentLoaded', () => { refresh(); loadControls(); });
  document.addEventListener('htmx:afterSettle', () => {
    if (canvas && !canvas.isConnected || mascot && !mascot.isConnected) refresh();
    if (document.getElementById('theme-effects')) loadControls();
  });
  document.addEventListener('visibilitychange', start);
  window.addEventListener('resize', resize, { passive: true });
  window.addEventListener('pagehide', () => cancelAnimationFrame(frame));
  window.addEventListener('pageshow', refresh);
  motionQuery.addEventListener('change', refresh);
  window.addEventListener('storage', event => {
    if (event.key === KEY) {
      try { preferences = { ...defaults, ...JSON.parse(event.newValue || '{}') }; }
      catch { preferences = { ...defaults }; }
      refresh();
      loadControls();
    }
  });

  new MutationObserver(() => { if (reduced) draw(0); }).observe(root, { attributes: true, attributeFilter: ['class'] });
  if (document.readyState !== 'loading') { refresh(); loadControls(); }
})();
