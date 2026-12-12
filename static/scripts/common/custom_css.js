(function () {
  const CSS_KEY = 'meme-games.custom-css';
  const ENABLED_KEY = 'meme-games.custom-css-enabled';
  const STYLE_ID = 'custom-css';
  let previewCss = null;
  let templateRequest = 0;

  function enabled() {
    return localStorage.getItem(ENABLED_KEY) !== 'false';
  }

  function applyCustomCss() {
    let style = document.getElementById(STYLE_ID);
    if (!enabled() && previewCss === null) {
      style?.remove();
      syncThemeChoices();
      document.dispatchEvent(new Event('theme:changed'));
      return;
    }
    if (!style) {
      style = document.createElement('style');
      style.id = STYLE_ID;
      document.head.append(style);
    }
    const css = previewCss ?? localStorage.getItem(CSS_KEY) ?? '';
    const safeCss = containsImport(css) ? '' : css;
    const changed = style.textContent !== safeCss;
    if (changed) style.textContent = safeCss;
    syncThemeChoices();
    if (changed) document.dispatchEvent(new Event('theme:changed'));
  }

  function syncThemeChoices() {
    const scene = getComputedStyle(document.documentElement).getPropertyValue('--mg-theme-scene').trim().replace(/["']/g, '');
    const select = document.getElementById('custom-css-template');
    if (select) {
      const match = [...select.options].find(option => option.value === '/static/styles/themes/' + scene + '.css');
      select.value = match?.value || '';
    }
    document.querySelectorAll('[data-theme-choice]').forEach(button => {
      button.setAttribute('aria-pressed', String(scene === button.dataset.themeChoice));
    });
  }

  function containsImport(css) {
    const withoutComments = css.replace(/\/\*[\s\S]*?\*\//g, '');
    const unescaped = withoutComments.replace(/\\([0-9a-f]{1,6}\s?|.)/gi, (_, value) => {
      const hex = value.trim();
      if (!/^[0-9a-f]+$/i.test(hex)) return value;
      const codePoint = parseInt(hex, 16);
      return String.fromCodePoint(codePoint <= 0x10ffff ? codePoint : 0xfffd);
    });
    return /@\s*import\b/i.test(unescaped);
  }

  function loadEditor() {
    const editor = document.getElementById('custom-css-editor');
    const checkbox = document.getElementById('custom-css-enabled');
    if (!editor || !checkbox || editor.dataset.loaded) return;
    editor.dataset.loaded = 'true';
    editor.value = localStorage.getItem(CSS_KEY) || '';
    checkbox.checked = enabled();
    syncThemeChoices();
    if (location.search) history.replaceState(null, '', location.pathname);
  }

  window.saveCustomCss = function () {
    const editor = document.getElementById('custom-css-editor');
    if (!editor) return true;
    const css = editor.value;
    const error = document.getElementById('custom-css-error');
    const status = document.getElementById('custom-css-status');
    error.textContent = '';
    status.textContent = '';
    const saveStatus = document.getElementById('settings-status');
    if (saveStatus) saveStatus.textContent = '';
    if (containsImport(css)) {
      error.textContent = '@import is not supported. Paste the theme CSS directly.';
      return false;
    }
    localStorage.setItem(CSS_KEY, css);
    localStorage.setItem(ENABLED_KEY, String(document.getElementById('custom-css-enabled').checked));
    templateRequest++;
    previewCss = null;
    applyCustomCss();
    return true;
  };

  window.loadCustomCssTemplate = async function (url, name) {
    const request = ++templateRequest;
    const editor = document.getElementById('custom-css-editor');
    const error = document.getElementById('custom-css-error');
    const status = document.getElementById('custom-css-status');
    error.textContent = '';
    status.textContent = `Loading ${name}…`;
    try {
      const response = await fetch(url, { cache: 'no-store' });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const css = await response.text();
      if (request !== templateRequest || !editor.isConnected) return;
      if (containsImport(css)) throw new Error('Template contains a forbidden @import rule');
      editor.value = css;
      document.getElementById('custom-css-enabled').checked = true;
      editor.dispatchEvent(new Event('input', { bubbles: true }));
      previewCss = css;
      applyCustomCss();
      status.textContent = `Previewing ${name}. Press Save changes to keep it.`;
    } catch (reason) {
      if (request !== templateRequest) return;
      syncThemeChoices();
      status.textContent = '';
      error.textContent = `Could not load ${name}: ${reason.message}`;
    }
  };

  window.clearCustomCss = function () {
    templateRequest++;
    previewCss = null;
    localStorage.removeItem(CSS_KEY);
    document.getElementById('custom-css-editor').value = '';
    document.getElementById('custom-css-error').textContent = '';
    document.getElementById('custom-css-status').textContent = 'Custom CSS cleared.';
    applyCustomCss();
  };

  window.applyCustomCss = applyCustomCss;
  window.customCssContainsImport = containsImport;
  applyCustomCss();
  document.addEventListener('DOMContentLoaded', loadEditor);
  document.addEventListener('htmx:afterSwap', () => {
    if (!document.getElementById('custom-css-editor')) {
      previewCss = null;
      templateRequest++;
    }
    applyCustomCss();
    if (previewCss === null) loadEditor();
  });
})();
