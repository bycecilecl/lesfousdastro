"""Communauté privée de l’espace astral."""
from datetime import datetime, timezone
import hashlib
import re
from uuid import uuid4
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, session, url_for
from sqlalchemy import case, func, inspect, select
from sqlalchemy.exc import IntegrityError

from extensions import db
from models.espace_personnel import (AbonnementEspace, CommentaireCommunaute, EntreeJournal,
    MessageSalonCommunaute, ProfilCommunaute, PublicationCommunaute,
    ReactionCommunaute, SignalementCommunaute, UtilisateurEspace, RessourceCommunaute, MotAccueil)
from utils.contenus_communaute import dernier_mot_publie, stockage_pret, valider_lien, valider_lien_drive
from utils.acces_abonnement import acces_abonnement
from utils.auth_espace import administratrice_connectee, autoriser_tentative, utilisateur_connecte, verifier_csrf_espace
from utils.avatars_espace import AVATARS_ESPACE

communaute_bp = Blueprint("communaute", __name__, url_prefix="/mon-espace/communaute")
GROUPE = "espace_astral"
GROUPE_BETA = "beta_dec2026"
REACTIONS = (
    {"cle": "like", "emoji": "👍", "libelle": "J’aime"},
    {"cle": "coeur", "emoji": "❤️", "libelle": "J’adore"},
    {"cle": "rire", "emoji": "😂", "libelle": "Ça me fait rire"},
    {"cle": "etoiles", "emoji": "✨", "libelle": "Ça m’inspire"},
)
MOTIFS_SIGNALEMENT = {
    "respect": "Propos blessants, insultes ou harcèlement",
    "interpretation": "Conseil ou interprétation personnelle non demandée",
    "vie_privee": "Informations privées partagées sans accord",
    "inquietude": "Ce contenu m’inquiète",
    "autre": "Autre raison",
}


def _json():
    return request.accept_mimetypes.best == "application/json"


def _utc(date):
    return date.replace(tzinfo=timezone.utc) if date.tzinfo is None else date.astimezone(timezone.utc)


def _groupes_visibles():
    if "groupes_communaute" not in g:
        if administratrice_connectee():
            g.groupes_communaute = (GROUPE, GROUPE_BETA)
        else:
            abonnement = AbonnementEspace.query.filter_by(utilisateur_id=utilisateur_connecte().id).first()
            formule = acces_abonnement(abonnement)["code"]
            g.groupes_communaute = {
                "accompagnement_astral": (GROUPE,),
                "beta_accompagnement": (GROUPE, GROUPE_BETA),
            }.get(formule, ())
    return g.groupes_communaute


@communaute_bp.before_request
def proteger():
    utilisateur = utilisateur_connecte()
    if not utilisateur:
        if _json():
            return jsonify(error="Reconnecte-toi pour retrouver le salon."), 401
        return redirect(url_for("espace_personnel.connexion", suivant="/mon-espace/communaute"))
    noms = set(inspect(db.session.get_bind(mapper=ProfilCommunaute)).get_table_names())
    stockage = {"profils_communaute", "publications_communaute", "commentaires_communaute", "messages_salon_communaute"} <= noms
    if not stockage:
        if _json():
            return jsonify(error="La communauté est en cours de préparation."), 503
        return render_template("communaute/acces.html", stockage=False), 503
    lecture_mot = request.method in {"GET", "HEAD"} and request.endpoint in {
        "communaute.mots_accueil", "communaute.lire_mot_accueil",
    }
    if request.endpoint != "communaute.mon_profil" and not lecture_mot and not _groupes_visibles():
        if _json():
            return jsonify(error="La communauté est incluse dans Accompagnement Astral."), 403
        return render_template("communaute/acces.html", stockage=True), 403
    if request.method == "POST":
        verifier_csrf_espace()


@communaute_bp.after_request
def prive(reponse):
    reponse.headers["Cache-Control"] = "private, no-store"
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    return reponse


def _profil():
    return db.session.get(ProfilCommunaute, utilisateur_connecte().id)


def _administrer():
    if not administratrice_connectee():
        abort(404)


def _ressource(identifiant):
    if not stockage_pret(RessourceCommunaute):
        abort(503)
    requete = RessourceCommunaute.query.filter(
        RessourceCommunaute.id == str(identifiant), RessourceCommunaute.groupe.in_(_groupes_visibles()),
    )
    if not administratrice_connectee():
        requete = requete.filter_by(publiee=True)
    return requete.first_or_404()


@communaute_bp.route("/ressources")
def ressources():
    pret = stockage_pret(RessourceCommunaute)
    page = max(1, min(10000, request.args.get("page", 1, type=int)))
    lignes = []
    if pret:
        requete = RessourceCommunaute.query.filter(RessourceCommunaute.groupe.in_(_groupes_visibles()))
        if not administratrice_connectee():
            requete = requete.filter_by(publiee=True)
        lignes = requete.order_by(RessourceCommunaute.date_creation.desc(), RessourceCommunaute.id.desc()).offset((page-1)*24).limit(25).all()
    return _rendre("ressources.html", ressources=lignes[:24], page=page, suite=len(lignes)>24, stockage=pret)


@communaute_bp.route("/ressources/ajouter", methods=["GET", "POST"])
def ajouter_ressource():
    _administrer()
    if not stockage_pret(RessourceCommunaute):
        abort(503)
    if request.method == "POST":
        try:
            titre, description = _texte("titre", 1, 140), _texte("description", 0, 2500)
            url_drive = valider_lien_drive(request.form.get("url_drive", ""))
            ressource = RessourceCommunaute(id=str(uuid4()), groupe=GROUPE,
                auteur_id=utilisateur_connecte().id, titre=titre, description=description,
                publiee=request.form.get("publiee") == "oui", url_drive=url_drive)
            db.session.add(ressource)
            db.session.commit()
        except ValueError as erreur:
            db.session.rollback()
            flash(str(erreur), "error")
        except Exception:
            db.session.rollback()
            flash("La ressource n’a pas pu être enregistrée. Réessaie depuis cette page.", "error")
        else:
            flash("Ta ressource est publiée." if ressource.publiee else "Ta ressource est conservée en brouillon.", "success")
            return redirect(url_for("communaute.ressources"))
    return _rendre("ressource_formulaire.html", ressource=None)


@communaute_bp.route("/ressources/<uuid:ressource_id>/modifier", methods=["GET", "POST"])
def modifier_ressource(ressource_id):
    _administrer()
    ressource = _ressource(ressource_id)
    if request.method == "POST":
        try:
            titre, description = _texte("titre", 1, 140), _texte("description", 0, 2500)
            url_drive = valider_lien_drive(request.form.get("url_drive", ""))
            ressource.titre, ressource.description = titre, description
            ressource.publiee = request.form.get("publiee") == "oui"
            ressource.url_drive = url_drive
            db.session.commit()
        except ValueError as erreur:
            db.session.rollback()
            flash(str(erreur), "error")
        except Exception:
            db.session.rollback()
            flash("La modification n’a pas pu être enregistrée. La version précédente est conservée.", "error")
        else:
            flash("Ta ressource est mise à jour.", "success")
            return redirect(url_for("communaute.ressources"))
    return _rendre("ressource_formulaire.html", ressource=ressource)


@communaute_bp.route("/ressources/<uuid:ressource_id>/retirer", methods=["POST"])
def retirer_ressource(ressource_id):
    _administrer()
    ressource = _ressource(ressource_id)
    ressource.publiee = False
    db.session.commit()
    flash("Ta ressource est retirée de la bibliothèque. Tu peux la republier depuis Modifier.", "success")
    return redirect(url_for("communaute.ressources"))


def _mot(identifiant):
    if not stockage_pret(MotAccueil):
        abort(503)
    requete = MotAccueil.query.filter_by(id=str(identifiant))
    if not administratrice_connectee():
        requete = requete.filter_by(publie=True)
    return requete.first_or_404()


@communaute_bp.route("/mots-de-cecile")
def mots_accueil():
    pret = stockage_pret(MotAccueil)
    page = max(1, min(10000, request.args.get("page", 1, type=int)))
    lignes = []
    if pret:
        requete = MotAccueil.query
        if not administratrice_connectee():
            requete = requete.filter_by(publie=True)
        lignes = requete.order_by(MotAccueil.date_publication.desc().nullslast(),
            MotAccueil.date_creation.desc(), MotAccueil.id.desc()).offset((page-1)*12).limit(13).all()
    mots = lignes[:12]
    from utils.reponses_mot_accueil import autorise
    return _rendre("mots_accueil.html", mots=mots, page=page, suite=len(lignes)>12, stockage=pret,
        peut_lire_reponses_mot=autorise(utilisateur_connecte()))


@communaute_bp.route("/mots-de-cecile/<uuid:mot_id>")
def lire_mot_accueil(mot_id):
    mot = _mot(mot_id)
    return redirect(url_for("reponses_mot.lire_mot", mot_id=mot.id))


@communaute_bp.route("/mot-accueil", methods=["GET", "POST"])
@communaute_bp.route("/mot-accueil/<uuid:mot_id>/modifier", methods=["GET", "POST"])
def administrer_accueil(mot_id=None):
    _administrer()
    if not stockage_pret(MotAccueil):
        abort(503)
    mot = _mot(mot_id) if mot_id else None
    dernier = dernier_mot_publie() if mot and mot.publie else None
    est_le_dernier_publie = dernier is not None and dernier.id == mot.id
    if request.method == "POST":
        action = request.form.get("action")
        if action in {"retirer_accueil", "remettre_accueil"}:
            if not est_le_dernier_publie:
                abort(409, "Le dernier mot publié a changé. Recharge la page.")
            mot.masque_accueil = action == "retirer_accueil"
            db.session.commit()
            flash("La une est vide. Ton mot reste dans les archives."
                  if mot.masque_accueil else "Ton mot est de nouveau à la une.", "success")
            return redirect(url_for("communaute.administrer_accueil", mot_id=mot.id), code=303)
        if action == "restaurer_archives":
            if mot is None or mot.publie or mot.date_publication is None:
                abort(409, "Ce mot ne peut pas être restauré dans les archives.")
            mot.publie = True
            mot.masque_accueil = True
            db.session.commit()
            flash("Ton mot est de nouveau lisible dans les archives.", "success")
            return redirect(url_for("communaute.administrer_accueil", mot_id=mot.id), code=303)
        if action == "retirer":
            if mot is None:
                abort(404)
            mot.publie = False
            db.session.commit()
            flash("Le mot est masqué pour les abonnés. Son texte reste conservé.", "success")
            return redirect(url_for("communaute.administrer_accueil", mot_id=mot.id))
        try:
            titre, texte = _texte("titre", 0, 140), _texte("texte", 1, 4000)
            url, libelle = valider_lien(request.form.get("url_lien", ""), request.form.get("libelle_lien", ""))
            publier = request.form.get("publie") == "oui"
            if mot is None:
                mot = MotAccueil(id=str(uuid4()), auteur_id=utilisateur_connecte().id)
                db.session.add(mot)
            mot.titre, mot.texte, mot.url_lien, mot.libelle_lien, mot.publie = titre, texte, url, libelle, publier
            maintenant = datetime.now(timezone.utc)
            if publier and mot.date_publication is None:
                mot.date_publication = maintenant
            mot.date_modification = maintenant
            db.session.commit()
        except ValueError as erreur:
            db.session.rollback()
            flash(str(erreur), "error")
        except Exception:
            db.session.rollback()
            flash("Ton mot n’a pas pu être enregistré. Les mots précédents restent conservés.", "error")
        else:
            flash("Ton mot est publié dans les archives." if publier
                  else "Ton mot est enregistré sans être visible des abonnés.", "success")
            return redirect(url_for("communaute.administrer_accueil", mot_id=mot.id))
    return _rendre("mot_accueil.html", mot=mot, est_le_dernier_publie=est_le_dernier_publie)


@communaute_bp.app_template_global()
def profil_communaute_du_membre():
    utilisateur = utilisateur_connecte()
    if not utilisateur or not inspect(db.session.get_bind(mapper=ProfilCommunaute)).has_table("profils_communaute"):
        return None
    return db.session.get(ProfilCommunaute, utilisateur.id)


def _url_pseudo(suivant=None, entree=None):
    suite = {"communaute_suivant": suivant} if suivant in {"publier", "salon"} else {}
    if suivant == "publier" and entree:
        suite["communaute_entree"] = entree
    return url_for("espace_personnel.profil", _anchor="pseudo-communaute", **suite)


def _identites(ids):
    if not ids:
        return {}
    lignes = db.session.execute(select(ProfilCommunaute, UtilisateurEspace.est_administratrice, UtilisateurEspace.avatar_personnage).join(
        UtilisateurEspace, UtilisateurEspace.id == ProfilCommunaute.utilisateur_id
    ).where(ProfilCommunaute.utilisateur_id.in_(ids))).all()
    from utils.profils_membres import liens_profils
    profils = liens_profils(ids)
    return {p.utilisateur_id: {"profil_url": profils.get(p.utilisateur_id), "pseudo": p.pseudo, "avatar": avatar if avatar in AVATARS_ESPACE else None,
        "creatrice": bool(admin), "couleur": p.utilisateur_id % 6} for p, admin, avatar in lignes}


def _rendre(nom, **contexte):
    return render_template("communaute/"+nom, mon_profil=_profil(), moi=utilisateur_connecte().id,
        moderatrice=administratrice_connectee(), nonce=uuid4().hex,
        signalements_prets=_signalements_prets(), **contexte)


def _signalements_prets():
    return inspect(db.session.get_bind(mapper=SignalementCommunaute)).has_table("signalements_communaute")


def _reactions_pretes():
    return inspect(db.session.get_bind(mapper=ReactionCommunaute)).has_table("reactions_communaute")


def _reactions(nature, ids):
    """Compteurs groupés et choix personnel ; aucune identité d’un autre membre."""
    if not ids:
        return {}
    lignes = db.session.execute(select(
        ReactionCommunaute.contenu_id, ReactionCommunaute.reaction, func.count(),
        func.max(case((ReactionCommunaute.utilisateur_id == utilisateur_connecte().id, 1), else_=0)),
    ).where(ReactionCommunaute.nature == nature, ReactionCommunaute.contenu_id.in_(ids))
        .group_by(ReactionCommunaute.contenu_id, ReactionCommunaute.reaction)).all()
    comptes = {(id, cle): (nombre, bool(mienne)) for id, cle, nombre, mienne in lignes}
    return {id: [{**choix, "nombre": comptes.get((id, choix["cle"]), (0, False))[0],
                  "selectionnee": comptes.get((id, choix["cle"]), (0, False))[1]}
                 for choix in REACTIONS] for id in ids}


def _publication(id):
    objet, _ = _contenu_du_groupe("publication", id)
    return objet


def _texte(champ, minimum, maximum):
    texte = request.form.get(champ, "").strip()
    if not minimum <= len(texte) <= maximum or "\x00" in texte:
        raise ValueError(f"Ce texte doit contenir entre {minimum} et {maximum} caractères.")
    return texte


def _nonce():
    valeur = request.form.get("nonce", "")
    if not re.fullmatch(r"[a-f0-9]{32}", valeur):
        raise ValueError("Recharge la page avant de publier.")
    return valeur


def _limiter(action, maximum):
    if not autoriser_tentative("communaute_"+action, str(utilisateur_connecte().id), maximum=maximum, secondes=60):
        if action == "reaction":
            raise ValueError("Tu as réagi plusieurs fois à la suite. Attends une minute avant de continuer.")
        if action == "signalement":
            raise ValueError("Tu as enregistré plusieurs signalements à la suite. Attends une minute avant de continuer.")
        raise ValueError("Tu as publié plusieurs messages à la suite. Attends une minute avant de continuer.")


def _sauver(objet):
    db.session.add(objet)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        deja = type(objet).query.filter_by(nonce=objet.nonce, utilisateur_id=utilisateur_connecte().id).first()
        if deja is None:
            raise ValueError("Le message n’a pas pu être enregistré. Recharge la page.") from None
        return deja
    return objet


@communaute_bp.route("")
@communaute_bp.route("/")
def index():
    page = max(1, min(10000, request.args.get("page", 1, type=int)))
    publications = PublicationCommunaute.query.filter(
        PublicationCommunaute.groupe.in_(_groupes_visibles()), PublicationCommunaute.retiree.is_(False),
    ).order_by(
        PublicationCommunaute.date_creation.desc(), PublicationCommunaute.id.desc()).offset((page-1)*12).limit(13).all()
    suite = len(publications) > 12
    publications = publications[:12]
    ids = [p.id for p in publications]
    nombres = dict(db.session.execute(select(CommentaireCommunaute.publication_id, func.count()).where(
        CommentaireCommunaute.publication_id.in_(ids), CommentaireCommunaute.retire.is_(False)
    ).group_by(CommentaireCommunaute.publication_id)).all()) if ids else {}
    return _rendre("index.html", publications=publications, page=page, suite=suite, nombres=nombres,
        identites=_identites({p.utilisateur_id for p in publications}))


@communaute_bp.route("/mon-profil", methods=["GET", "POST"])
def mon_profil():
    suivant = request.values.get("suivant")
    entree = request.values.get("entree", type=int)
    if request.method == "POST":
        try:
            pseudo = _texte("pseudo", 2, 32)
            if "@" in pseudo or any(ord(c) < 32 for c in pseudo):
                raise ValueError("Choisis un prénom ou un pseudo, sans adresse e-mail.")
            profil = _profil() or ProfilCommunaute(utilisateur_id=utilisateur_connecte().id)
            profil.pseudo, profil.pseudo_cle = pseudo, pseudo.casefold()
            db.session.add(profil)
            choix_partages = request.form.get("choix_partage_present") == "1"
            if choix_partages:
                from utils.profils_membres import enregistrer_choix_sous_pseudo
                enregistrer_choix_sous_pseudo(utilisateur_connecte(), request.form)
            db.session.commit()
            if suivant in {"publier", "salon"} and _groupes_visibles():
                flash("Ton pseudo est enregistré.", "success")
                destination = "communaute." + suivant
                return redirect(url_for(destination, **({"entree": entree} if suivant == "publier" and entree else {})))
            flash("Ton pseudo et tes choix de partage sont enregistrés." if choix_partages
                  else "Ton pseudo est enregistré.", "pseudo_success")
            return redirect(_url_pseudo())
        except IntegrityError:
            db.session.rollback()
            flash("Ce pseudo est déjà utilisé. Choisis-en un autre.", "pseudo_error")
        except ValueError as erreur:
            db.session.rollback()
            flash(str(erreur), "pseudo_error")
    return redirect(_url_pseudo(suivant, entree))


@communaute_bp.route("/publier", methods=["GET", "POST"])
def publier():
    if not _profil():
        return redirect(url_for("communaute.mon_profil", suivant="publier", entree=request.values.get("entree", type=int)))
    note = None
    entree_id = request.values.get("entree", type=int)
    if entree_id:
        note = EntreeJournal.query.filter_by(id=entree_id, utilisateur_id=utilisateur_connecte().id).first_or_404()
    if request.method == "POST":
        try:
            titre, texte, nonce = _texte("titre", 2, 140), _texte("texte", 5, 10000), _nonce()
            deja = PublicationCommunaute.query.filter_by(nonce=nonce, utilisateur_id=utilisateur_connecte().id).first()
            if deja:
                return redirect(url_for("communaute.fiche", publication_id=deja.id))
            if request.form.get("confirmer_partage") != "communaute":
                raise ValueError("Recharge la page et confirme le partage avec les membres de la communauté.")
            _limiter("publication", 5)
            publication = _sauver(PublicationCommunaute(groupe=GROUPE, utilisateur_id=utilisateur_connecte().id,
                titre=titre, texte=texte, nonce=nonce, entree_journal_id=note.id if note else None))
            return redirect(url_for("communaute.fiche", publication_id=publication.id))
        except ValueError as erreur:
            db.session.rollback()
            flash(str(erreur), "error")
    return _rendre("publier.html", note=note, publication=None, publication_beta=False)


@communaute_bp.route("/prises-de-conscience/<int:publication_id>/modifier", methods=["GET", "POST"])
def modifier(publication_id):
    publication = _publication(publication_id)
    if publication.utilisateur_id != utilisateur_connecte().id:
        abort(404)
    if request.method == "POST":
        try:
            titre, texte = _texte("titre", 2, 140), _texte("texte", 5, 10000)
            if request.form.get("confirmer_partage") != "oui":
                raise ValueError("Confirme le texte que tu souhaites partager.")
            publication.titre, publication.texte = titre, texte
            db.session.commit()
            return redirect(url_for("communaute.fiche", publication_id=publication.id))
        except ValueError as erreur:
            db.session.rollback()
            flash(str(erreur), "error")
    return _rendre("publier.html", publication=publication, note=None, publication_beta=publication.groupe == GROUPE_BETA)


@communaute_bp.route("/prises-de-conscience/<int:publication_id>", methods=["GET", "POST"])
def fiche(publication_id):
    publication = _publication(publication_id)
    if request.method == "POST":
        if not _profil():
            return redirect(url_for("communaute.mon_profil"))
        try:
            texte, nonce = _texte("texte", 1, 2000), _nonce()
            _limiter("commentaire", 10)
            _sauver(CommentaireCommunaute(publication_id=publication.id, utilisateur_id=utilisateur_connecte().id, texte=texte, nonce=nonce))
            return redirect(url_for("communaute.fiche", publication_id=publication.id)+"#discussion")
        except ValueError as erreur:
            db.session.rollback()
            flash(str(erreur), "error")
    commentaires = CommentaireCommunaute.query.filter_by(publication_id=publication.id, retire=False).order_by(CommentaireCommunaute.date_creation).all()
    return _rendre("fiche.html", publication=publication, commentaires=commentaires,
        publication_beta=publication.groupe == GROUPE_BETA,
        reactions=_reactions("commentaire", [c.id for c in commentaires]) if _reactions_pretes() else {},
        identites=_identites({publication.utilisateur_id}|{c.utilisateur_id for c in commentaires}))


@communaute_bp.route("/retirer/<nature>/<int:id>", methods=["POST"])
def retirer(nature, id):
    objet, _ = _contenu_du_groupe(nature, id, inclure_retires=True)
    if nature == "commentaire":
        _publication(objet.publication_id)
    if objet.utilisateur_id != utilisateur_connecte().id and not administratrice_connectee():
        abort(404)
    if nature == "publication":
        objet.retiree = True
    else:
        objet.retire = True
    db.session.commit()
    if _json():
        return jsonify(ok=True)
    destination = url_for("communaute.salon") if nature == "message" else url_for("communaute.fiche", publication_id=objet.publication_id) if nature == "commentaire" else url_for("communaute.index")
    return redirect(destination)


def _messages():
    return list(reversed(MessageSalonCommunaute.query.filter(
        MessageSalonCommunaute.groupe.in_(_groupes_visibles()), MessageSalonCommunaute.retire.is_(False),
    ).order_by(
        MessageSalonCommunaute.id.desc()).limit(80).all()))


def _message_json(message, identites, moi_id, moderatrice, signalements_prets=False, reactions=None, peut_reagir=False):
    auteur = identites.get(message.utilisateur_id, {"pseudo": "Membre", "couleur": 0})
    avatar = AVATARS_ESPACE.get(auteur.get("avatar"))
    moi = moi_id == message.utilisateur_id
    return {"id": message.id, "texte": message.texte, "pseudo": auteur["pseudo"],
        "historique_beta": message.groupe == GROUPE_BETA,
        "avatar": url_for("static", filename=avatar["fichier"]) if avatar else None,
        "profil_url": auteur.get("profil_url"),
        "couleur": auteur["couleur"], "creatrice": auteur.get("creatrice", False), "moi": moi,
        "date": _utc(message.date_creation).isoformat(),
        "reactions": reactions or [],
        "reagir": url_for("communaute.reagir", nature="message", id=message.id) if peut_reagir else None,
        "retirer": url_for("communaute.retirer", nature="message", id=message.id) if moi or moderatrice else None,
        "signaler": url_for("communaute.signaler", nature="message", id=message.id) if signalements_prets else None}


@communaute_bp.route("/salon")
def salon():
    utilisateur_id = utilisateur_connecte().id
    identifiant = request.args.get("mot")
    if identifiant is None:
        attente = session.pop("mot_accueil_pour_salon", None)
        if isinstance(attente, dict) and attente.get("utilisateur_id") == utilisateur_id:
            identifiant = attente.get("mot_id")
    mot = _mot(identifiant) if identifiant else None
    if mot is not None and not mot.publie:
        abort(404)
    texte_prepare = ""
    if mot is not None:
        if not _profil():
            session["mot_accueil_pour_salon"] = {"utilisateur_id": utilisateur_id, "mot_id": mot.id}
        date = _utc(mot.date_publication or mot.date_creation).astimezone(ZoneInfo("Europe/Paris")).strftime("%d/%m/%Y")
        texte_prepare = f"[A propos du mot de Cécile du {date}]\n\n"
    return _rendre("salon.html", mot_conversation=mot, texte_prepare=texte_prepare)


@communaute_bp.route("/salon/messages", methods=["GET", "POST"])
def messages():
    if request.method == "POST":
        if not _profil():
            return jsonify(error="Choisis ton pseudo avant de participer."), 409
        if request.form.get("audience_communaute") != "oui":
            return jsonify(error="Recharge le salon avant d’envoyer ton message."), 409
        try:
            texte, nonce = _texte("texte", 1, 1000), _nonce()
            deja = MessageSalonCommunaute.query.filter_by(nonce=nonce, utilisateur_id=utilisateur_connecte().id).first()
            if deja is None:
                _limiter("salon", 30)
                _sauver(MessageSalonCommunaute(groupe=GROUPE, utilisateur_id=utilisateur_connecte().id, texte=texte, nonce=nonce))
        except ValueError as erreur:
            db.session.rollback()
            return jsonify(error=str(erreur)), 400
    derniers = _messages()
    identites = _identites({m.utilisateur_id for m in derniers})
    if request.method == "POST" and not _json():
        return redirect(url_for("communaute.salon"))
    moi_id, moderatrice = utilisateur_connecte().id, administratrice_connectee()
    signalements_prets = _signalements_prets()
    reactions = _reactions("message", [m.id for m in derniers]) if _reactions_pretes() else {}
    peut_reagir = bool(reactions) and _profil() is not None
    return jsonify(messages=[_message_json(m, identites, moi_id, moderatrice, signalements_prets,
        reactions.get(m.id), peut_reagir) for m in derniers], nonce=uuid4().hex)


@communaute_bp.route("/reagir/<nature>/<int:id>", methods=["POST"])
def reagir(nature, id):
    if nature not in {"commentaire", "message"}:
        abort(404)
    objet, _ = _contenu_du_groupe(nature, id)
    if not _reactions_pretes():
        if _json():
            return jsonify(error="Les réactions sont en cours de préparation."), 503
        abort(503)
    if not _profil():
        if _json():
            return jsonify(error="Choisis ton pseudo avant de réagir."), 409
        return redirect(_url_pseudo())
    try:
        choix = request.form.get("reaction")
        if choix not in {"", *(r["cle"] for r in REACTIONS)}:
            raise ValueError("Choisis une des réactions proposées.")
        _limiter("reaction", 60)
        ligne = ReactionCommunaute.query.filter_by(nature=nature, contenu_id=id,
            utilisateur_id=utilisateur_connecte().id).first()
        # Le client envoie le choix voulu (vide = retrait), pas une bascule :
        # renvoyer la même demande ne doit pas inverser une réaction.
        if not choix:
            if ligne is not None:
                db.session.delete(ligne)
        elif ligne is None:
            db.session.add(ReactionCommunaute(nature=nature, contenu_id=id,
                utilisateur_id=utilisateur_connecte().id, reaction=choix))
        else:
            ligne.reaction = choix
        db.session.commit()
    except (ValueError, IntegrityError) as erreur:
        db.session.rollback()
        message = str(erreur) if isinstance(erreur, ValueError) else "Ta réaction a changé dans une autre fenêtre. Recharge avant de réessayer."
        if _json():
            return jsonify(error=message), 409 if isinstance(erreur, IntegrityError) else 400
        flash(message, "error")
        return redirect(_source_contenu(nature, objet))
    if _json():
        return jsonify(reactions=_reactions(nature, [id])[id])
    return redirect(_source_contenu(nature, objet))


def _contenu_du_groupe(nature, id, *, inclure_retires=False):
    """Contrôle le groupe côté serveur, y compris celui du parent d’un commentaire."""
    modele = {"publication": PublicationCommunaute, "commentaire": CommentaireCommunaute,
              "message": MessageSalonCommunaute}.get(nature)
    if modele is None:
        abort(404)
    objet = db.session.get(modele, id)
    if objet is None:
        abort(404)
    parent = db.session.get(PublicationCommunaute, objet.publication_id) if nature == "commentaire" else objet
    if parent is None or parent.groupe not in _groupes_visibles():
        abort(404)
    retire = objet.retiree if nature == "publication" else objet.retire
    if not inclure_retires and (retire or (nature == "commentaire" and parent.retiree)):
        abort(404)
    return objet, parent.groupe


def _source_contenu(nature, objet):
    if nature == "message":
        return url_for("communaute.salon", _anchor=f"message-{objet.id}")
    return url_for("communaute.fiche", publication_id=objet.id if nature == "publication" else objet.publication_id,
                   _anchor=None if nature == "publication" else f"commentaire-{objet.id}")


@communaute_bp.route("/signaler/<nature>/<int:id>", methods=["GET", "POST"])
def signaler(nature, id):
    if not _signalements_prets():
        abort(503, "Les signalements sont en cours de préparation.")
    objet, groupe = _contenu_du_groupe(nature, id)
    titre = objet.titre if nature == "publication" else "Commentaire" if nature == "commentaire" else "Message du tchat"
    texte_copie, auteur_id = objet.texte, objet.utilisateur_id
    source = _source_contenu(nature, objet)
    if request.method == "POST":
        try:
            motif = request.form.get("motif", "")
            precision = request.form.get("precision", "").strip()
            if motif not in MOTIFS_SIGNALEMENT:
                raise ValueError("Choisis la raison de ton signalement.")
            if len(precision) > 2000 or "\x00" in precision:
                raise ValueError("La précision doit faire au maximum 2 000 caractères.")
            empreinte = hashlib.sha256((titre + "\n" + texte_copie).encode()).hexdigest()
            utilisateur_id = utilisateur_connecte().id
            deja = SignalementCommunaute.query.filter_by(signale_par=utilisateur_id,
                nature=nature, contenu_id=id, empreinte_contenu=empreinte).first()
            if deja is None:
                _limiter("signalement", 5)
                db.session.add(SignalementCommunaute(groupe=groupe, signale_par=utilisateur_id,
                    auteur_id=auteur_id, nature=nature, contenu_id=id,
                    empreinte_contenu=empreinte, titre_copie=titre, texte_copie=texte_copie,
                    motif=motif, precision=precision or None))
                db.session.commit()
            flash("Ton signalement est enregistré pour Cécile. Il reste privé.", "success")
            return redirect(source)
        except IntegrityError:
            db.session.rollback()
            if SignalementCommunaute.query.filter_by(signale_par=utilisateur_id, nature=nature,
                    contenu_id=id, empreinte_contenu=empreinte).first() is None:
                raise
            flash("Ton signalement est déjà enregistré pour Cécile.", "success")
            return redirect(source)
        except ValueError as erreur:
            db.session.rollback()
            flash(str(erreur), "error")
    return _rendre("signaler.html", nature=nature, contenu=objet, titre=titre, source=source,
        motifs=MOTIFS_SIGNALEMENT)


@communaute_bp.route("/signalements")
def signalements():
    if not administratrice_connectee():
        abort(404)
    archives = request.args.get("traites") == "1"
    page = max(1, min(10000, request.args.get("page", 1, type=int)))
    lignes = (SignalementCommunaute.query.filter(
        SignalementCommunaute.groupe.in_(_groupes_visibles()), SignalementCommunaute.traite.is_(archives),
    )
        .order_by(SignalementCommunaute.date_creation.desc(), SignalementCommunaute.id.desc())
        .offset((page-1)*30).limit(31).all() if _signalements_prets() else [])
    return _rendre("signalements.html", signalements=lignes[:30], archives=archives,
        suite=len(lignes) > 30, page=page, motifs=MOTIFS_SIGNALEMENT,
        identites=_identites({s.signale_par for s in lignes[:30]} | {s.auteur_id for s in lignes[:30]}),
        utc=_utc, paris=ZoneInfo("Europe/Paris"))


@communaute_bp.route("/signalements/<int:id>/traiter", methods=["POST"])
def traiter_signalement(id):
    if not administratrice_connectee():
        abort(404)
    if not _signalements_prets():
        abort(503)
    signalement = SignalementCommunaute.query.filter(
        SignalementCommunaute.id == id, SignalementCommunaute.groupe.in_(_groupes_visibles()),
    ).first_or_404()
    action = request.form.get("action")
    if action not in {"traiter", "retirer"}:
        abort(400)
    if action == "retirer":
        objet, groupe = _contenu_du_groupe(signalement.nature, signalement.contenu_id, inclure_retires=True)
        if signalement.nature == "publication":
            objet.retiree = True
        else:
            objet.retire = True
        # Plusieurs personnes peuvent avoir signalé le même contenu.
        SignalementCommunaute.query.filter_by(groupe=groupe, nature=signalement.nature,
            contenu_id=signalement.contenu_id, traite=False).update({
                "traite": True, "traite_le": datetime.now(timezone.utc), "traite_par": utilisateur_connecte().id},
                synchronize_session="fetch")
    else:
        signalement.traite, signalement.traite_le, signalement.traite_par = True, datetime.now(timezone.utc), utilisateur_connecte().id
    db.session.commit()
    flash("Contenu retiré du groupe et signalement traité." if action == "retirer" else "Signalement marqué comme traité.", "success")
    return redirect(url_for("communaute.signalements"))
