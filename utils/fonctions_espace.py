"""Présentation des fonctions : aucun paiement, calcul ou appel IA."""
from flask import url_for

FONCTIONS = {
    "transits": {
        "titre": "Tes transits personnels", "droit": "transits_personnalises",
        "formule": "Accompagnement Astral", "ancre": "accompagnement-astral",
        "description": "Retrouve les transits qui activent ton thème natal, leurs périodes et leurs passages exacts.",
        "exemple": "Voir quand un transit commence, quand il est exact et quand il se termine, puis noter ce que tu vis dans ton journal.",
        "endpoint": "espace_personnel.calendrier", "parametres": {},
    },
    "mecanismes": {
        "titre": "Explorer tes mécanismes", "droit": "mecanismes",
        "formule": "Accompagnement Astral", "ancre": "accompagnement-astral",
        "description": "Explore les mécanismes de tes analyses et relie-les aux situations que tu vis.",
        "exemple": "Repérer une réaction qui revient, retrouver les situations où elle apparaît et observer ce qui change quand tu réagis autrement.",
        "endpoint": "espace_personnel.laboratoire", "parametres": {},
    },
    "boussole": {
        "titre": "Ta Boussole lunaire", "droit": "cycle_lunaire",
        "formule": "Boussole lunaire", "ancre": "boussole-lunaire",
        "description": "Retrouve une lecture personnalisée de ta Révolution Lunaire et un email par cycle.",
        "exemple": "Une lecture de ton cycle à partir de ta Révolution Lunaire et de ton thème natal. La prise en compte de ton journal et le suivi complet des transits relèvent de l’accompagnement.",
        "endpoint": "espace_personnel.cycles_lunaires", "parametres": {},
    },
    "bilan": {
        "titre": "Le bilan de ton journal", "droit": "bilan_journal_30j",
        "formule": "Accompagnement Astral", "ancre": "accompagnement-astral",
        "description": "Reprends le fil de tes observations avec un bilan par période de 30 jours, à partir de cinq notes.",
        "exemple": "Retrouver les situations et les réactions qui reviennent dans tes notes, puis ouvrir de nouvelles questions à explorer.",
        "endpoint": "espace_personnel.mon_suivi", "parametres": {},
    },
    "on-decortique": {
        "titre": "On décortique", "droit": "articles_abonnes",
        "formule": "Boussole lunaire", "ancre": "boussole-lunaire",
        "description": "Astro, psychologie et situations concrètes : les articles, vidéos et exemples commentés de Cécile.",
        "exemple": "Jupiter : plusieurs exemples commentés pour comparer ses différentes expressions dans un thème.",
        "en_preparation": True,
    },
}

def fonction_espace(cle, droits):
    if cle in {"astro-pratique", "ce-qui-se-joue"}:
        cle = "on-decortique"
    source = FONCTIONS.get(cle)
    if source is None:
        return None
    fonction = dict(source, cle=cle)
    fonction['incluse'] = bool(droits.get(fonction['droit']))
    fonction['ouverte'] = fonction['incluse'] and not fonction.get('en_preparation', False)
    fonction['decouvrir_url'] = (url_for('espace_personnel.on_decortique') if cle == 'on-decortique' else url_for('espace_personnel.decouvrir_fonction', fonction=cle))
    fonction['offre_url'] = url_for('boussole.index') if fonction['formule'] == 'Boussole lunaire' else '/abonnements#' + fonction['ancre']
    if fonction.get('endpoint'):
        fonction['ouvrir_url'] = url_for(fonction['endpoint'], **fonction['parametres'])
    return fonction

def fonctions_espace(droits):
    return [fonction_espace(cle, droits) for cle in FONCTIONS]
