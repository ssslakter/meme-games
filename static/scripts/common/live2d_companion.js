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
  const REACTIONS = {
    tap: { motion: 'blush', mouth: .2, form: .5, tilt: 2, ms: 1100 },
    happy: { motion: 'hop', mouth: .7, form: 1, tilt: 8, ms: 800 },
    upset: { motion: 'shake', mouth: .15, form: -1, tilt: -14, ms: 700 },
    notice: { motion: 'hop', mouth: .35, form: .2, tilt: 6, ms: 500 },
  };
  let host;
  let canvas;
  let model;
  let loading = null;
  let visible = false;
  let generation = 0;
  let reaction = null;
  let reactedAt = 0;
  let params = null;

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
    const width = host?.clientWidth || 300;
    const height = host?.clientHeight || 400;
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
    if (!model || !canvas) return;
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const faceX = rect.left + rect.width * .5;
    const faceY = rect.top + rect.height * .28;
    const dx = pointer.x - faceX;
    const dy = faceY - pointer.y;
    const distance = Math.hypot(dx, dy);
    const reach = Math.min(1, Math.max(0, distance - 24) / 280);
    const angle = Math.atan2(dy, dx);
    model.internalModel.focusController.focus(Math.cos(angle) * reach, Math.sin(angle) * reach);
  }

  function bindParams() {
    const core = model?.internalModel?.coreModel;
    if (!core?.getParamIndex) return;
    const index = name => {
      const value = core.getParamIndex(name);
      return value >= 0 ? value : null;
    };
    params = {
      mouth: index('PARAM_MOUTH_OPEN_Y'),
      form: index('PARAM_MOUTH_FORM'),
      tilt: index('PARAM_ANGLE_Z'),
    };
  }

  function playReaction(kind, force = false) {
    if (!model || !host) return;
    const now = performance.now();
    if (!force && now - reactedAt < 1200) return;
    const spec = REACTIONS[kind] || REACTIONS.notice;
    const blush = spec.motion === 'blush';
    if (!blush && prefs().reduced) return;
    reactedAt = now;
    reaction = blush && prefs().reduced ? null : { ...spec, until: now + spec.ms };
    host.classList.remove('mg-companion-hop', 'mg-companion-shake', 'mg-companion-blush');
    void host.offsetWidth;
    if (blush) {
      host.classList.add('mg-companion-blush');
      clearTimeout(playReaction.timer);
      playReaction.timer = setTimeout(() => host?.classList.remove('mg-companion-blush'), spec.ms);
      return;
    }
    host.classList.add(spec.motion === 'shake' ? 'mg-companion-shake' : 'mg-companion-hop');
  }

  function applyReaction() {
    if (!reaction || !model) return;
    const now = performance.now();
    if (now >= reaction.until) {
      reaction = null;
      return;
    }
    const wave = Math.sin((1 - (reaction.until - now) / reaction.ms) * Math.PI);
    const core = model.internalModel.coreModel;
    if (params?.mouth != null) core.addToParamFloat(params.mouth, reaction.mouth * wave);
    if (params?.form != null) core.addToParamFloat(params.form, reaction.form * wave);
    if (params?.tilt != null) core.addToParamFloat(params.tilt, reaction.tilt * wave);
  }

  function reactToNode(node) {
    if (!node || node.nodeType !== 1 || node.closest?.('.mg-live2d-companion')) return;
    const score = node.matches?.('[data-ui="score-change"]') ? node : node.querySelector?.('[data-ui="score-change"]');
    if (score?.dataset.sign === 'positive') return playReaction('happy');
    if (score?.dataset.sign === 'negative') return playReaction('upset');
    const guessed = node.matches?.('[data-result="guessed"]') || node.querySelector?.('[data-result="guessed"]');
    if (guessed) return playReaction('happy');
    const skipped = node.matches?.('[data-result="skipped"]') || node.querySelector?.('[data-result="skipped"]');
    if (skipped) return playReaction('upset');
    const toast = node.matches?.('.mg-toast') ? node : node.querySelector?.('.mg-toast');
    if (toast) {
      const kind = toast.dataset.kind || toast.className;
      if (kind.includes('error') || kind.includes('warning')) return playReaction('upset');
      if (kind.includes('success')) return playReaction('happy');
      return playReaction('notice');
    }
    if (node.matches?.('[data-ui="codenames-log-line"], [data-ui="chat-line"]') || node.querySelector?.('[data-ui="codenames-log-line"], [data-ui="chat-line"]')) {
      playReaction('notice');
    }
  }

  function watchGame() {
    const observer = new MutationObserver(records => {
      if (!visible || !model) return;
      for (const record of records) {
        if (record.type === 'attributes') {
          const el = record.target;
          if (el.matches?.('[data-urgent="true"]')) playReaction('upset');
          else if (record.attributeName === 'data-phase') playReaction('notice');
          else if (record.attributeName === 'class' && el.classList?.contains('mg-hive-match')) playReaction('happy');
          continue;
        }
        record.addedNodes.forEach(reactToNode);
      }
    });
    const start = () => {
      if (!document.body || start.started) return;
      start.started = true;
      observer.observe(document.body, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ['data-urgent', 'data-phase', 'class'],
      });
    };
    if (document.body) start();
    else document.addEventListener('DOMContentLoaded', start);
  }

  function destroyApp() {
    if (window.companionApp && typeof window.companionApp.destroy === 'function') {
      window.companionApp.destroy(false);
    }
    window.companionApp = null;
    model = null;
    params = null;
    reaction = null;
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
    dismiss.addEventListener('click', event => {
      event.stopPropagation();
      window.setThemePreference?.('companion', false);
    });
    host.addEventListener('click', event => {
      if (event.target === dismiss) return;
      playReaction('tap', true);
    });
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
        bindParams();
        model.internalModel.on('beforeModelUpdate', applyReaction);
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
  watchGame();
  if (document.readyState !== 'loading') sync();
})();
