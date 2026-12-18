
function formatTime(time) {
  if (time < 0) return "0d 0h 0m 0s";
  let total = Math.floor(time/1000),
      d = Math.floor(total/(24*3600));
  total %= 24*3600;
  let h = Math.floor(total/3600);
  total %= 3600;
  let m = Math.floor(total/60),
      s = total % 60;
  return `${d}d ${h}h ${m}m ${s}s`;
}



function walkTimers(renderType, fn) {
  const now = Date.now();
  for (const el of htmx.findAll(document, `[timer][data-render="${renderType}"]`)) {
    const target   = new Date(el.dataset.target).getTime();
    const diff     = target - now;
    const duration = parseFloat(el.dataset.duration);
    if (!Number.isFinite(diff)) continue;

    fn(el, diff, duration);

    if (!el.dataset.armed) {
      el.dataset.armed = "true";
      // inserted already finished: a reconnect re-render must not resubmit the word form
      if (diff <= 0) el.dataset.expired = "true";
    }
    if (diff <= 0 && !el.dataset.expired) {
      el.dataset.expired = 'true';
      el.dispatchEvent(new CustomEvent('timer:expired', { bubbles: true }));
    }

  }
}

const renderers = {
  text: (el, diff) => {
    el.textContent = formatTime(diff);
  },

  circle: (el, diff, duration) => {
    if (!Number.isFinite(diff)) return;
    const remaining = Math.max(0, diff);
    const ratio = Number.isFinite(duration) && duration > 0 ? Math.min(1, remaining / duration) : 0;
    (el.querySelector('.mg-visual-timer') || el).style.setProperty('--mg-timer-remaining', ratio.toFixed(5));

    const fg    = htmx.find(el, '[ring-fg]');
    const C     = parseFloat(fg.getAttribute('stroke-dasharray'));
    fg.setAttribute('stroke-dashoffset', (C * (1 - ratio)).toFixed(2));

    const label = htmx.find(el, '[timer-text]');
    const secs = Math.ceil(remaining / 1000);
    if (label.textContent !== `${secs}s`) {
      label.textContent = `${secs}s`;
      el.setAttribute('aria-label', `${secs} seconds remaining`);
    }

    const themeTime = el.querySelector('[data-theme-time]');
    if (themeTime && themeTime.textContent !== `${secs}s`) themeTime.textContent = `${secs}s`;

    const themeStatus = el.querySelector('[data-theme-status]');
    const themeState = remaining <= 0 ? 'Time up' : remaining <= 10000 ? 'Almost there' : 'Time remaining';
    if (themeStatus && themeStatus.textContent !== themeState) themeStatus.textContent = themeState;

    const urgent = String(remaining <= 10000);
    if (el.dataset.urgent !== urgent) el.dataset.urgent = urgent;
    const alert = String(ratio > 0 && ratio <= .12 && el.dataset.paused !== 'true');
    if (el.dataset.timerAlert !== alert) el.dataset.timerAlert = alert;
    if (!usesDigitalTimer(el)) return;

    const ticks = Math.ceil(remaining / 10);
    const digits = `${String(Math.floor(ticks / 6000)).padStart(2, '0')}:${String(Math.floor(ticks / 100) % 60).padStart(2, '0')}:${String(ticks % 100).padStart(2, '0')}`;
    const nodes = el.querySelectorAll('[data-digit]');
    const values = digits.replaceAll(':', '').padStart(nodes.length, '0');
    const segments = ['abcdef', 'bc', 'abdeg', 'abcdg', 'bcfg', 'acdfg', 'acdefg', 'abc', 'abcdefg', 'abcdfg'];

    nodes.forEach((node, index) => {
      const value = values[index];
      if (node.dataset.digit === value) return;
      node.dataset.digit = value;
      node.querySelectorAll('[data-segment]').forEach(segment => {
        segment.dataset.lit = String(segments[Number(value)].includes(segment.dataset.segment));
      });
    });

    const status = el.querySelector('.mg-digital-status');
    const state = remaining <= 0 ? 'Time up' : remaining <= 10000 ? 'Urgent' : 'Active';
    if (status.textContent !== state) status.textContent = state;
  }
};

function renderTextTimers() {
  walkTimers('text', renderers.text);
}

function renderElapsedTimers() {
  for (const el of htmx.findAll(document, '[data-elapsed]')) {
    const total = Math.max(0, Math.floor((Date.now() - Date.parse(el.dataset.elapsed)) / 1000));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const seconds = total % 60;
    el.textContent = hours ? `${hours}h ${String(minutes).padStart(2, '0')}m ${String(seconds).padStart(2, '0')}s`
      : `${minutes}m ${String(seconds).padStart(2, '0')}s`;
  }
}

let timerThemeVersion = 0;
const timerThemeModes = new WeakMap();

function usesDigitalTimer(el) {
  let mode = timerThemeModes.get(el);
  if (!mode || mode.version !== timerThemeVersion) {
    mode = {
      version: timerThemeVersion,
      digital: getComputedStyle(el).getPropertyValue('--mg-timer-digital-display').trim() === 'grid'
    };
    timerThemeModes.set(el, mode);
  }

  return mode.digital;
}

document.addEventListener('theme:changed', () => timerThemeVersion++);
new MutationObserver(() => timerThemeVersion++).observe(document.documentElement, {
  attributes: true,
  attributeFilter: ['class', 'data-theme-timers']
});

let textTick = 0;
let elapsedTick = 0;
let lastTimerFrame = 0;
let visualFrame = 0;

function animateVisuals(timestamp) {
  if (!htmx.find('[timer][data-render="circle"]')) {
    visualFrame = 0;
    return;
  }
  if (!document.hidden && timestamp - lastTimerFrame >= 1000 / 30) {
    lastTimerFrame = timestamp;
    walkTimers('circle', renderers.circle);
  }
  visualFrame = requestAnimationFrame(animateVisuals);
}

function ensureTimers() {
  if (typeof htmx === 'undefined' || !htmx.find) return;
  const text = htmx.find('[timer][data-render="text"]');
  const elapsed = htmx.find('[data-elapsed]');
  if (text && !textTick) textTick = setInterval(renderTextTimers, 2000);
  if (!text && textTick) { clearInterval(textTick); textTick = 0; }
  if (elapsed && !elapsedTick) elapsedTick = setInterval(renderElapsedTimers, 1000);
  if (!elapsed && elapsedTick) { clearInterval(elapsedTick); elapsedTick = 0; }
  if (!visualFrame && htmx.find('[timer][data-render="circle"]')) {
    visualFrame = requestAnimationFrame(animateVisuals);
  }
}

function watchTimers() {
  if (!document.body) {
    document.addEventListener('DOMContentLoaded', watchTimers, {once: true});
    return;
  }
  new MutationObserver(ensureTimers).observe(document.body, {childList: true, subtree: true});
  ensureTimers();
}

watchTimers();
