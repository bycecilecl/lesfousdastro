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
    const choixTransits = [...root.querySelectorAll("[data-roue-choisir-transit]")];
    const lireSelection = root.querySelector("[data-roue-lire-selection]");
    const zoom = root.querySelector("[data-roue-zoom]");
    const choixTraits = root.querySelector("[data-roue-traits-choix]");
    let selection = null;
    let aspectChoisi = null;
    let libelleAspect = "";

    function correspondSelection(element) {
      if (aspectChoisi !== null) return element.dataset.aspectId === aspectChoisi;
      if (!selection || selection.positionSeule) return true;
      if (!transits) return [element.dataset.source, element.dataset.cible].includes(selection.code);
      // Dans cette vue, le nom sélectionné désigne toujours la planète transitante.
      return element.dataset.source === selection.code;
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
      const selectionLecture = selection?.positionSeule ? null : selection;
      const actif = Boolean(selectionLecture || aspectChoisi !== null);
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
        const visible = planetes.has(groupe.dataset.source)
          && (!selectionLecture || groupe.dataset.source === selectionLecture.code)
          && (aspectChoisi === null || nombre > 0);
        groupe.classList.toggle("is-hidden", !visible);
        const compteur = groupe.querySelector("[data-roue-groupe-nombre]");
        if (compteur) compteur.textContent = String(nombre);
        const aucunAspect = groupe.querySelector("[data-roue-groupe-aucun]");
        if (aucunAspect) {
          aucunAspect.hidden = nombre !== 0;
          aucunAspect.textContent = groupe.querySelector("[data-roue-ligne]")
            ? "Les aspects de cette planète sont masqués par tes filtres de types d’aspects. Son passage en maison reste consultable ci-dessus."
            : "Aucun aspect aux planètes ou angles natals n’est retenu aux orbes de cette carte. Le passage en maison reste consultable ci-dessus.";
        }
        if (ouvrirGroupes && visible) groupe.open = true;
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
      if (selection?.positionSeule) {
        if (aide) aide.textContent = selection.libelle;
      } else if (selection) {
        titre = transits
          ? `${selection.nom} en transit : passage en maison et aspects à ton thème natal`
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
      } else if (aide) aide.textContent = "Sélectionne un symbole pour voir ses détails.";
      if (contexte) {
        contexte.hidden = !actif;
        contexte.textContent = `${titre}${titre ? ". " : ""}${bilan}`;
      }
      if (aucun) {
        aucun.hidden = visibles !== 0 || [...root.querySelectorAll("[data-roue-groupe]")].some(groupe => !groupe.classList.contains("is-hidden"));
        aucun.textContent = selectionLecture
          ? `${titre}. ${bilan}`
          : "Aucun aspect ne correspond aux filtres sélectionnés. Tu peux choisir d’autres planètes ou types d’aspects.";
      }
      if (effacer) effacer.hidden = !(selection || actif);
      choixTransits.forEach(bouton => {
        const code = bouton.dataset.roueChoisirTransit;
        const nombre = aspects.filter(element => element.dataset.source === code && genres.has(element.dataset.genre)).length;
        bouton.querySelector("[data-roue-choix-nombre]").textContent = String(nombre);
        bouton.setAttribute("aria-pressed", String(Boolean(selection && selection.code === code)));
      });
      const tous = root.querySelector("[data-roue-tous-transits]");
      if (tous) tous.setAttribute("aria-pressed", String(!actif));
      if (lireSelection) {
        lireSelection.hidden = false;
        lireSelection.textContent = selectionLecture
          ? `Lire ${selectionLecture.nom} en transit ↓`
          : "Lire les interprétations ↓";
      }
    }

    function nettoyerSelection() {
      annulerEtat();
      appliquerFiltres();
    }

    function choisirPoint(point) {
      const positionSeule = point.hasAttribute("data-roue-position-seule");
      if (transits && !positionSeule) {
        point = points.find(element => element.dataset.code === point.dataset.code && element.dataset.couche === "transit");
        if (!point) return;
        const filtre = [...root.querySelectorAll("[data-roue-planete]")].find(input => input.value === point.dataset.code);
        if (filtre) filtre.checked = true;
      }
      if (selection && selection.code === point.dataset.code && selection.couche === point.dataset.couche) {
        // En transit, un second clic ne doit pas faire revenir une autre planète.
        if (!transits || positionSeule) nettoyerSelection();
        return;
      }
      selection = { code: point.dataset.code, couche: point.dataset.couche,
                    nom: point.dataset.nom, libelle: point.dataset.libelle, positionSeule };
      aspectChoisi = null;
      libelleAspect = "";
      appliquerFiltres({ ouvrirGroupes: !positionSeule });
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
    choixTransits.forEach(bouton => bouton.addEventListener("click", () => {
      const point = points.find(element => element.dataset.code === bouton.dataset.roueChoisirTransit && element.dataset.couche === "transit");
      if (point) choisirPoint(point);
    }));
    root.querySelector("[data-roue-tous-transits]")?.addEventListener("click", () => {
      nettoyerSelection();
    });
    zoom?.addEventListener("click", () => {
      const agrandie = root.classList.toggle("is-expanded");
      zoom.setAttribute("aria-pressed", String(agrandie));
      zoom.textContent = agrandie ? "Réduire la carte" : "Agrandir la carte";
    });
    controles.hidden = false;
    const navigationTransits = root.querySelector("[data-roue-choix-transits]");
    if (navigationTransits) navigationTransits.hidden = false;
    if (zoom) zoom.hidden = false;
    root.querySelectorAll("[data-roue-voir-aspect]").forEach(bouton => { bouton.hidden = false; });
    appliquerFiltres();
  });
})();
