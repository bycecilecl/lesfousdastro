document.querySelectorAll('[data-mot-reponses]').forEach(racine => {
  if (racine.dataset.initialise === 'oui') return;
  racine.dataset.initialise = 'oui';
  const liste = racine.querySelector('[data-mot-list]');
  if (!liste) return;
  const formulaire = racine.querySelector('[data-mot-form]');
  const texte = formulaire?.querySelector('textarea');
  const ancien = racine.querySelector('[data-mot-avant]');
  const statut = racine.querySelector('[data-mot-status]');
  const csrf = formulaire?.querySelector('[name="csrf_token"]').value || racine.querySelector('[data-mot-retirer] [name="csrf_token"]')?.value;
  let enCours = false, modifie = Boolean(texte?.value.trim());
  const annoncer = (message, erreur = false) => {
    statut.textContent = message;
    statut.classList.toggle('mot-reponses-status--error', erreur);
  };
  const creer = reponse => {
    const ligne = document.createElement('li');
    ligne.dataset.motReponseId = String(reponse.id);
    const meta = document.createElement('div'); meta.className = 'mot-reponse-meta';
    const nom = document.createElement('strong'); nom.textContent = reponse.auteur.pseudo;
    if (reponse.auteur.profil_url) { const lien = document.createElement('a'); lien.className = 'membre-identite-link'; lien.href = reponse.auteur.profil_url; lien.append(nom); meta.append(lien); } else meta.append(nom);
    if (reponse.auteur.creatrice) {
      const badge = document.createElement('span'); badge.className = 'mot-reponse-badge'; badge.textContent = 'Admin'; meta.append(badge);
    }
    const date = document.createElement('time'); date.dateTime = reponse.date_iso; date.title = 'Heure de Paris'; date.textContent = reponse.date_libelle; meta.append(date);
    const contenu = document.createElement('p'); contenu.className = 'mot-reponse-text'; contenu.textContent = reponse.texte;
    ligne.append(meta, contenu);
    if (reponse.retrait_url && csrf) {
      const form = document.createElement('form'); form.method = 'post'; form.action = reponse.retrait_url; form.dataset.motRetirer = '';
      for (const [cle, valeur] of Object.entries({csrf_token:csrf, vue:racine.dataset.vue})) {
        const champ = document.createElement('input'); champ.type = 'hidden'; champ.name = cle; champ.value = valeur; form.append(champ);
      }
      const bouton = document.createElement('button'); bouton.type = 'submit'; bouton.textContent = 'Retirer cette réponse'; form.append(bouton); ligne.append(form);
    }
    return ligne;
  };
  const afficher = (discussion, ajouterAvant = false) => {
    racine.querySelector('[data-mot-count]').textContent = discussion.nombre;
    racine.querySelector('[data-mot-empty]').hidden = discussion.nombre !== 0;
    ancien.dataset.motAvant = discussion.avant || '';
    ancien.hidden = !discussion.avant;
    const lienAnciens = new URL(ancien.href, window.location.href);
    if (discussion.avant) lienAnciens.searchParams.set('avant', discussion.avant); else lienAnciens.searchParams.delete('avant');
    ancien.href = lienAnciens.href;
    const fragment = document.createDocumentFragment();
    const connus = new Set(ajouterAvant ? Array.from(liste.children, ligne => ligne.dataset.motReponseId) : []);
    for (const reponse of discussion.reponses) if (!connus.has(String(reponse.id))) fragment.append(creer(reponse));
    if (ajouterAvant) liste.prepend(fragment); else liste.replaceChildren(fragment);
    if (formulaire) {
      racine.querySelector('[data-mot-moi]').textContent = discussion.moi.pseudo;
    }
  };
  const demander = async (url, options, mode) => {
    if (enCours) return;
    enCours = true;
    racine.setAttribute('aria-busy', 'true');
    racine.querySelectorAll('button,textarea').forEach(element => { element.disabled = true; });
    const controle = new AbortController();
    const delai = setTimeout(() => controle.abort(), 15000);
    try {
      const reponse = await fetch(url, {...options, credentials:'same-origin', cache:'no-store', headers:{Accept:'application/json'}, signal:controle.signal});
      if (reponse.redirected || reponse.status === 401) throw new Error('Reconnecte-toi pour retrouver les réponses.');
      let data;
      try { data = await reponse.json(); } catch (_) { throw new Error('La réponse du serveur n’est pas confirmée. Ton texte reste affiché.'); }
      if (!reponse.ok || !data.ok) {
        if (data.nonce && formulaire) formulaire.elements.nonce.value = data.nonce;
        throw new Error(data.erreur || 'La demande n’a pas abouti. Tu peux réessayer.');
      }
      afficher(data.discussion, mode === 'anciens');
      if (mode === 'publier' && texte) {
        formulaire.elements.nonce.value = data.discussion.nonce;
        texte.value = ''; modifie = false;
      }
      annoncer(mode === 'publier' ? 'Ta réponse est publiée.' : mode === 'retirer' ? 'La réponse a été retirée.' : 'Les réponses sont à jour.');
    } catch (erreur) {
      annoncer(erreur.name === 'AbortError' ? 'L’enregistrement n’est pas confirmé. Ton texte reste affiché ; actualise les réponses avant de réessayer.' : erreur.message, true);
    } finally {
      clearTimeout(delai);
      racine.querySelectorAll('button,textarea').forEach(element => { element.disabled = false; });
      racine.setAttribute('aria-busy', 'false');
      enCours = false;
    }
  };
  const lire = mode => {
    const url = new URL(racine.dataset.url, window.location.href); url.searchParams.set('vue', racine.dataset.vue);
    if (mode === 'anciens' && ancien.dataset.motAvant) url.searchParams.set('avant', ancien.dataset.motAvant);
    demander(url, {method:'GET'}, mode);
  };
  racine.addEventListener('submit', event => {
    const form = event.target;
    if (!form.matches('[data-mot-form], [data-mot-retirer]')) return;
    event.preventDefault();
    if (!enCours) demander(form.action, {method:'POST', body:new URLSearchParams(new FormData(form))}, form.matches('[data-mot-form]') ? 'publier' : 'retirer');
  });
  racine.querySelector('[data-mot-refresh]').addEventListener('click', event => { event.preventDefault(); lire('actualiser'); });
  ancien.addEventListener('click', event => { event.preventDefault(); if (!ancien.hidden) lire('anciens'); });
  if (texte) texte.addEventListener('input', () => { modifie = Boolean(texte.value.trim()); });
  window.addEventListener('beforeunload', event => {
    if (!modifie) return;
    event.preventDefault(); event.returnValue = '';
  });
});
