(() => {
  const panneau = document.querySelector('[data-journal-transits]');
  if (!panneau) return;
  const jour = panneau.querySelector('[data-journal-transits-date]');
  const heure = panneau.querySelector('[data-journal-transits-heure]');
  const libelle = panneau.querySelector('[data-journal-transits-date-label]');
  const statut = panneau.querySelector('[data-journal-transits-status]');
  const resultat = panneau.querySelector('[data-journal-transits-resultat]');
  const carte = panneau.querySelector('[data-journal-transits-carte]');
  const debut = document.getElementById('date_observation');
  const fin = document.getElementById('date_fin_periode');
  const type = document.getElementById('type_entree');
  const enCours = document.getElementById('toujours_en_cours');
  let controle = null, version = 0, derniereLecture = '';
  const element = (tag, texte, classe) => {
    const noeud = document.createElement(tag);
    if (texte !== undefined) noeud.textContent = texte;
    if (classe) noeud.className = classe;
    return noeud;
  };
  const annoncer = (texte, erreur = false) => {
    statut.textContent = texte;
    statut.dataset.erreur = erreur ? 'oui' : 'non';
  };
  const actualiserLibelle = () => { libelle.textContent = jour.value ? '· ' + jour.value.split('-').reverse().join('.') : ''; };
  const invalider = () => {
    version += 1;
    controle?.abort();
    resultat.replaceChildren();
    carte.hidden = true;
    derniereLecture = '';
    panneau.removeAttribute('aria-busy');
    annoncer('');
  };
  const lire = async () => {
    if (!panneau.open || !jour.reportValidity() || !heure.reportValidity()) return;
    const cle = jour.value + 'T' + heure.value;
    if (cle === derniereLecture) return;
    invalider();
    const attente = version;
    const demande = new AbortController();
    controle = demande;
    const delai = setTimeout(() => demande.abort(), 20000);
    panneau.setAttribute('aria-busy', 'true');
    annoncer('Calcul des transits…');
    try {
      const url = new URL(panneau.dataset.endpoint, window.location.href);
      url.searchParams.set('date', jour.value);
      url.searchParams.set('heure', heure.value);
      const reponse = await fetch(url, {credentials:'same-origin', cache:'no-store', headers:{Accept:'application/json'}, signal:demande.signal});
      if (attente !== version) return;
      if (reponse.redirected || reponse.status === 401) throw new Error('Reconnecte-toi à ton espace pour voir tes transits.');
      let donnees;
      try { donnees = await reponse.json(); }
      catch (_) { throw new Error('Le calcul n’a pas pu être confirmé. Tu peux réessayer ; ta note reste affichée.'); }
      if (attente !== version) return;
      if (!reponse.ok || !donnees.ok) throw new Error(donnees.erreur || 'Les transits ne sont pas disponibles pour le moment.');
      const cartes = donnees.groupes.map(groupe => {
        const bloc = element('section', undefined, 'journal-transits-planete');
        bloc.append(element('h3', groupe.planete + (groupe.maison ? ' · maison ' + groupe.maison : '')));
        bloc.append(element('p', groupe.position + (groupe.retrograde ? ' · rétrograde' : '')));
        if (groupe.aspects.length) {
          const liste = element('ul');
          groupe.aspects.forEach(aspect => liste.append(element('li', aspect.libelle + ' · orbe ' + aspect.orbe)));
          bloc.append(liste);
        } else bloc.append(element('p', 'Aucun aspect retenu aux orbes de la carte.'));
        return bloc;
      });
      cartes.push(element('p', 'Orbes : ' + donnees.orbes.map(a => a.nom + ' ' + a.orbe + '°').join(' · '), 'journal-transits-orbes'));
      resultat.replaceChildren(...cartes);
      const urlCarte = new URL(panneau.dataset.carte, window.location.href);
      urlCarte.searchParams.set('instant', donnees.instant);
      carte.href = urlCarte.pathname + urlCarte.search;
      carte.hidden = false;
      annoncer(`${donnees.nombre_aspects} aspect(s) · ${donnees.date_libelle} à ${donnees.heure} · ${donnees.fuseau}.`);
      derniereLecture = cle;
    } catch (erreur) {
      if (attente === version) annoncer(erreur.name === 'AbortError' ? 'Le calcul prend trop de temps. Tu peux réessayer ; ta note reste affichée.' : erreur.message, true);
    } finally {
      clearTimeout(delai);
      if (attente === version) panneau.removeAttribute('aria-busy');
    }
  };
  const suivreNote = () => {
    const dateDebut = debut?.value || panneau.dataset.date;
    const periode = type ? type.value === 'periode' : panneau.dataset.periode === 'oui';
    let dateFin = fin ? fin.value : panneau.dataset.fin;
    if (periode && (enCours?.checked || !dateFin)) {
      const locale = panneau.dataset.aujourdhui || dateDebut;
      dateFin = locale > dateDebut ? locale : dateDebut;
    }
    jour.min = dateDebut || '1900-01-01';
    jour.max = periode ? (dateFin || dateDebut) : dateDebut;
    jour.readOnly = !periode;
    if (!periode || !jour.value || jour.value < jour.min || jour.value > jour.max) jour.value = dateDebut;
    actualiserLibelle();
    invalider();
    if (panneau.open) lire();
  };
  [debut, fin, type, enCours].filter(Boolean).forEach(champ => champ.addEventListener('change', suivreNote));
  [jour, heure].forEach(champ => champ.addEventListener('change', () => { actualiserLibelle(); invalider(); lire(); }));
  panneau.querySelector('[data-journal-transits-actualiser]').addEventListener('click', () => { derniereLecture = ''; lire(); });
  panneau.addEventListener('toggle', () => { if (panneau.open) lire(); });
  suivreNote();
})();
