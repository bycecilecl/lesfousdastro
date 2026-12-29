"""Préférences d'affichage privées ; aucun droit, envoi ou moteur IA modifié."""
import json

from flask import current_app, g
from sqlalchemy import inspect, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from extensions import db
from models.espace_personnel import PreferenceAccueil, utcnow


# Seuls ces chemins, définis par le serveur, peuvent être inclus dans l'accueil.
BLOCS = (
    ("mot_cecile", "Le mot de Cécile", "Son dernier mot et les réponses des membres.", True),
    ("tirage_semaine", "Le tirage de la semaine", "Le tirage collectif de Cécile et sa question pour ton journal.", True),
    ("meteo", "Ma météo du jour", "La lecture personnelle déjà prévue dans ta formule.", True),
    ("lune", "La Lune du moment", "La phase lunaire et le ciel collectif.", False),
    ("transit", "Mon repère personnel du jour", "Le contact du jour retenu sur ton thème natal.", False),
    # Garder le duo Lune / repère personnel avant ce nouveau bloc pleine largeur.
    ("lunaison", "Cette lunaison dans mon ciel", "Sa maison dans ton thème et une question pour ton journal, même avec le compte gratuit.", True),
    ("note_rapide", "Écrire une note rapide", "Une phrase à garder dans ton journal.", True),
    ("rendez_vous", "Mon prochain rendez-vous", "Le prochain repère lunaire ou rendez-vous par mail.", False),
    ("bilan", "Mon bilan du journal", "Le suivi de la période et tes bilans disponibles.", False),
    ("decouvrir", "Les fonctions à découvrir", "Les fonctions proposées dans les autres formules.", True),
    ("abonnement", "Mon abonnement et mes rendez-vous", "Le raccourci vers ta formule et tes envois.", True),
    ("profil", "Mon profil astral", "Tes informations de naissance et ton ciel natal.", True),
    ("accompagnement", "Mon accompagnement", "Le raccourci vers ton suivi personnel.", True),
    ("ciel_collectif", "Les transits majeurs du ciel", "Les repères collectifs du mois.", False),
    ("calendrier", "Mon calendrier", "Tes observations et les repères de ta formule.", False),
    ("journal", "Mon journal", "Le raccourci vers tes notes.", False),
    ("mecanismes", "Mon labo de conscience", "Tes mécanismes et leurs observations.", False),
    ("analyses", "Mes analyses", "Les lectures déjà enregistrées dans ta bibliothèque.", False),
    ("communaute", "La communauté", "Les raccourcis vers les partages et le tchat.", False),
    ("brouillons", "Mes brouillons de mails", "Les outils réservés à l’administration.", False),
    ("revolution_solaire", "Ma dernière Révolution Solaire", "Le raccourci vers tes années enregistrées.", True),
    ("revolution_lunaire", "Ma dernière Révolution Lunaire", "Le raccourci vers tes cycles lunaires.", True),
)
CLES = tuple(b[0] for b in BLOCS)
CATALOGUE = {cle: {"cle": cle, "titre": titre, "description": description, "large": large,
                   "template": f"espace_personnel/accueil_blocs/{cle}.html"}
             for cle, titre, description, large in BLOCS}


class ConflitAccueil(ValueError):
    pass


def normaliser(configuration=None):
    """Conserve l’ordre choisi et place les blocs ajoutés près des rubriques associées."""
    configuration = configuration if isinstance(configuration, dict) else {}
    ordre = configuration.get("ordre", [])
    masques = configuration.get("masques", [])
    ordre = ordre if isinstance(ordre, list) else []
    masques = masques if isinstance(masques, list) else []
    connus = [cle for cle in ordre if isinstance(cle, str) and cle in CATALOGUE]
    connus = list(dict.fromkeys(connus))
    ordre_complet = connus + [cle for cle in CLES if cle not in connus]
    # Les anciens réglages n'ont pas encore cette clé : éviter son ajout tout en bas.
    # Une position de lunaison déjà choisie explicitement reste personnalisable.
    if "lunaison" not in connus:
        ordre_complet.remove("lunaison")
        ordre_complet.insert(ordre_complet.index("transit") + 1, "lunaison")
    if "tirage_semaine" not in connus:
        ordre_complet.remove("tirage_semaine")
        ordre_complet.insert(ordre_complet.index("mot_cecile") + 1, "tirage_semaine")
    return {"ordre": ordre_complet,
            "masques": [cle for cle in CLES if cle in masques],
            "bienvenue_masque": configuration.get("bienvenue_masque") is True,
            "note_astrale_masquee": configuration.get("note_astrale_masquee") is True}


def stockage_pret():
    if not hasattr(g, "preferences_accueil_pretes"):
        schema = inspect(db.session.get_bind(mapper=PreferenceAccueil))
        g.preferences_accueil_pretes = schema.has_table(PreferenceAccueil.__tablename__)
        if g.preferences_accueil_pretes:
            g.preferences_accueil_pretes = set(PreferenceAccueil.__table__.c.keys()).issubset(
                c["name"] for c in schema.get_columns(PreferenceAccueil.__tablename__))
    return g.preferences_accueil_pretes


def charger(utilisateur_id):
    etat = dict(normaliser(), revision=0, pret=False)
    try:
        if not stockage_pret():
            return etat
        ligne = db.session.get(PreferenceAccueil, utilisateur_id)
        if ligne:
            try:
                configuration = json.loads(ligne.configuration)
            except (TypeError, ValueError):
                configuration = None
            etat.update(normaliser(configuration), revision=ligne.revision)
        etat["pret"] = True
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.warning("[ACCUEIL] Préférences momentanément indisponibles ; affichage par défaut.")
    return etat


def disponibles(droits, administratrice=False):
    """Les préférences ne permettent jamais de rendre un bloc admin ou payant accessible."""
    exploration = droits.get("mecanismes", droits.get("extraction_ia", False))
    tout_inclus = (droits.get("cycle_lunaire") and droits.get("transits_personnalises")
                   and exploration and droits.get("bilan_journal_30j"))
    return [cle for cle in CLES
            if (cle != "brouillons" or administratrice)
            and (cle != "meteo" or droits.get("meteo_jour"))
            and (cle != "decouvrir" or not tout_inclus)]


def choix(etat, droits, administratrice=False):
    accessibles = set(disponibles(droits, administratrice))
    return [dict(CATALOGUE[cle], visible=cle not in etat["masques"])
            for cle in etat["ordre"] if cle in accessibles]


def affiches(etat, droits, administratrice=False):
    return [bloc for bloc in choix(etat, droits, administratrice) if bloc["visible"]]


def depuis_formulaire(formulaire, etat, droits, administratrice=False):
    accessibles = disponibles(droits, administratrice)
    champs = {
        "csrf_token", "revision", "action", "visibles", "afficher_bienvenue", "bienvenue_reglage",
        "afficher_note_astrale", "note_astrale_reglage",
    } | {"position_" + cle for cle in accessibles}
    if set(formulaire.keys()) - champs:
        raise ValueError("Ces réglages ne correspondent plus à ton accueil. Recharge la page.")
    if len(formulaire.getlist("revision")) != 1 or len(formulaire.getlist("action")) > 1:
        raise ValueError("Recharge la page avant d’enregistrer tes réglages.")
    try:
        revision = int(formulaire.get("revision", ""))
    except (TypeError, ValueError):
        raise ValueError("Recharge la page avant d’enregistrer tes réglages.") from None
    if revision != etat["revision"]:
        raise ConflitAccueil("Ton accueil a été modifié dans une autre fenêtre. Les derniers réglages sont affichés ; tu peux les ajuster à nouveau.")
    action = formulaire.get("action", "enregistrer")
    if action == "masquer_bienvenue":
        return normaliser(dict(etat, bienvenue_masque=True)), revision
    if action == "reinitialiser":
        return normaliser({
            "bienvenue_masque": etat.get("bienvenue_masque", False),
            "note_astrale_masquee": etat.get("note_astrale_masquee", False),
        }), revision
    if action != "enregistrer":
        raise ValueError("Cette action n’est pas reconnue.")
    positions = {}
    for cle in accessibles:
        valeurs = formulaire.getlist("position_" + cle)
        try:
            if len(valeurs) != 1:
                raise ValueError
            positions[cle] = int(valeurs[0])
        except (TypeError, ValueError):
            raise ValueError("Choisis une position pour chaque bloc.") from None
    if set(positions.values()) != set(range(1, len(accessibles) + 1)):
        raise ValueError("Chaque position doit être utilisée une seule fois. Aucun réglage n’a été enregistré.")
    visibles = formulaire.getlist("visibles")
    if len(visibles) != len(set(visibles)) or not set(visibles).issubset(accessibles):
        raise ValueError("La liste des blocs visibles n’est pas reconnue.")
    nouvel_ordre = iter(sorted(accessibles, key=positions.get))
    # Un changement de formule ne supprime pas les choix des blocs temporairement inaccessibles.
    ordre = [next(nouvel_ordre) if cle in accessibles else cle for cle in etat["ordre"]]
    masques = [cle for cle in etat["masques"] if cle not in accessibles]
    masques += [cle for cle in accessibles if cle not in visibles]
    affichage_bienvenue = formulaire.getlist("afficher_bienvenue")
    if affichage_bienvenue not in ([], ["oui"]):
        raise ValueError("Le choix d’affichage du message de bienvenue n’est pas reconnu.")
    reglage_bienvenue = formulaire.getlist("bienvenue_reglage")
    if reglage_bienvenue not in ([], ["oui"]):
        raise ValueError("Recharge la page avant de modifier le message de bienvenue.")
    # Un ancien formulaire ouvert avant la mise à jour conserve ce choix.
    bienvenue_masque = (not affichage_bienvenue if reglage_bienvenue
                        else etat.get("bienvenue_masque", False))
    affichage_note = formulaire.getlist("afficher_note_astrale")
    reglage_note = formulaire.getlist("note_astrale_reglage")
    if affichage_note not in ([], ["oui"]) or reglage_note not in ([], ["oui"]):
        raise ValueError("Le choix d’affichage de l’encadré « Un petit peu de toi » n’est pas reconnu.")
    note_astrale_masquee = not affichage_note if reglage_note else etat.get("note_astrale_masquee", False)
    return normaliser({"ordre": ordre, "masques": masques,
                       "bienvenue_masque": bienvenue_masque,
                       "note_astrale_masquee": note_astrale_masquee}), revision


def enregistrer(utilisateur_id, configuration, revision):
    valeur = json.dumps(normaliser(configuration), ensure_ascii=False, separators=(",", ":"))
    try:
        if revision == 0:
            db.session.add(PreferenceAccueil(utilisateur_id=utilisateur_id,
                configuration=valeur, revision=1, date_modification=utcnow()))
        else:
            resultat = db.session.execute(update(PreferenceAccueil).where(
                PreferenceAccueil.utilisateur_id == utilisateur_id,
                PreferenceAccueil.revision == revision,
            ).values(configuration=valeur, revision=revision + 1, date_modification=utcnow()))
            if resultat.rowcount != 1:
                raise ConflitAccueil("Tes réglages viennent de changer dans une autre fenêtre. Recharge la page avant de les enregistrer.")
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ConflitAccueil("Ton accueil a déjà été modifié dans une autre fenêtre. Recharge la page pour retrouver tes derniers réglages.") from None
    except (ConflitAccueil, SQLAlchemyError):
        db.session.rollback()
        raise
