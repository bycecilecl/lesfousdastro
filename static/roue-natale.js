/* Carte privée : sélection et filtres d'affichage, sans requête ni stockage. */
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
    const contexte = root.querySelector("[data-roue-contexte-selection]");
    const effacer = root.querySelector("[data-roue-effacer]");
    const basculer = root.querySelector("[data-roue-basculer]");
    const lireSelection = root.querySelector("[data-roue-lire-selection]");
    const zoom = root.querySelector("[data-roue-zoom]");
    const choixTraits = root.querySelector("[data-roue-traits-choix]");
    let selection = null;
    let aspectChoisi = null;
    let libelleAspect = "";

    function correspondSelection(element) {
      if (aspectChoisi !== null) return element.dataset.aspectId === aspectChoisi;
      if (!selection) return true;
      if (!transits) return [element.dataset.source, element.dataset.cible].includes(selection.code);
      // N : la planète natale reçoit le transit. T : la planète est transitante.
      return (selection.couche === "transit" ? element.dataset.source : element.dataset.cible) === selection.code;
    }

    function annulerEtat() {
      selection = null;
      aspectChoisi = null;
      libelleAspect = "";
    }

    function appliquerFiltres({ ouvrirGroupes = false } = {}) {
      const planetes = new Set([...root.querySelectorAll("[data-roue-planete]:checked")].map(input => input.value));
      const genres = new Set([...root.querySelectorAll("[data-roue-genre]:checked")].map(input => input.value));
      const angles = new Set(["as", "dc", "mc", "fc"]);
      function visibleBase(element) {
        return genres.has(element.dataset.genre)
          && (planetes.has(element.dataset.source) || (!transits && angles.has(element.dataset.source)))
          && (transits || planetes.has(element.dataset.cible) || angles.has(element.dataset.cible));
      }
      if (selection && !(transits && selection.couche === "natal") && !planetes.has(selection.code)) annulerEtat();
      if (aspectChoisi !== null && !aspects.some(element => element.dataset.aspectId === aspectChoisi && visibleBase(element))) annulerEtat();
      const actif = Boolean(selection || aspectChoisi !== null);
      points.forEach(point => {
        const visible = (transits && point.dataset.couche === "natal") || planetes.has(point.dataset.code);
        const choisi = Boolean(selection && point.dataset.code === selection.code && point.dataset.couche === selection.couche);
        point.classList.toggle("is-hidden", !visible);
        point.classList.toggle("is-selected", choisi);
        point.setAttribute("aria-pressed", String(choisi));
      });
      aspects.forEach(element => {
        const concerne = correspondSelection(element);
        element.classList.toggle("is-hidden", !visibleBase(element));
        element.classList.toggle("is-highlighted", actif && concerne);
        element.classList.toggle("is-dimmed", actif && !concerne);
      });
      lignes.forEach(element => {
        const concerne = correspondSelection(element);
        element.classList.toggle("is-hidden", !visibleBase(element) || !concerne);
        element.classList.toggle("is-reading-selected", actif && concerne);
      });
      root.querySelectorAll("[data-roue-groupe]").forEach(groupe => {
        const nombre = [...groupe.querySelectorAll("[data-roue-ligne]")].filter(element => !element.classList.contains("is-hidden")).length;
        groupe.classList.toggle("is-hidden", nombre === 0);
        const compteur = groupe.querySelector("[data-roue-groupe-nombre]");
        if (compteur) compteur.textContent = String(nombre);
        if (ouvrirGroupes && nombre > 0) groupe.open = true;
      });
      root.querySelectorAll("[data-roue-rubrique]").forEach(rubrique => {
        const groupes = [...rubrique.querySelectorAll("[data-roue-groupe]")];
        rubrique.classList.toggle("is-hidden", !groupes.some(groupe => !groupe.classList.contains("is-hidden")));
      });
      const totalSelection = aspects.filter(correspondSelection).length;
      const visibles = aspects.filter(element => visibleBase(element) && correspondSelection(element)).length;
      const compteur = root.querySelector("[data-roue-nombre-aspects]");
      const aucun = root.querySelector("[data-roue-aucun]");
      if (compteur) compteur.textContent = `(${visibles})`;
      let titre = "";
      let bilan = "";
      if (selection) {
        titre = transits
          ? (selection.couche === "transit"
            ? `Transits de ${selection.nom} sur ton thème natal`
            : `Transits reçus par ${selection.nom} dans ton thème natal`)
          : `Aspects de ${selection.nom} dans ton thème natal`;
        bilan = totalSelection === 0
          ? "Aucun aspect retenu aux orbes de cette carte."
          : visibles === 0
            ? "Les aspects correspondants sont masqués par tes filtres actuels."
            : `${visibles} aspect${visibles === 1 ? " affiché" : "s affichés"}.`;
        if (aide) aide.textContent = `${selection.libelle}. ${titre}. ${bilan}`;
      } else if (aspectChoisi !== null) {
        titre = libelleAspect;
        if (aide) aide.textContent = libelleAspect;
      } else if (aide) aide.textContent = transits
        ? "Sélectionne une planète pour retrouver ses aspects. N indique le natal ; T indique le transit."
        : "Sélectionne une planète pour retrouver ses aspects natals.";
      if (contexte) {
        contexte.hidden = !actif;
        contexte.textContent = `${titre}${titre ? ". " : ""}${bilan}`;
      }
      if (aucun) {
        aucun.hidden = visibles !== 0;
        aucun.textContent = selection
          ? `${titre}. ${bilan}`
          : "Aucun aspect ne correspond aux filtres sélectionnés. Tu peux choisir d’autres planètes ou types d’aspects.";
      }
      if (effacer) effacer.hidden = !actif;
      if (basculer) {
        basculer.hidden = !transits || !selection;
        basculer.textContent = selection
          ? (selection.couche === "natal" ? `Voir ${selection.nom} en transit` : `Voir ${selection.nom} dans mon thème natal`)
          : "";
      }
      if (lireSelection) {
        lireSelection.hidden = visibles === 0;
        lireSelection.textContent = selection
          ? (selection.couche === "natal" ? `Lire les transits reçus par ${selection.nom} ↓` : `Lire les transits de ${selection.nom} ↓`)
          : "Lire les interprétations ↓";
      }
    }

    function nettoyerSelection() {
      annulerEtat();
      appliquerFiltres();
    }

    function choisirPoint(point) {
      if (selection && selection.code === point.dataset.code && selection.couche === point.dataset.couche) {
        nettoyerSelection();
        return;
      }
      selection = { code: point.dataset.code, couche: point.dataset.couche,
                    nom: point.dataset.nom, libelle: point.dataset.libelle };
      aspectChoisi = null;
      libelleAspect = "";
      appliquerFiltres({ ouvrirGroupes: true });
    }

    function ouvrirLecture(aspect) {
      const ligne = lignes.find(element => element.dataset.aspectId === aspect.dataset.aspectId);
      if (!ligne) return;
      selection = null;
      aspectChoisi = aspect.dataset.aspectId;
      libelleAspect = aspect.querySelector("title")?.textContent || "Transit sélectionné";
      appliquerFiltres({ ouvrirGroupes: true });
      if (ligne.classList.contains("is-hidden")) return;
      for (let parent = ligne.parentElement; parent && root.contains(parent); parent = parent.parentElement) {
        if (parent.tagName === "DETAILS") parent.open = true;
      }
      const interpretation = ligne.querySelector(".transit-interpretation");
      if (interpretation) interpretation.open = true;
      ligne.setAttribute("tabindex", "-1");
      ligne.focus({ preventScroll: true });
      ligne.scrollIntoView({ block: "start" });
    }

    root.addEventListener("click", event => {
      const point = event.target.closest("[data-roue-point]");
      if (point && root.contains(point)) {
        choisirPoint(point);
        return;
      }
      const lecture = event.target.closest("[data-roue-lire]");
      if (lecture && root.contains(lecture)) {
        ouvrirLecture(lecture);
        return;
      }
      const bouton = event.target.closest("[data-roue-voir-aspect]");
      if (bouton && root.contains(bouton)) {
        selection = null;
        aspectChoisi = bouton.dataset.aspectId;
        libelleAspect = bouton.dataset.libelle;
        if (choixTraits) choixTraits.checked = true;
        root.querySelector("[data-roue-traits]")?.classList.remove("is-hidden");
        appliquerFiltres({ ouvrirGroupes: true });
        root.querySelector(".roue-viewport")?.focus({ preventScroll: true });
        root.querySelector(".roue-viewport")?.scrollIntoView({ block: "nearest" });
      }
    });
    root.addEventListener("keydown", event => {
      const point = event.target.closest("[data-roue-point]");
      if (point && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault();
        choisirPoint(point);
        return;
      }
      const lecture = event.target.closest("[data-roue-lire]");
      if (lecture && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault();
        ouvrirLecture(lecture);
      }
      if (event.key === "Escape") nettoyerSelection();
    });
    controles.addEventListener("change", event => {
      if (event.target.matches("[data-roue-planete], [data-roue-genre]")) appliquerFiltres();
      if (event.target.matches("[data-roue-maisons-choix]")) root.querySelector("[data-roue-maisons]")?.classList.toggle("is-hidden", !event.target.checked);
      if (event.target.matches("[data-roue-traits-choix]")) root.querySelector("[data-roue-traits]")?.classList.toggle("is-hidden", !event.target.checked);
      if (event.target.matches("[data-roue-degres-choix]")) root.querySelectorAll("[data-roue-degre]").forEach(element => element.classList.toggle("is-hidden", !event.target.checked));
    });
    effacer?.addEventListener("click", nettoyerSelection);
    basculer?.addEventListener("click", () => {
      if (!selection || !transits) return;
      const couche = selection.couche === "natal" ? "transit" : "natal";
      const point = points.find(element => element.dataset.code === selection.code && element.dataset.couche === couche);
      if (!point) return;
      if (couche === "transit") {
        const filtre = [...root.querySelectorAll("[data-roue-planete]")].find(input => input.value === selection.code);
        if (filtre) filtre.checked = true;
      }
      choisirPoint(point);
    });
    zoom?.addEventListener("click", () => {
      const agrandie = root.classList.toggle("is-expanded");
      zoom.setAttribute("aria-pressed", String(agrandie));
      zoom.textContent = agrandie ? "Réduire la carte" : "Agrandir la carte";
    });
    controles.hidden = false;
    if (zoom) zoom.hidden = false;
    root.querySelectorAll("[data-roue-voir-aspect]").forEach(bouton => { bouton.hidden = false; });
    appliquerFiltres();
  });
})();
