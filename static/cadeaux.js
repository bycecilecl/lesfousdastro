/* Aucune génération avant validation des données et confirmation explicite. */
let envoiCadeauEnCours = false;
function preparerCadeau() {
    const formulaire = document.getElementById('form-analyse');
    if (!formulaire.reportValidity()) return;
    if (!document.getElementById('lat').value || !document.getElementById('lon').value || !document.getElementById('tzid').value) {
        showNotification('Choisis ta ville de naissance dans la liste des suggestions.', 'warning');
        return;
    }
    showBirthConfirmModal();
}
function envoyerCadeau() {
    if (envoiCadeauEnCours) return;
    const source = document.getElementById('form-analyse');
    if (!source.reportValidity()) return;
    envoiCadeauEnCours = true;
    const bouton = document.getElementById('utiliser-cadeau');
    bouton.disabled = true;
    bouton.textContent = 'Ton analyse se prépare…';
    document.getElementById('cadeau-progression').hidden = false;
    const formulaire = document.createElement('form');
    formulaire.method = 'POST';
    formulaire.action = source.dataset.cadeauAction;
    for (const [nom, valeur] of new FormData(source)) {
        const champ = document.createElement('input');
        champ.type = 'hidden'; champ.name = nom; champ.value = valeur;
        formulaire.appendChild(champ);
    }
    document.body.appendChild(formulaire);
    formulaire.submit();
}
