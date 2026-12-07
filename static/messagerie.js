(() => {
  const formulaire = document.querySelector('[data-message-form]');
  if (!formulaire) return;
  const bouton = formulaire.querySelector('button[type="submit"]');
  let envoi = false;
  formulaire.addEventListener('submit', event => {
    if (envoi) { event.preventDefault(); return; }
    envoi = true;
    bouton.disabled = true;
    bouton.textContent = 'Envoi en cours…';
  });
  window.addEventListener('pageshow', () => {
    envoi = false;
    bouton.disabled = false;
    bouton.textContent = 'Envoyer le message';
  });
})();
