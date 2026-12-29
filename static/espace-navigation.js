/* Navigation mobile persistante et alertes réservées à l'admin. Aucun suivi externe. */
(() => {
  "use strict";
  const menu = document.querySelector("[data-espace-navigation]");
  if (!menu) return;
  const bureau = window.matchMedia("(min-width: 1100px)");
  const resume = menu.querySelector(":scope > summary");
  const entete = document.querySelector(".navbar");

  const dimensionner = () => {
    const cadreEntete = entete?.getBoundingClientRect();
    const hauteurEntete = Math.ceil(cadreEntete?.height || 64);
    const hauteurResume = Math.ceil(resume?.getBoundingClientRect().height || 64);
    menu.style.setProperty("--espace-bas-entete", `${Math.ceil(cadreEntete?.bottom ?? 96)}px`);
    menu.style.setProperty("--espace-hauteur-entete", `${hauteurEntete}px`);
    menu.style.setProperty("--espace-hauteur-resume", `${hauteurResume}px`);
  };
  const adapter = () => { menu.open = bureau.matches; dimensionner(); };
  adapter();
  bureau.addEventListener("change", adapter);
  window.addEventListener("resize", dimensionner, {passive: true});
  window.addEventListener("scroll", () => {
    if (bureau.matches) dimensionner();
  }, {passive: true});
  if (typeof ResizeObserver === "function") {
    const observer = new ResizeObserver(dimensionner);
    if (entete) observer.observe(entete);
    if (resume) observer.observe(resume);
  }
  menu.addEventListener("toggle", dimensionner);
  menu.addEventListener("click", event => {
    if (!bureau.matches && event.target.closest("a")) menu.open = false;
  });
  document.addEventListener("click", event => {
    if (!bureau.matches && menu.open && !menu.contains(event.target)) menu.open = false;
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && !bureau.matches && menu.open) {
      event.preventDefault();
      menu.open = false;
      resume?.focus();
    }
  });
  window.addEventListener("pagehide", () => { if (!bureau.matches) menu.open = false; });
  window.addEventListener("pageshow", event => { if (event.persisted) adapter(); });

  const notifications = menu.querySelector("[data-notifications-url]");
  if (!notifications) return;
  let enCours = false;
  const afficherCompteur = (selecteur, nombre, singulier, pluriel) => {
    if (!Number.isSafeInteger(nombre) || nombre < 0) return;
    const libelle = `${nombre} ${nombre === 1 ? singulier : pluriel}`;
    for (const badge of menu.querySelectorAll(selecteur)) {
      const texte = nombre > 99 ? "99+" : String(nombre);
      if (badge.textContent !== texte) badge.textContent = texte;
      badge.hidden = nombre === 0;
      badge.setAttribute("aria-label", libelle);
      badge.title = libelle;
    }
  };
  const actualiser = async () => {
    if (document.hidden || enCours) return;
    enCours = true;
    const controle = new AbortController();
    const delai = window.setTimeout(() => controle.abort(), 12000);
    try {
      const reponse = await fetch(notifications.dataset.notificationsUrl, {
        credentials: "same-origin", cache: "no-store", signal: controle.signal,
        headers: {Accept: "application/json"},
      });
      if (!reponse.ok || reponse.redirected) return;
      const donnees = await reponse.json();
      afficherCompteur("[data-notifications-count]", donnees.non_lues,
        "notification non lue", "notifications non lues");
      afficherCompteur("[data-retours-beta-count]", donnees.retours_beta,
        "retour bêta non lu", "retours bêta non lus");
    } catch (_) {
      // Conserver les derniers compteurs et tous les liens si le réseau coupe.
    } finally {
      window.clearTimeout(delai);
      enCours = false;
    }
  };
  window.setInterval(actualiser, 60000);
  document.addEventListener("visibilitychange", actualiser);
  window.addEventListener("pageshow", event => { if (event.persisted) actualiser(); });
})();
