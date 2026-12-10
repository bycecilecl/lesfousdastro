"""Ebooks présentés dans la Boutique, sans exposer les PDF payants.

Une entrée par ebook, avec les données vérifiées fournies par Cécile :
    {
        "titre": "Titre exact",
        "description": "Présentation courte",
        "couverture": "images/boutique/nom.webp",  # chemin sous static/
        "prix_cents": 1500,  # exemple de format, pas un prix proposé
        "url_achat": "https://...",  # page de vente, jamais le PDF complet
        "format": "PDF",
    }

Les prix et URL d'achat seront renseignés à partir des informations de Cécile.
Le dossier Drive source ne doit pas être publié comme lien de téléchargement.
"""

EBOOKS = ()
