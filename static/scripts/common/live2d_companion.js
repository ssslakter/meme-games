(function () {
  const KEY = 'meme-games.theme-preferences';
  const MODEL = '/media/shizuku/shizuku.model.json';
  const SCRIPTS = [
    '/static/scripts/imports/live2d/live2dcubismcore.min.js',
    '/static/scripts/imports/live2d/live2d.min.js',
    '/static/scripts/imports/live2d/pixi.min.js',
    '/static/scripts/imports/live2d/index.min.js',
  ];
  const motionQuery = matchMedia('(prefers-reduced-motion: reduce)');
  const pointer = { x: innerWidth / 2, y: innerHeight / 2 };
  let host;
  let canvas;
  let model;
  let loading = null;
  let visible = false;
  let generation = 0;

  function pageName() {
    return document.querySelector('.mg-page')?.dataset.page || '';
  }

  function storedPrefs() {
    try { return JSON.parse(localStorage.getItem(KEY) || '{}'); }
    catch { return {}; }
  }

  function prefs() {
    if (window.themePreferences) return window.themePreferences();
    const stored = storedPrefs();
    const motion = stored.motion || 'system';
    return {
      companion: (stored.companion ?? stored.mascot) !== false,
      reduced: motion === 'reduced' || (motion !== 'full' && motionQuery.matches),
    };
  }

  function loadScript(src) {
    if ([...document.scripts].some(script => script.src.includes(src) && (script.dataset.loaded === 'true' || script.readyState === 'complete'))) {
      return Promise.resolve();
    }

    const existing = [...document.scripts].find(script => script.src.includes(src));
    if (existing) {
      return new Promise((resolve, reject) => {
        existing.addEventListener('load', resolve, { once: true });
        existing.addEventListener('error', reject, { once: true });
      });
    }

    return new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = src;
      script.onload = () => { script.dataset.loaded = 'true'; resolve(); };
      script.onerror = reject;
      document.head.append(script);
    });
  }

  async function loadLibrary() {
    if (window.PIXI?.live2d?.Live2DModel) return;
    for (const src of SCRIPTS) await loadScript(src);
  }

  function boxSize() {
    const width = host?.clientWidth || 180;
    const height = host?.clientHeight || 240;
    return { width, height };
  }

  function fitModel() {
    if (!model || !canvas || !window.companionApp) return;
    const { width, height } = boxSize();
    const scale = Math.min(width / model.internalModel.originalWidth, height / model.internalModel.originalHeight);
    model.scale.set(scale);
    model.x = width / 2;
    model.y = height;
    window.companionApp.renderer.resize(width, height);
    canvas.style.width = '100%';
    canvas.style.height = '100%';
  }

  function lookAtPointer() {
    if (!model || prefs().reduced) return;
    model.focus(pointer.x, pointer.y);
  }

  function destroyApp() {
    if (window.companionApp && typeof window.companionApp.destroy === 'function') {
      window.companionApp.destroy(false);
    }
    window.companionApp = null;
    model = null;
  }

  function hide() {
    generation += 1;
    visible = false;
    host?.remove();
    destroyApp();
    host = null;
    canvas = null;
  }

  function mount() {
    if (host?.isConnected) return;
    host = document.createElement('aside');
    host.className = 'mg-live2d-companion';
    host.setAttribute('aria-label', 'Companion');
    canvas = document.createElement('canvas');
    canvas.setAttribute('aria-hidden', 'true');
    const dismiss = document.createElement('button');
    dismiss.type = 'button';
    dismiss.className = 'mg-companion-dismiss';
    dismiss.textContent = '×';
    dismiss.title = 'Hide companion (enable again in Settings)';
    dismiss.setAttribute('aria-label', dismiss.title);
    dismiss.addEventListener('click', () => window.setThemePreference?.('companion', false));
    host.append(canvas, dismiss);
    document.documentElement.append(host);
  }

  async function show() {
    mount();
    visible = true;
    if (model && canvas?.isConnected) {
      lookAtPointer();
      return;
    }
    if (loading) return loading;

    const token = ++generation;
    loading = (async () => {
      try {
        await loadLibrary();
        if (token !== generation || !visible || !canvas?.isConnected) return;
        destroyApp();
        const size = boxSize();
        window.companionApp = new PIXI.Application({
          view: canvas,
          width: size.width,
          height: size.height,
          autoStart: true,
          transparent: true,
          antialias: true,
          autoDensity: true,
          resolution: Math.min(devicePixelRatio || 1, 2),
        });
        const loaded = await PIXI.live2d.Live2DModel.from(MODEL);
        if (token !== generation || !visible || !canvas?.isConnected) {
          loaded.destroy();
          destroyApp();
          return;
        }
        model = loaded;
        model.anchor.set(.5, 1);
        model.interactive = false;
        window.companionApp.stage.addChild(model);
        fitModel();
        lookAtPointer();
        host.classList.add('mg-companion-ready');
      } catch {
        if (token === generation) hide();
      } finally {
        loading = null;
      }
    })();

    return loading;
  }

  function sync() {
    const enabled = prefs().companion !== false && pageName() !== 'not-found';
    if (enabled) show();
    else hide();
  }

  document.addEventListener('pointermove', event => {
    pointer.x = event.clientX;
    pointer.y = event.clientY;
    lookAtPointer();
  }, { passive: true });

  document.addEventListener('theme:preferences', sync);
  document.addEventListener('theme:changed', sync);
  document.addEventListener('DOMContentLoaded', sync);
  document.addEventListener('htmx:afterSettle', sync);
  window.addEventListener('resize', () => { if (visible) fitModel(); }, { passive: true });
  window.addEventListener('pageshow', sync);
  motionQuery.addEventListener('change', lookAtPointer);
  if (document.readyState !== 'loading') sync();
})();
