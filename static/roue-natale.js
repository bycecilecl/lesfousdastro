/* Carte privée : filtres d'affichage uniquement, aucun appel réseau ni stockage. */
(() => {
  "use strict";
  document.querySelectorAll("[data-roue]").forEach(root => {
    const controles = root.querySelector("[data-roue-controles]");
    if (!controles) return;
    const transits = root.dataset.mode === "transits";
    const points = [...root.querySelectorAll("[data-roue-point]")];
    const aspects = [...root.querySelectorAll("[data-roue-aspect]")];
    const lignes = [...root.querySelectorAll("[data-roue-ligne]")];
    const aide = root.querySelector("[data-roue-selection]");
    const effacer = root.querySelector("[data-roue-effacer]");
    const zoom = root.querySelector("[data-roue-zoom]");
    const choixTraits = root.querySelector("[data-roue-traits-choix]");
    let selection = null;
    let aspectChoisi = null;

    function surligne(element) {
      if (aspectChoisi !== null) return element.dataset.aspectId === aspectChoisi;
      if (!selection) return false;
      if (!transits) return [element.dataset.source, element.dataset.cible].includes(selection.code);
      return (selection.couche === "transit" ? element.dataset.source : element.dataset.cible) === selection.code;
    }

    function actualiserSurlignage() {
      const actif = Boolean(selection || aspectChoisi !== null);
      aspects.forEach(element => {
        element.classList.toggle("is-highlighted", actif && surligne(element));
        element.classList.toggle("is-dimmed", actif && !surligne(element));
      });
      lignes.forEach(element => element.classList.toggle("is-reading-selected", actif && surligne(element)));
      points.forEach(point => {
        const choisi = Boolean(selection && point.dataset.code === selection.code && point.dataset.couche === selection.couche);
        point.classList.toggle("is-selected", choisi);
        point.setAttribute("aria-pressed", String(choisi));
      });
      if (effacer) effacer.hidden = !actif;
    }

    function nettoyerSelection() {
      selection = null;
      aspectChoisi = null;
      if (aide) aide.textContent = "Sélectionne une planète pour retrouver ses aspects.";
      actualiserSurlignage();
    }

    function filtrer() {
      const planetes = new Set([...root.querySelectorAll("[data-roue-planete]:checked")].map(input => input.value));
      const genres = new Set([...root.querySelectorAll("[data-roue-genre]:checked")].map(input => input.value));
      const angles = new Set(["as", "dc", "mc", "fc"]);
      points.forEach(point => {
        const visible = (transits && point.dataset.couche === "natal") || planetes.has(point.dataset.code);
        point.classList.toggle("is-hidden", !visible);
      });
      function visible(element) {
        return genres.has(element.dataset.genre)
          && (planetes.has(element.dataset.source) || (!transits && angles.has(element.dataset.source)))
          && (transits || planetes.has(element.dataset.cible) || angles.has(element.dataset.cible));
      }
      aspects.forEach(element => element.classList.toggle("is-hidden", !visible(element)));
      lignes.forEach(element => element.classList.toggle("is-hidden", !visible(element)));
      root.querySelectorAll("[data-roue-groupe]").forEach(groupe => {
        const nombre = [...groupe.querySelectorAll("[data-roue-ligne]")].filter(visible).length;
        groupe.classList.toggle("is-hidden", nombre === 0);
        const compteur = groupe.querySelector("[data-roue-groupe-nombre]");
        if (compteur) compteur.textContent = String(nombre);
      });
      root.querySelectorAll("[data-roue-rubrique]").forEach(rubrique => {
        const groupes = [...rubrique.querySelectorAll("[data-roue-groupe]")];
        rubrique.classList.toggle("is-hidden", !groupes.some(groupe => !groupe.classList.contains("is-hidden")));
      });
      const nombre = lignes.filter(visible).length;
      const compteur = root.querySelector("[data-roue-nombre-aspects]");
      const aucun = root.querySelector("[data-roue-aucun]");
      if (compteur) compteur.textContent = `(${nombre})`;
      if (aucun) aucun.hidden = nombre !== 0;
      if (selection && !(transits && selection.couche === "natal") && !planetes.has(selection.code)) nettoyerSelection();
      if (aspectChoisi !== null && !lignes.some(ligne => ligne.dataset.aspectId === aspectChoisi && visible(ligne))) nettoyerSelection();
      actualiserSurlignage();
    }

    function choisirPoint(point) {
      if (selection && selection.code === point.dataset.code && selection.couche === point.dataset.couche) {
        nettoyerSelection();
        return;
      }
      selection = { code: point.dataset.code, couche: point.dataset.couche };
      aspectChoisi = null;
      if (aide) aide.textContent = point.dataset.libelle;
      actualiserSurlignage();
    }

    function ouvrirLecture(aspect) {
      const ligne = lignes.find(element => element.dataset.aspectId === aspect.dataset.aspectId);
      if (!ligne || ligne.classList.contains("is-hidden")) return;
      selection = null;
      aspectChoisi = aspect.dataset.aspectId;
      if (aide) aide.textContent = aspect.querySelector("title")?.textContent || "Transit sélectionné";
      for (let parent = ligne.parentElement; parent && root.contains(parent); parent = parent.parentElement) {
        if (parent.tagName === "DETAILS") parent.open = true;
      }
      const interpretation = ligne.querySelector(".transit-interpretation");
      if (interpretation) interpretation.open = true;
      actualiserSurlignage();
      ligne.setAttribute("tabindex", "-1");
      ligne.focus({ preventScroll: true });
      ligne.scrollIntoView({ block: "start" });
    }

    root.addEventListener("click", event => {
      const point = event.target.closest("[data-roue-point]");
      if (point && root.contains(point)) choisirPoint(point);
      const lecture = event.target.closest("[data-roue-lire]");
      if (lecture && root.contains(lecture)) ouvrirLecture(lecture);
      const bouton = event.target.closest("[data-roue-voir-aspect]");
      if (bouton && root.contains(bouton)) {
        selection = null;
        aspectChoisi = bouton.dataset.aspectId;
        if (aide) aide.textContent = bouton.dataset.libelle;
        if (choixTraits) choixTraits.checked = true;
        root.querySelector("[data-roue-traits]")?.classList.remove("is-hidden");
        actualiserSurlignage();
        root.querySelector(".roue-viewport")?.focus({ preventScroll: true });
        root.querySelector(".roue-viewport")?.scrollIntoView({ block: "nearest" });
      }
    });
    root.addEventListener("keydown", event => {
      const point = event.target.closest("[data-roue-point]");
      if (point && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault();
        choisirPoint(point);
      }
      const lecture = event.target.closest("[data-roue-lire]");
      if (lecture && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault();
        ouvrirLecture(lecture);
      }
      if (event.key === "Escape") nettoyerSelection();
    });
    controles.addEventListener("change", event => {
      if (event.target.matches("[data-roue-planete], [data-roue-genre]")) filtrer();
      if (event.target.matches("[data-roue-maisons-choix]")) root.querySelector("[data-roue-maisons]")?.classList.toggle("is-hidden", !event.target.checked);
      if (event.target.matches("[data-roue-traits-choix]")) root.querySelector("[data-roue-traits]")?.classList.toggle("is-hidden", !event.target.checked);
      if (event.target.matches("[data-roue-degres-choix]")) root.querySelectorAll("[data-roue-degre]").forEach(element => element.classList.toggle("is-hidden", !event.target.checked));
    });
    effacer?.addEventListener("click", nettoyerSelection);
    zoom?.addEventListener("click", () => {
      const agrandie = root.classList.toggle("is-expanded");
      zoom.setAttribute("aria-pressed", String(agrandie));
      zoom.textContent = agrandie ? "Réduire la carte" : "Agrandir la carte";
    });
    controles.hidden = false;
    if (zoom) zoom.hidden = false;
    root.querySelectorAll("[data-roue-voir-aspect]").forEach(bouton => { bouton.hidden = false; });
    filtrer();
  });
})();
