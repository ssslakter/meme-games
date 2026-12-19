(function () {
  function tagField(field) {
    if (field.dataset.ready) return;
    field.dataset.ready = 'true';

    const control = field.querySelector('.mg-tag-control');
    const input = control.querySelector('[role=combobox]');
    const chips = control.querySelector('.mg-tag-chips');
    const menu = field.querySelector('[role=listbox]');
    const options = new Map(JSON.parse(field.dataset.options));
    const selected = new Set([...chips.querySelectorAll('input')].map(item => item.value));
    const custom = field.dataset.field === 'tags';
    const placeholder = input.placeholder;
    let active = 0;
    let items = [];

    function close() {
      menu.hidden = true;
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
    }

    function highlight(index) {
      active = index;
      for (const [i, option] of [...menu.children].entries()) {
        option.setAttribute('aria-selected', String(i === active));
      }
      const option = menu.children[active];
      if (!option) return;
      input.setAttribute('aria-activedescendant', option.id);
      if (option.offsetTop < menu.scrollTop) menu.scrollTop = option.offsetTop;
      if (option.offsetTop + option.offsetHeight > menu.scrollTop + menu.clientHeight) {
        menu.scrollTop = option.offsetTop + option.offsetHeight - menu.clientHeight;
      }
    }

    function render() {
      chips.replaceChildren();
      for (const value of selected) {
        const label = options.get(value) || value;
        const token = document.createElement('input');
        token.type = 'hidden';
        token.name = field.dataset.field;
        token.value = value;

        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'mg-pack-tag' + (custom ? ' mg-custom-tag' : '');
        button.textContent = label + ' ×';
        button.setAttribute('aria-label', 'Remove ' + label);
        button.onclick = () => {
          selected.delete(value);
          render();
          input.focus();
        };
        chips.append(token, button);
      }
      input.placeholder = selected.size ? (custom ? 'Add tag' : 'Add game') : placeholder;
    }

    function choose(value, focus = true) {
      if (value) {
        options.set(value, options.get(value) || value);
        selected.add(value);
      } else {
        selected.clear();
      }
      input.value = '';
      render();
      if (focus) input.focus();
      close();
    }

    function suggest() {
      const term = input.value.trim().replace(/^#+/, '').trim();
      const query = term.toLowerCase();
      items = [];
      let exact = false;
      for (const [value, label] of options) {
        const name = label.toLowerCase();
        if (name === query) exact = true;
        if (selected.has(value) || !name.includes(query)) continue;
        if (name === query) items.unshift([value, label]);
        else if (items.length < 20) items.push([value, label]);
      }
      if (custom && term && !exact) items.push([term, 'Create “' + term + '”']);
      if (!custom && selected.size && 'all games'.includes(query)) items.push(['', 'All games']);
      if (!items.length) return close();

      menu.replaceChildren();
      items.forEach(([value, label], index) => {
        const option = document.createElement('div');
        option.setAttribute('role', 'option');
        option.id = menu.id + '-' + index;
        option.textContent = label;
        option.onmousedown = event => event.preventDefault();
        option.onclick = () => choose(value);
        menu.append(option);
      });
      input.setAttribute('aria-expanded', 'true');
      menu.hidden = false;
      highlight(custom && term && !exact ? items.length - 1 : 0);
    }

    control.addEventListener('click', event => {
      if (event.target.closest('button')) return;
      input.focus();
      suggest();
    });
    input.addEventListener('input', suggest);
    input.addEventListener('focus', suggest);
    input.addEventListener('blur', () => {
      if (custom && !menu.hidden && input.value.trim() && items.length) choose(items[active][0], false);
      close();
      input.value = '';
    });
    input.addEventListener('keydown', event => {
      if (event.isComposing) return;
      if (event.key === 'Backspace' && !input.value && selected.size) {
        selected.delete([...selected].pop());
        render();
        suggest();
      } else if (event.key === 'Escape') {
        input.value = '';
        close();
      } else if (event.key === 'Enter' || event.key === ',') {
        event.preventDefault();
        if (!menu.hidden) choose(items[active][0]);
      } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        if (menu.hidden) return suggest();
        highlight((active + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length);
      }
    });
    render();
  }

  function setup() {
    document.querySelectorAll('.mg-tag-field').forEach(tagField);
  }

  document.addEventListener('DOMContentLoaded', setup);
  document.addEventListener('htmx:afterSettle', setup);
  document.addEventListener('input', event => {
    const target = event.target;
    if (target.matches?.('.mg-picker-search')) {
      const query = target.value.trim().toLowerCase();
      for (const row of target.parentElement.querySelectorAll('.mg-pack-row-main, .wc-deck-choice')) {
        row.hidden = !row.textContent.toLowerCase().includes(query);
      }
    }

    const editor = target.closest?.('.mg-pack-library #editor');
    if (!editor) return;
    if (target.name === 'name') editor.querySelector('h4').textContent = target.value || 'New pack';
    if (target.name === 'words') {
      const count = target.value.split('\n').filter(line => line.trim()).length;
      editor.querySelector('.mg-pack-count').textContent = 'Entries · ' + count;
    }
  });
})();
