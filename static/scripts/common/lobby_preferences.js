(function () {
  const links = 'a[data-new-lobby="true"]';

  // Update the actual links so opening a game in a new tab also respects the checkbox.
  function updateVisibility() {
    const checkbox = document.getElementById('hide-new-lobby');
    if (!checkbox) return;
    for (const link of document.querySelectorAll(links)) {
      const url = new URL(link.href);
      if (checkbox.checked) url.searchParams.set('hidden_from_monitor', '1');
      else url.searchParams.delete('hidden_from_monitor');
      link.href = url.toString();
    }
  }
  window.addEventListener('pageshow', updateVisibility);
  document.addEventListener('change', function (event) {
    if (event.target.id === 'hide-new-lobby') updateVisibility();
  });

  const key = 'meme-games.allow-agents';
  document.addEventListener('click', function (event) {
    const link = event.target.closest(links);
    if (!link || localStorage.getItem(key) === null) return;
    const url = new URL(link.href, location.href);
    url.searchParams.set('allow_agents', localStorage.getItem(key) === 'true' ? '1' : '0');
    link.href = url.toString();
  }, true);
}());
