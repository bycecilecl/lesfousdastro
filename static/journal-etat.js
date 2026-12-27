(() => {
  const carte = document.querySelector('[data-etat-jour]');
  if (!carte) return;
  const formulaire = carte.querySelector('[data-etat-form]');
  const effacer = carte.querySelector('[data-etat-effacer]');
  const choisirDate = carte.querySelector('[data-etat-choisir-date]');
  const dateChoisie = choisirDate.querySelector('input[type="date"]');
  const statut = carte.querySelector('[data-etat-status]');
  let enCours = false, modifie = false, demandeEnCours = null;
  const annoncer = (message, erreur = false) => {
    statut.textContent = message;
    statut.classList.toggle('etat-jour-status--error', erreur);
  };
  const afficher = etat => {
    carte.querySelectorAll('[data-etat-date]').forEach(champ => { champ.value = etat.jour; });
    dateChoisie.value = etat.jour;
    dateChoisie.max = etat.aujourd_hui;
    const date = carte.querySelector('[data-etat-date-libelle]');
    date.textContent = etat.date_libelle;
    date.dateTime = etat.jour;
    carte.querySelector('[data-etat-titre]').textContent = etat.est_aujourdhui
      ? 'Comment je me sens aujourd’hui ?' : 'Comment je me sentais ce jour-là ?';
    formulaire.querySelectorAll('input[name="niveau"]').forEach(radio => { radio.checked = Number(radio.value) === etat.niveau; });
    effacer.hidden = !etat.existe;
    carte.querySelector('[data-etat-save]').textContent = etat.existe ? 'Enregistrer les changements' : 'Enregistrer mon état';
    modifie = false;
  };
  const executerDemande = async (url, options, mode) => {
    if (enCours) return false;
    enCours = true;
    carte.setAttribute('aria-busy', 'true');
    carte.querySelectorAll('input,textarea,button').forEach(champ => { champ.disabled = true; });
    const controle = new AbortController();
    const delai = setTimeout(() => controle.abort(), 15000);
    try {
      const reponse = await fetch(url, {...options, credentials:'same-origin', cache:'no-store',
        headers:{Accept:'application/json'}, signal:controle.signal});
      if (reponse.redirected || reponse.status === 401) throw new Error('Reconnecte-toi à ton espace pour retrouver ton journal.');
      let data;
      try { data = await reponse.json(); }
      catch (_) { throw new Error('La réponse n’a pas pu être confirmée. Tes choix restent affichés ; recharge la page si nécessaire.'); }
      if (!reponse.ok || !data.ok) throw new Error(data.erreur || 'La demande n’a pas abouti. Tu peux réessayer.');
      afficher(data.etat);
      annoncer(mode === 'effacer' ? 'Cet état a été effacé. Tes notes sont conservées.'
        : mode === 'lire' ? (data.etat.existe ? 'Voici ton état pour cette journée.' : 'Aucun état renseigné pour cette journée.')
        : `Ton état du ${data.etat.date_libelle} est enregistré.`);
      return true;
    } catch (erreur) {
      if (mode === 'lire') dateChoisie.value = formulaire.querySelector('[data-etat-date]').value;
      annoncer(erreur.name === 'AbortError' ? 'La réponse prend trop de temps. L’enregistrement n’est pas confirmé ; tes choix restent affichés.' : erreur.message, true);
      return false;
    } finally {
      clearTimeout(delai);
      carte.querySelectorAll('input,textarea,button').forEach(champ => { champ.disabled = false; });
      carte.setAttribute('aria-busy', 'false');
      enCours = false;
    }
  };
  const demander = (url, options, mode) => {
    if (!demandeEnCours) {
      demandeEnCours = executerDemande(url, options, mode).finally(() => { demandeEnCours = null; });
    }
    return demandeEnCours;
  };
  formulaire.addEventListener('input', () => { modifie = true; });
  formulaire.addEventListener('change', () => { modifie = true; });
  formulaire.addEventListener('submit', event => {
    event.preventDefault();
    if (!enCours) demander(formulaire.action, {method:'POST', body:new URLSearchParams(new FormData(formulaire))}, 'enregistrer');
  });
  effacer.addEventListener('submit', event => {
    event.preventDefault();
    if (!enCours) demander(effacer.action, {method:'POST', body:new URLSearchParams(new FormData(effacer))}, 'effacer');
  });
  choisirDate.addEventListener('submit', event => {
    event.preventDefault();
    if (enCours) return;
    if (modifie && !window.confirm('Tes changements ne sont pas enregistrés. Changer de jour ?')) return;
    const url = new URL(choisirDate.action, window.location.href);
    url.searchParams.set('date', dateChoisie.value);
    demander(url, {method:'GET'}, 'lire');
  });
  const journal = document.getElementById('journal-ecriture');
  if (journal) {
    let sauvegardeJournal = false, transmettreJournal = false;
    journal.addEventListener('submit', async event => {
      if (transmettreJournal || (!modifie && !demandeEnCours)) return;
      // Capture : journal.js voit que l'envoi est retenu et garde sa protection du texte.
      event.preventDefault();
      if (sauvegardeJournal) return;
      sauvegardeJournal = true;
      const bouton = event.submitter;
      const boutons = Array.from(journal.querySelectorAll('button[type="submit"],input[type="submit"]'));
      const desactives = boutons.map(champ => champ.disabled);
      boutons.forEach(champ => { champ.disabled = true; });
      journal.setAttribute('aria-busy', 'true');
      let pret = false;
      try {
        // Réutiliser la sauvegarde déjà engagée ; aucun second POST en cas de double clic.
        if (demandeEnCours) {
          const confirmee = await demandeEnCours;
          if (!confirmee) {
            annoncer(`${statut.textContent} Ton journal n’a pas été envoyé ; ton texte reste sur cette page.`, true);
            carte.scrollIntoView({block:'nearest', behavior:'smooth'});
            return;
          }
        }
        if (modifie) {
          if (!formulaire.reportValidity()) return;
          const corps = new URLSearchParams(new FormData(formulaire));
          annoncer('Enregistrement de ton humeur avant le journal…');
          const confirmee = await demander(formulaire.action, {method:'POST', body:corps}, 'enregistrer');
          if (!confirmee) {
            annoncer(`${statut.textContent} Ton journal n’a pas été envoyé ; ton texte reste sur cette page.`, true);
            carte.scrollIntoView({block:'nearest', behavior:'smooth'});
            return;
          }
        }
        pret = !modifie;
      } catch (_) {
        annoncer('La sauvegarde n’a pas pu être confirmée. Ton journal n’a pas été envoyé ; ton texte reste sur cette page.', true);
      } finally {
        boutons.forEach((champ, position) => { champ.disabled = desactives[position]; });
        journal.removeAttribute('aria-busy');
        sauvegardeJournal = false;
      }
      if (pret) {
        transmettreJournal = true;
        try {
          // Conserver le bouton choisi, y compris « Enregistrer et ouvrir le décodage ».
          if (bouton && bouton.form === journal) journal.requestSubmit(bouton);
          else journal.requestSubmit();
        } catch (_) {
          annoncer('Ton journal n’a pas pu être envoyé ; ton texte reste sur cette page. Tu peux réessayer.', true);
        } finally {
          transmettreJournal = false;
        }
      }
    }, true);
  }
  window.addEventListener('beforeunload', event => {
    if (!modifie) return;
    event.preventDefault();
    event.returnValue = '';
  });
})();
