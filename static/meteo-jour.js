(() => {
  const card = document.querySelector('[data-weather]');
  if (!card || !['nouvelle', 'en_cours'].includes(card.dataset.etat)) return;
  const texte = card.querySelector('[data-weather-texte]');
  const texteJour = card.querySelector('[data-weather-jour]');
  const fond = card.querySelector('[data-weather-fond]');
  const texteFond = card.querySelector('[data-weather-fond-texte]');
  const statut = card.querySelector('[data-weather-status]');
  const date = card.querySelector('[data-weather-date]');
  const journal = card.querySelector('[data-weather-journal]');
  const lienJournal = card.querySelector('[data-weather-journal-link]');
  let demarre = false, ferme = false, minuteur = null, lectures = 0;
  const messages = {
    nouvelle: 'Une nouvelle journée a commencé. Recharge ton espace pour retrouver sa météo.',
    en_cours: 'Je regarde ce que ton ciel mijote…',
    profil: 'Complète ton thème natal pour retrouver ta météo personnelle.',
    profil_modifie: 'Tes informations ont changé. Une nouvelle météo sera préparée demain.',
    indisponible: 'Ta météo n’a pas pu être préparée aujourd’hui. Ton calendrier reste accessible.'
  };
  const afficher = data => {
    if (data.visible === false) { card.hidden = true; return false; }
    const pret = data.etat === 'generee' && typeof data.texte === 'string';
    texteJour.textContent = pret ? (data.texte_jour ?? data.texte) : '';
    texteFond.textContent = pret ? (data.texte_fond || '') : '';
    fond.hidden = !pret || !data.texte_fond;
    texte.hidden = !pret;
    if (journal && lienJournal) {
      journal.hidden = !pret || !data.journal_url;
      if (!journal.hidden) lienJournal.href = data.journal_url;
    }
    statut.hidden = pret;
    statut.textContent = messages[data.etat] || messages.indisponible;
    card.setAttribute('aria-busy', String(data.etat === 'en_cours'));
    if (date && data.date_libelle) date.textContent = data.date_libelle;
    return data.etat === 'en_cours';
  };
  const lire = async methode => {
    const controle = new AbortController();
    const delai = setTimeout(() => controle.abort(), methode === 'POST' ? 45000 : 15000);
    try {
      const options = {method:methode, headers:{Accept:'application/json'}, cache:'no-store', signal:controle.signal};
      if (methode === 'POST') options.body = new URLSearchParams({csrf_token:card.dataset.csrf});
      const reponse = await fetch(card.dataset.url, options);
      if (reponse.redirected || reponse.status === 401 || reponse.status === 403) {
        ferme = true;
        throw new Error('Retrouve ta météo après reconnexion à ton espace abonné.');
      }
      const data = await reponse.json();
      if (!reponse.ok) throw new Error(messages.indisponible);
      return data;
    } finally { clearTimeout(delai); }
  };
  const planifier = () => {
    if (ferme) return;
    if (lectures >= 36) { afficher({etat:'indisponible'}); return; }
    clearTimeout(minuteur);
    minuteur = setTimeout(actualiser, 5000);
  };
  const actualiser = async () => {
    if (ferme) return;
    if (document.hidden) { planifier(); return; }
    lectures += 1;
    try { if (afficher(await lire('GET'))) planifier(); }
    catch (erreur) {
      if (ferme) { statut.textContent = erreur.message; card.setAttribute('aria-busy', 'false'); }
      else planifier();
    }
  };
  const commencer = async () => {
    if (demarre || document.hidden || ferme) return;
    demarre = true;
    if (card.dataset.etat === 'en_cours') { actualiser(); return; }
    try { if (afficher(await lire('POST'))) planifier(); }
    catch (erreur) {
      // Une réponse perdue ne doit jamais provoquer un second POST ni un second appel IA.
      if (ferme) { statut.textContent = erreur.message; card.setAttribute('aria-busy', 'false'); }
      else planifier();
    }
  };
  document.addEventListener('visibilitychange', () => { if (!document.hidden) commencer(); });
  window.addEventListener('pagehide', () => { ferme = true; clearTimeout(minuteur); });
  window.addEventListener('pageshow', event => {
    if (event.persisted) { ferme = false; lectures = 0; demarre = true; actualiser(); }
  });
  commencer();
})();
