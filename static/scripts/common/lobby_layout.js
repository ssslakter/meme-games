(function () {
  const narrow = matchMedia('(max-width: 1279px)');

  function arrangeSettings(reset = false) {
    document.querySelectorAll('.mg-lobby-tools .mg-settings-panel').forEach(panel => {
      if (!reset && panel.dataset.layoutReady) return;
      panel.open = !narrow.matches;
      panel.dataset.layoutReady = 'true';
    });
  }

  document.addEventListener('htmx:beforeCleanupElement', event => {
    if (!event.target.matches?.('.mg-lobby-settings [id]')) return;
    const popup = event.target.querySelector('.mg-settings-popup:popover-open');
    if (!popup) return;
    const scrollTop = popup.scrollTop;

    requestAnimationFrame(() => {
      const replacement = document.getElementById(popup.id);
      if (replacement && replacement !== popup && !replacement.matches(':popover-open')) {
        replacement.showPopover();
        replacement.scrollTop = scrollTop;
      }
    });
  });

  narrow.addEventListener('change', () => arrangeSettings(true));
  document.addEventListener('DOMContentLoaded', () => arrangeSettings());
  document.addEventListener('htmx:afterSettle', () => arrangeSettings());
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && narrow.matches && !document.querySelector('.mg-settings-popup:popover-open')) {
      document.querySelectorAll('.mg-lobby-tools .mg-settings-panel[open]').forEach(panel => { panel.open = false; });
    }
  });
  document.addEventListener('click', event => {
    if (!narrow.matches || event.target.closest('.mg-settings-panel')) return;
    document.querySelectorAll('.mg-lobby-tools .mg-settings-panel[open]').forEach(panel => { panel.open = false; });
  });
})();
