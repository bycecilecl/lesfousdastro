(() => {
    const modal = document.getElementById('duoModal');
    const form = document.getElementById('duoModalForm');
    const carte = document.querySelector('[data-duo-popup]');
    if (!modal || !form || !carte) return;
    const erreur = document.getElementById('duoModalErreur');
    const champs = ['nom', 'gender', 'date_naissance', 'heure_naissance', 'lieu_naissance', 'lat', 'lon', 'tzid'];
    let secondProfil = null;
    function profilPrincipal() {
        const profil = {};
        for (const cle of [...champs, 'email']) {
            const element = cle === 'gender' ? document.querySelector('[name="gender"]:checked') : document.getElementById(cle);
            if (!element || !element.value.trim() || (element.type !== 'hidden' && !element.checkValidity())) {
                const cible = element || document.querySelector(`[name="${cle}"]`);
                cible?.scrollIntoView({behavior: 'smooth', block: 'center'});
                cible?.reportValidity();
                throw new Error('Complète d’abord tes coordonnées dans le formulaire principal et sélectionne ta ville dans les suggestions.');
            }
            profil[cle] = element.value.trim();
        }
        profil.gender = {female: 'femme', male: 'homme'}[profil.gender] || profil.gender;
        return profil;
    }
    function afficherErreur(message) { erreur.textContent = message; erreur.hidden = false; }
    function ouvrir() {
        try {
            const premier = profilPrincipal();
            document.getElementById('duoModalEmail').textContent = premier.email;
            erreur.hidden = true;
            modal.showModal();
        } catch (error) {
            if (typeof showNotification === 'function') showNotification(error.message, 'warning');
        }
    }
    carte.addEventListener('click', event => { event.preventDefault(); ouvrir(); });
    modal.querySelectorAll('[data-duo-fermer]').forEach(button => button.addEventListener('click', () => modal.close()));
    form.addEventListener('submit', event => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        try {
            const premier = profilPrincipal();
            const second = Object.fromEntries(champs.map(cle => [cle, document.getElementById('duo_' + cle).value.trim()]));
            if (!second.lat || !second.lon || !second.tzid) throw new Error('Sélectionne la ville de l’autre personne dans les suggestions.');
            if (!window.ajouterDuoALaSelection()) return;
            secondProfil = second;
            document.getElementById('duoModalEmail').textContent = premier.email;
            modal.close();
        } catch (error) { afficherErreur(error.message); }
    });
    window.donneesDuo = () => {
        if (!secondProfil) { ouvrir(); return null; }
        try {
            const premier = profilPrincipal();
            return {profils: [Object.fromEntries(champs.map(cle => [cle, premier[cle]])), {...secondProfil}], email: premier.email, consentement: true};
        } catch (error) {
            if (typeof showNotification === 'function') showNotification(error.message, 'warning');
            return null;
        }
    };
    const input = document.getElementById('duo_lieu_naissance'), liste = document.getElementById('duo_villes');
    let suggestions = [], timer, revision = 0;
    function selectionner() {
        const ville = suggestions.find(ville => ville.label === input.value.trim());
        if (!ville) return false;
        for (const cle of ['lat', 'lon', 'tzid']) document.getElementById('duo_' + cle).value = ville[cle] ?? '';
        return true;
    }
    input.addEventListener('input', () => {
        clearTimeout(timer);
        const courante = ++revision;
        if (selectionner()) return;
        for (const cle of ['lat', 'lon', 'tzid']) document.getElementById('duo_' + cle).value = '';
        suggestions = []; liste.replaceChildren();
        const query = input.value.trim();
        if (query.length < 2) return;
        timer = setTimeout(async () => {
            try {
                const reponse = await fetch('/api/geocode?q=' + encodeURIComponent(query));
                if (!reponse.ok) return;
                const data = await reponse.json();
                if (courante !== revision || input.value.trim() !== query) return;
                suggestions = data.results || [];
                liste.replaceChildren(...suggestions.map(ville => { const option = document.createElement('option'); option.value = ville.label; return option; }));
                selectionner();
            } catch (_) { afficherErreur('La recherche de ville est indisponible. Réessaie dans un instant.'); }
        }, 300);
    });
    input.addEventListener('change', selectionner); input.addEventListener('blur', selectionner);
})();
