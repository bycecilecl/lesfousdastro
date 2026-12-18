"""Validation des deux bénéficiaires avant de réserver un bon cadeau."""


def valider_duo_cadeau(formulaire):
    from services.cadeaux import valider_infos
    profils = []
    for index in range(2):
        entree = {cle: formulaire.get(f'p{index}_' + cle, '') for cle in (
            'nom', 'gender', 'date_naissance', 'heure_naissance', 'lieu_naissance', 'lat', 'lon', 'tzid')}
        entree['gender'] = {'femme': 'female', 'homme': 'male'}.get(entree['gender'], entree['gender'])
        entree['email'] = formulaire.get('email', '')
        entree['consentement'] = formulaire.get('consentement', '')
        propre = valider_infos(entree)
        profils.append({cle: valeur for cle, valeur in propre.items() if cle != 'email'})
    return {**profils[0], 'email': formulaire.get('email', '').strip(),
            'duo_profils': profils, 'duo_consentement': True}
