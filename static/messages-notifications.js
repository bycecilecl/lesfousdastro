(() => {
  const lien = document.querySelector('[data-messages-url]');
  if (!lien) return;
  const menu = lien.closest('.espace-navigation');
  let enCours = false;
  const actualiser = async () => {
    if (document.hidden || enCours) return;
    enCours = true;
    const controle = new AbortController();
    const delai = setTimeout(() => controle.abort(), 15000);
    try {
      const reponse = await fetch(lien.dataset.messagesUrl, {
        credentials:'same-origin', cache:'no-store', headers:{Accept:'application/json'}, signal:controle.signal
      });
      if (!reponse.ok || reponse.redirected) return;
      const data = await reponse.json();
      if (!Number.isSafeInteger(data.non_lus) || data.non_lus < 0) return;
      menu.querySelectorAll('[data-messages-count], [data-messages-summary]').forEach(badge => {
        badge.textContent = badge.hasAttribute('data-messages-summary')
          ? `${data.non_lus} message${data.non_lus === 1 ? '' : 's'}` : String(data.non_lus);
        badge.hidden = data.non_lus === 0;
        badge.setAttribute('aria-label', `${data.non_lus} message${data.non_lus === 1 ? '' : 's'} non lu${data.non_lus === 1 ? '' : 's'}`);
      });
    } catch (_) { /* Le lien reste accessible si l'actualisation est interrompue. */ }
    finally { clearTimeout(delai); enCours = false; }
  };
  window.setInterval(actualiser, 60000);
  document.addEventListener('visibilitychange', actualiser);
  window.addEventListener('pageshow', event => { if (event.persisted) actualiser(); });
})();
