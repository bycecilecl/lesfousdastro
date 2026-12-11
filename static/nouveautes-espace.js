/* Chaque chiffre appartient au membre connecté. Aucun état privé en stockage navigateur. */
(() => {
  "use strict";
  const menu = document.querySelector("[data-nouveautes-url]");
  if (!menu) return;
  const compteurs = {lunaisons: null, on_decortique: null};
  let enCours = false;
  let connecte = true;

  function afficher(donnees) {
    for (const rubrique of Object.keys(compteurs)) {
      const nombre = donnees[rubrique];
      if (!Number.isSafeInteger(nombre) || nombre < 0) continue;
      compteurs[rubrique] = nombre;
      for (const badge of menu.querySelectorAll(`[data-nouveautes="${rubrique}"]`)) {
        const libelle = nombre + (nombre === 1 ? " nouveauté à consulter" : " nouveautés à consulter");
        const texte = nombre > 99 ? "99+" : String(nombre);
        if (badge.textContent !== texte) badge.textContent = texte;
        badge.hidden = nombre === 0;
        badge.setAttribute("aria-label", libelle);
        badge.title = libelle;
      }
    }
    const total = Object.values(compteurs).reduce((somme, nombre) => somme + (nombre ?? 0), 0);
    const point = menu.querySelector("[data-nouveautes-total]");
    if (point) {
      point.hidden = total === 0;
      const libelle = total + (total === 1 ? " nouveauté dans ton espace" : " nouveautés dans ton espace");
      point.setAttribute("aria-label", libelle);
      point.title = libelle;
    }
  }

  async function actualiser() {
    if (document.hidden || enCours || !connecte) return;
    enCours = true;
    const controle = new AbortController();
    const delai = window.setTimeout(() => controle.abort(), 12000);
    try {
      const reponse = await fetch(menu.dataset.nouveautesUrl, {
        credentials: "same-origin", cache: "no-store", signal: controle.signal,
        headers: {Accept: "application/json"},
      });
      if (reponse.status === 401) { connecte = false; return; }
      if (!reponse.ok) return;
      afficher(await reponse.json());
    } catch (_) {
      // Une panne ne marque aucun contenu comme vu et conserve les derniers chiffres.
    } finally {
      window.clearTimeout(delai);
      enCours = false;
    }
  }

  actualiser();
  window.setInterval(actualiser, 60000);
  document.addEventListener("visibilitychange", actualiser);
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) actualiser();
  });
})();
