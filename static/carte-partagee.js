(() => {
  "use strict";
  const form = document.querySelector("[data-carte-editor]");
  if (!form) return;
  const canvas = form.querySelector("[data-carte-canvas]"), ctx = canvas.getContext("2d");
  const statut = form.querySelector("[data-carte-statut]"), previewButton = form.querySelector("[data-preparer-apercu]");
  const previewPane = form.querySelector("[data-carte-apercu]"), previewCanvas = form.querySelector("[data-apercu-canvas]");
  const confirmer = form.querySelector("[data-confirmer-carte]"), enregistrer = form.querySelector("[data-enregistrer-carte]");
  const annuler = form.querySelector("[data-annuler]"), remettre = form.querySelector("[data-remettre]");
  const champ = form.elements.recette, jeton = form.elements.apercu_jeton;
  let recette;
  try { recette = JSON.parse(champ.value); } catch { statut.textContent = "Recharge la page pour préparer ta carte."; return; }
  let chargee = false, brouillon = null, depart = null, pointeur = null, version = 0;
  let controle = null, enCours = false;
  const historique = [], image = new Image();
  const annoncer = (message, erreur = false) => { statut.textContent = message; statut.classList.toggle("carte-erreur", erreur); };
  const previewCtx = previewCanvas?.getContext("2d");
  if (!ctx || !previewCtx) { annoncer("Ton navigateur ne peut pas afficher l’aperçu. Aucun partage n’est activé.", true); return; }
  const invalider = () => {
    version += 1;
    if (controle) controle.abort();
    jeton.value = ""; confirmer.checked = false; confirmer.disabled = true; enregistrer.disabled = true; previewPane.hidden = true;
    // Libérer l'ancien rendu, sans erreur de chargement tardive sur une URL blob.
    previewCanvas.width = 1; previewCanvas.height = 1;
  };
  const lectureInterrompue = () => new DOMException("Préparation interrompue.", "AbortError");
  const imageDepuisDonnees = (blob, signal) => new Promise((resolve, reject) => {
    const lecteur = new FileReader(), copie = new Image();
    let terminee = false;
    const finir = (erreur = null) => {
      if (terminee) return;
      terminee = true;
      signal.removeEventListener("abort", annulerLecture);
      lecteur.onload = lecteur.onerror = lecteur.onabort = null;
      copie.onload = copie.onerror = null;
      if (erreur) { copie.removeAttribute("src"); reject(erreur); }
      else resolve(copie);
    };
    const annulerLecture = () => {
      if (lecteur.readyState === FileReader.LOADING) lecteur.abort();
      finir(lectureInterrompue());
    };
    lecteur.onload = () => {
      if (signal.aborted) { annulerLecture(); return; }
      copie.onload = () => finir();
      copie.onerror = () => finir(new Error("Le navigateur n’a pas pu lire l’aperçu préparé. Tes zones restent sélectionnées."));
      copie.src = lecteur.result;
    };
    lecteur.onerror = () => finir(new Error("L’aperçu n’a pas pu être lu. Tes zones restent sélectionnées."));
    lecteur.onabort = () => finir(lectureInterrompue());
    signal.addEventListener("abort", annulerLecture, {once:true});
    if (signal.aborted) { annulerLecture(); return; }
    lecteur.readAsDataURL(blob);
  });
  const afficherApercu = async (blob, revision, signal) => {
    let copie = null;
    try {
      // Décoder directement les octets préparés par le serveur. Le canevas ne
      // refait pas les masques et n'utilise jamais l'original comme aperçu.
      if (typeof window.createImageBitmap === "function") {
        try { copie = await window.createImageBitmap(blob); }
        catch (_) { if (signal.aborted) throw lectureInterrompue(); }
      }
      if (!copie) copie = await imageDepuisDonnees(blob, signal);
      if (signal.aborted) throw lectureInterrompue();
      if (revision !== version) return false;
      const largeur = copie.naturalWidth || copie.width, hauteur = copie.naturalHeight || copie.height;
      if (!Number.isInteger(largeur) || !Number.isInteger(hauteur) || largeur < 1 || hauteur < 1 || largeur > 3200 || hauteur > 3200) {
        throw new Error("Les dimensions de l’aperçu ne sont pas valides. Prépare-le à nouveau.");
      }
      previewCanvas.width = largeur; previewCanvas.height = hauteur;
      previewCtx.drawImage(copie, 0, 0, largeur, hauteur);
      return true;
    } finally {
      if (copie) {
        if (typeof copie.close === "function") copie.close();
        else copie.removeAttribute("src");
      }
    }
  };
  const sauverEtat = () => { historique.push(JSON.stringify(recette)); if (historique.length > 50) historique.shift(); };
  const dessiner = () => {
    if (!chargee) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height); ctx.drawImage(image, 0, 0);
    const peindre = (r, cadre) => {
      const [x, y, w, h] = r;
      ctx.fillStyle = "white"; ctx.fillRect(x * canvas.width, y * canvas.height, w * canvas.width, h * canvas.height);
      if (cadre) { ctx.strokeStyle = "#137d83"; ctx.lineWidth = Math.max(2, canvas.width / 700); ctx.strokeRect(x * canvas.width, y * canvas.height, w * canvas.width, h * canvas.height); }
    };
    recette.masques.forEach(r => peindre(r, true));
    const mode = form.querySelector('[name="mode-edition"]:checked').value;
    const zone = brouillon && mode === "zone" ? brouillon : recette.zone;
    const [x, y, w, h] = zone, cw = canvas.width, ch = canvas.height;
    ctx.fillStyle = "#164f7880";
    ctx.fillRect(0, 0, cw, y * ch); ctx.fillRect(0, (y + h) * ch, cw, (1 - y - h) * ch);
    ctx.fillRect(0, y * ch, x * cw, h * ch); ctx.fillRect((x + w) * cw, y * ch, (1 - x - w) * cw, h * ch);
    ctx.strokeStyle = "#b88735"; ctx.lineWidth = Math.max(2, cw / 700); ctx.strokeRect(x * cw, y * ch, w * cw, h * ch);
    if (brouillon && mode === "masque") peindre(brouillon, true);
    champ.value = JSON.stringify(recette);
    annuler.disabled = historique.length === 0; remettre.disabled = false;
  };
  const appliquer = (rectangle, mode) => {
    if (!chargee) return;
    if (mode === "masque" && recette.masques.length >= 30) { annoncer("Tu peux masquer jusqu’à 30 zones. Recadre ou recommence si nécessaire.", true); return; }
    sauverEtat(); invalider();
    if (mode === "zone") recette.zone = rectangle; else recette.masques.push(rectangle);
    annoncer("Sélection modifiée. Prépare l’aperçu pour vérifier le résultat."); dessiner();
  };
  const position = event => {
    const r = canvas.getBoundingClientRect();
    return [Math.max(0, Math.min(1, (event.clientX - r.left) / r.width)), Math.max(0, Math.min(1, (event.clientY - r.top) / r.height))];
  };
  canvas.addEventListener("pointerdown", event => {
    if (!chargee || event.button !== 0 || pointeur !== null) return;
    event.preventDefault(); pointeur = event.pointerId; depart = position(event); brouillon = null;
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener("pointermove", event => {
    if (event.pointerId !== pointeur || !depart) return;
    const p = position(event);
    brouillon = [Math.min(depart[0], p[0]), Math.min(depart[1], p[1]), Math.abs(p[0] - depart[0]), Math.abs(p[1] - depart[1])];
    dessiner();
  });
  canvas.addEventListener("pointerup", event => {
    if (event.pointerId !== pointeur) return;
    const p = position(event), debut = depart;
    const r = [Math.min(debut[0], p[0]), Math.min(debut[1], p[1]), Math.abs(p[0] - debut[0]), Math.abs(p[1] - debut[1])];
    pointeur = null; depart = null; brouillon = null;
    if (r[2] * canvas.clientWidth >= 3 && r[3] * canvas.clientHeight >= 3) appliquer(r, form.querySelector('[name="mode-edition"]:checked').value);
    else dessiner();
  });
  canvas.addEventListener("pointercancel", () => { pointeur = null; depart = null; brouillon = null; dessiner(); });
  form.querySelectorAll('[name="mode-edition"]').forEach(radio => radio.addEventListener("change", () => { brouillon = null; dessiner(); }));
  annuler.addEventListener("click", () => { if (!historique.length) return; recette = JSON.parse(historique.pop()); invalider(); dessiner(); annoncer("Dernière modification annulée. Prépare un nouvel aperçu."); });
  remettre.addEventListener("click", () => { if (!chargee) return; sauverEtat(); recette = {page:recette.page, zone:[0,0,1,1], masques:[]}; invalider(); dessiner(); annoncer("Sélection remise à zéro."); });
  const depuisChamps = mode => {
    const valeurs = ["x", "y", "largeur", "hauteur"].map(cle => Number(form.querySelector(`[data-zone-${cle}]`).value));
    const [x, y, w, h] = valeurs;
    if (!valeurs.every(Number.isFinite) || Math.min(x, y) < 0 || Math.min(w, h) <= 0 || x + w > 100 || y + h > 100) { annoncer("Vérifie les pourcentages : la zone doit rester dans l’image.", true); return; }
    appliquer(valeurs.map(v => v / 100), mode);
  };
  form.querySelector("[data-masque-champs]").addEventListener("click", () => depuisChamps("masque"));
  form.querySelector("[data-zone-champs]").addEventListener("click", () => depuisChamps("zone"));
  image.onload = () => {
    canvas.width = image.naturalWidth; canvas.height = image.naturalHeight; chargee = true;
    previewButton.disabled = false; dessiner(); annoncer("Masque les informations personnelles, puis prépare l’aperçu.");
  };
  image.onerror = () => annoncer("La carte n’a pas pu être affichée. Recharge la page et vérifie le numéro de page si c’est un PDF.", true);
  image.src = form.dataset.source;
  confirmer.disabled = true;
  previewButton.addEventListener("click", async () => {
    if (!chargee || enCours) return;
    invalider(); const revision = version;
    enCours = true; previewButton.disabled = true;
    const demande = new AbortController(); controle = demande;
    const delai = window.setTimeout(() => demande.abort(), 30000);
    annoncer("Préparation de la version à partager…");
    try {
      const reponse = await fetch(form.dataset.apercu, {method:"POST", credentials:"same-origin", cache:"no-store", signal:demande.signal,
        body:new URLSearchParams({csrf_token:form.elements.csrf_token.value, source_reference:form.elements.source_reference.value, recette:JSON.stringify(recette)})});
      if (reponse.redirected) throw new Error("Reconnecte-toi puis recharge la page.");
      if (!reponse.ok) {
        let message = "L’aperçu n’a pas pu être préparé.";
        try { const data = await reponse.json(); message = data.erreur || message; } catch (_) { /* Message générique, sans afficher une réponse technique. */ }
        throw new Error(message);
      }
      const token = reponse.headers.get("X-Carte-Apercu-Token");
      if (!token || !(reponse.headers.get("Content-Type") || "").startsWith("image/webp")) throw new Error("L’aperçu n’a pas pu être confirmé.");
      const blob = await reponse.blob();
      if (revision !== version) return;
      if (demande.signal.aborted) throw lectureInterrompue();
      if (!blob.size || blob.size > 4 * 1024 * 1024) throw new Error("L’aperçu reçu n’est pas valide. Tes zones restent sélectionnées.");
      if (!await afficherApercu(blob, revision, demande.signal)) return;
      if (revision !== version) return;
      if (demande.signal.aborted) throw lectureInterrompue();
      // La confirmation n'est proposée qu'après décodage et affichage réussis.
      jeton.value = token;
      champ.value = JSON.stringify(recette); previewPane.hidden = false;
      confirmer.disabled = false;
      annoncer("Vérifie l’image ci-dessous, puis confirme si toutes les informations sont bien masquées.");
      previewPane.scrollIntoView?.({behavior:window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block:"start"});
    } catch (erreur) {
      if (revision === version) {
        invalider();
        annoncer(erreur.name === "AbortError" ? "Préparation interrompue. Tes zones restent sélectionnées ; tu peux redemander l’aperçu." : erreur.message, true);
      }
    } finally { clearTimeout(delai); enCours = false; if (controle === demande) controle = null; previewButton.disabled = !chargee; }
  });
  confirmer.addEventListener("change", () => { enregistrer.disabled = !confirmer.checked || !jeton.value; });
  form.addEventListener("submit", event => {
    if (!confirmer.checked || !jeton.value || enCours) { event.preventDefault(); annoncer("Prépare et vérifie l’aperçu avant de confirmer.", true); return; }
    enregistrer.disabled = true; enregistrer.textContent = "Enregistrement…";
  });
  window.addEventListener("pagehide", invalider);
  window.addEventListener("pageshow", event => { if (event.persisted) annoncer("Tes zones restent sélectionnées. Prépare un nouvel aperçu avant de confirmer."); });
})();
