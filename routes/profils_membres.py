"""Profils et échanges choisis par les abonnés, sans publication automatique."""
from io import BytesIO
import re
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, send_file, url_for
from sqlalchemy.exc import IntegrityError

from extensions import db
from models.espace_personnel import (
    ConversationEntreMembres, ProfilCommunaute, ProfilMembrePartage, UtilisateurEspace, utcnow,
)
from utils.auth_espace import autoriser_tentative, utilisateur_connecte, verifier_csrf_espace
from utils.profils_membres import (
    acces, carte_du_membre, carte_partagee, contact_ouvert, profils_visibles,
    pseudo, stockage_pret, choix_partage, ville_cycles, villes_rl_partagees,
)

profils_membres_bp = Blueprint("profils_membres", __name__, url_prefix="/mon-espace/membres")


@profils_membres_bp.before_request
def proteger():
    utilisateur = utilisateur_connecte()
    if utilisateur is None:
        return redirect(url_for("espace_personnel.connexion", suivant=request.path))
    if not acces(utilisateur):
        return render_template("membres/acces.html"), 403
    if not stockage_pret():
        return render_template("membres/acces.html", preparation=True), 503
    if request.method == "POST":
        if request.content_length is not None and request.content_length > 65536:
            abort(413)
        verifier_csrf_espace()


@profils_membres_bp.after_request
def prive(reponse):
    reponse.headers["Cache-Control"] = "private, no-store, max-age=0"
    reponse.headers["Vary"] = "Cookie"
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["Referrer-Policy"] = "same-origin"
    return reponse


@profils_membres_bp.app_template_global()
def acces_profils_membres():
    return acces(utilisateur_connecte())


@profils_membres_bp.app_template_global()
def choix_partage_communautaire():
    return choix_partage(utilisateur_connecte())


def _fiche(identifiant):
    requete = profils_visibles().filter(ProfilMembrePartage.identifiant == str(identifiant))
    profil = requete.first()
    if profil is None:
        profil = ProfilMembrePartage.query.filter_by(identifiant=str(identifiant),
            utilisateur_id=utilisateur_connecte().id).first_or_404()
    return profil


@profils_membres_bp.route("")
def index():
    page = max(1, min(10000, request.args.get("page", 1, type=int)))
    profils = profils_visibles().order_by(ProfilMembrePartage.date_modification.desc(),
        ProfilMembrePartage.identifiant).offset((page - 1) * 12).limit(13).all()
    ids = {p.utilisateur_id for p in profils[:12]}
    noms = dict(db.session.query(ProfilCommunaute.utilisateur_id, ProfilCommunaute.pseudo).filter(
        ProfilCommunaute.utilisateur_id.in_(ids)).all()) if ids else {}
    noms = {identifiant: noms.get(identifiant, "Membre") for identifiant in ids}
    return render_template("membres/index.html", profils=profils[:12], noms=noms,
        villes_rl=villes_rl_partagees(profils[:12]), page=page, suite=len(profils) > 12)


@profils_membres_bp.route("/mon-profil", methods=["GET", "POST"])
def modifier():
    from utils.cartes_partagees import copie_validee, reference_partagee
    utilisateur = utilisateur_connecte()
    profil = db.session.get(ProfilMembrePartage, utilisateur.id)
    identite = db.session.get(ProfilCommunaute, utilisateur.id)
    carte = carte_du_membre(utilisateur.id)
    copie = copie_validee(utilisateur.id)
    version_partagee = reference_partagee(copie)
    ville_rl = ville_cycles(utilisateur.id)
    erreur = None
    if request.method == "POST":
        try:
            nom = request.form.get("pseudo", "").strip()
            ville = request.form.get("ville", "").strip()
            presentation = request.form.get("presentation", "").replace("\r\n", "\n").replace("\r", "\n").strip()
            if not 2 <= len(nom) <= 32 or "@" in nom or any(ord(c) < 32 for c in nom):
                raise ValueError("Choisis un pseudo de 2 à 32 caractères, sans adresse e-mail.")
            if len(ville) > 100 or any(ord(c) < 32 for c in ville):
                raise ValueError("La ville doit tenir en 100 caractères.")
            if len(presentation) > 2000 or "\x00" in presentation:
                raise ValueError("Ta présentation doit tenir en 2 000 caractères.")
            partage = request.form.get("partager_carte") == "1"
            if partage and copie is None:
                raise ValueError("Prépare et vérifie d’abord une version masquée de ta carte.")
            if partage and request.form.get("carte_reference_affichee") != version_partagee:
                raise ValueError("La version partagée a changé. Recharge la page pour la vérifier.")
            partage_ville_rl = request.form.get("partager_ville_rl") == "1"
            if partage_ville_rl and not ville_rl:
                raise ValueError("Choisis d’abord la ville de tes cycles avant de la partager.")
            if partage_ville_rl and request.form.get("ville_rl_affichee") != ville_rl:
                raise ValueError("La ville de tes cycles a changé. Recharge la page pour confirmer son partage.")
            profil = profil or ProfilMembrePartage(utilisateur_id=utilisateur.id, identifiant=str(uuid4()))
            identite = identite or ProfilCommunaute(utilisateur_id=utilisateur.id)
            identite.pseudo, identite.pseudo_cle = nom, nom.casefold()
            profil.visible = request.form.get("visible") == "1"
            profil.ville, profil.presentation = ville, presentation
            profil.afficher_ville = request.form.get("afficher_ville") == "1"
            profil.partager_carte, profil.carte_reference = partage, version_partagee if partage else None
            profil.partager_ville_rl = partage_ville_rl
            profil.ville_rl_reference = ville_rl if partage_ville_rl else None
            profil.accepter_messages = request.form.get("accepter_messages") == "1"
            profil.date_modification = utcnow()
            db.session.add_all((profil, identite))
            db.session.commit()
            flash("Tes choix de partage sont enregistrés.", "success")
            return redirect(url_for("profils_membres.modifier"), code=303)
        except IntegrityError:
            db.session.rollback()
            erreur = "Ce pseudo est déjà utilisé. Choisis-en un autre."
        except ValueError as exc:
            db.session.rollback()
            erreur = str(exc)
    carte_confirmee = bool(profil and profil.partager_carte and copie and
                           profil.carte_reference == version_partagee)
    saisie = request.form.to_dict() if request.method == "POST" else None
    if saisie is not None:
        if saisie.get("carte_reference_affichee") != version_partagee:
            saisie.pop("partager_carte", None)
        if saisie.get("ville_rl_affichee") != ville_rl:
            saisie.pop("partager_ville_rl", None)
    return render_template("membres/modifier.html", profil_partage=profil, identite=identite,
        carte_disponible=carte is not None, carte_preparee=copie is not None,
        carte_confirmee=carte_confirmee, carte_version=version_partagee,
        ville_rl=ville_rl, ville_rl_confirmee=bool(profil and profil.partager_ville_rl
            and ville_rl and profil.ville_rl_reference == ville_rl),
        saisie=saisie, erreur=erreur)


@profils_membres_bp.route("/ma-carte-partagee", methods=["GET", "POST"])
def preparer_carte():
    import json
    from utils import cartes_partagees as cp
    if not cp.stockage_pret():
        abort(503)
    utilisateur = utilisateur_connecte()
    original, reference = cp.source(utilisateur.id)
    erreur = None
    if request.method == "POST":
        try:
            cp.enregistrer(utilisateur.id, request.form)
            flash("Ta version pour le partage est prête. Tu peux maintenant choisir de l’afficher sur ton profil.", "success")
            return redirect(url_for("profils_membres.modifier"), code=303)
        except ValueError as exc:
            db.session.rollback()
            erreur = str(exc)
        except Exception:
            db.session.rollback()
            current_app.logger.warning("[CARTE PARTAGEE] Enregistrement non confirmé ; aucune donnée de naissance journalisée")
            erreur = "La préparation n’a pas pu être enregistrée. Prépare un nouvel aperçu avant de réessayer."
    copie = cp.copie_validee(utilisateur.id)
    recette = copie.recette if copie else json.dumps({"page": 1, "zone": [0, 0, 1, 1], "masques": []})
    if request.method == "POST":
        try:
            _, recette = cp.recette_valide(request.form.get("recette", ""))
        except ValueError:
            pass
    page = request.args.get("page", type=int)
    if page is not None:
        if not 1 <= page <= 100:
            abort(400)
        recette = json.dumps({"page": page, "zone": [0, 0, 1, 1], "masques": []})
    return render_template("membres/preparer_carte.html", original=original,
        source_reference=reference, recette=recette, page=json.loads(recette)["page"], erreur=erreur)


@profils_membres_bp.route("/ma-carte-partagee/source")
def source_carte():
    from utils.cartes_partagees import source
    from utils.images_cartes_natales import image_de_travail, webp
    original, reference = source(utilisateur_connecte().id)
    if original is None or request.args.get("reference") != reference:
        abort(404)
    page = request.args.get("page", 1, type=int)
    if page is None or not 1 <= page <= 100:
        abort(400)
    if not autoriser_tentative("carte_partagee_source", str(utilisateur_connecte().id), maximum=15, secondes=60):
        abort(429)
    try:
        image, _ = image_de_travail(original.contenu, page=page)
    except ValueError:
        abort(400)
    reponse = send_file(BytesIO(webp(image)), mimetype="image/webp", download_name="ma-carte-privee.webp",
        conditional=False, etag=False, max_age=0)
    reponse.headers["Content-Security-Policy"] = "sandbox; default-src 'none'; frame-ancestors 'self'"
    return reponse


@profils_membres_bp.route("/ma-carte-partagee/apercu", methods=["POST"])
def apercu_carte():
    from utils.cartes_partagees import preparer_apercu
    if not autoriser_tentative("carte_partagee_apercu", str(utilisateur_connecte().id), maximum=10, secondes=60):
        return jsonify(erreur="Attends une minute avant de préparer un autre aperçu."), 429
    try:
        contenu, jeton, _, _, _ = preparer_apercu(utilisateur_connecte().id,
            request.form.get("source_reference"), request.form.get("recette", ""))
    except ValueError as exc:
        return jsonify(erreur=str(exc)), 400
    except Exception:
        db.session.rollback()
        current_app.logger.warning("[CARTE PARTAGEE] Aperçu indisponible ; contenu non journalisé")
        return jsonify(erreur="L’aperçu est momentanément indisponible. Aucun partage n’a été activé."), 503
    reponse = send_file(BytesIO(contenu), mimetype="image/webp", download_name="apercu-carte-partagee.webp",
        conditional=False, etag=False, max_age=0)
    reponse.headers["X-Carte-Apercu-Token"] = jeton
    reponse.headers["Content-Security-Policy"] = "sandbox; default-src 'none'; frame-ancestors 'self'"
    return reponse


@profils_membres_bp.route("/ma-carte-partagee/fichier")
def ma_carte_preparee():
    from utils.cartes_partagees import copie_validee
    copie = copie_validee(utilisateur_connecte().id)
    if copie is None:
        abort(404)
    reponse = send_file(BytesIO(copie.contenu), mimetype="image/webp", download_name="ma-carte-pour-le-partage.webp",
        conditional=False, etag=False, max_age=0)
    reponse.headers["Content-Security-Policy"] = "sandbox; default-src 'none'; frame-ancestors 'self'"
    return reponse


@profils_membres_bp.route("/<uuid:identifiant>")
def fiche(identifiant):
    profil = _fiche(identifiant)
    moi = utilisateur_connecte().id == profil.utilisateur_id
    return render_template("membres/fiche.html", profil_partage=profil, nom=pseudo(profil.utilisateur_id),
        carte=carte_partagee(profil), moi=moi,
        ville_rl=villes_rl_partagees([profil]).get(profil.utilisateur_id),
        contact_possible=not moi and contact_ouvert(profil.utilisateur_id),
        mon_contact_ouvert=contact_ouvert(utilisateur_connecte().id))


@profils_membres_bp.route("/<uuid:identifiant>/carte")
def carte(identifiant):
    profil = _fiche(identifiant)
    document = carte_partagee(profil)
    if document is None:
        abort(404)
    reponse = send_file(BytesIO(document.contenu), mimetype="image/webp",
        download_name="carte-natale-partagee.webp", conditional=False, etag=False, max_age=0)
    reponse.headers["Content-Security-Policy"] = "sandbox; default-src 'none'; frame-ancestors 'self'"
    return reponse


def _afficher_echange(autre_id, conversation=None):
    from utils import messages_entre_membres as mp
    if not mp.stockage_pret():
        abort(503)
    utilisateur = utilisateur_connecte()
    if autre_id == utilisateur.id:
        abort(404)
    erreur, texte = None, request.form.get("texte", "")
    recu = request.form.get("nonce", "")
    nonce = recu if re.fullmatch(r"[a-f0-9]{32}", recu) else uuid4().hex
    if request.method == "POST":
        try:
            identifiant = mp.envoyer(utilisateur, autre_id, texte, recu)
            return redirect(url_for("profils_membres.echange", conversation_id=identifiant,
                _anchor="dernier-message"), code=303)
        except ValueError as exc:
            db.session.rollback()
            erreur, nonce = str(exc), uuid4().hex
        except Exception:
            db.session.rollback()
            current_app.logger.warning("[CONTACT MEMBRES] Envoi non confirmé ; contenu non journalisé")
            erreur = "L’envoi n’est pas confirmé. Ton texte est conservé ; actualise avant de réessayer."
    avant = request.args.get("avant", type=int)
    if "avant" in request.args and (avant is None or avant < 1):
        abort(400)
    messages, anciens = mp.lire(conversation, avant) if conversation else ([], False)
    if request.method == "GET" and conversation:
        mp.marquer_lus(utilisateur, conversation, messages)
    from routes.messagerie import _date
    return render_template("membres/echange.html", conversation=conversation, messages=messages,
        anciens=anciens, avant=avant, nom=pseudo(autre_id), erreur=erreur, texte=texte, nonce=nonce,
        peut_envoyer=contact_ouvert(utilisateur.id) and contact_ouvert(autre_id), date_message=_date)


@profils_membres_bp.route("/<uuid:identifiant>/message", methods=["GET", "POST"])
def contacter(identifiant):
    from utils import messages_entre_membres as mp
    profil = _fiche(identifiant)
    utilisateur = utilisateur_connecte()
    if not mp.stockage_pret():
        abort(503)
    un, deux = sorted((utilisateur.id, profil.utilisateur_id))
    conversation = ConversationEntreMembres.query.filter_by(membre_un_id=un, membre_deux_id=deux).first()
    if conversation and request.method == "GET":
        return redirect(url_for("profils_membres.echange", conversation_id=conversation.id))
    return _afficher_echange(profil.utilisateur_id, conversation)


@profils_membres_bp.route("/messages/<uuid:conversation_id>", methods=["GET", "POST"])
def echange(conversation_id):
    from utils import messages_entre_membres as mp
    if not mp.stockage_pret():
        abort(503)
    conversation = mp.autorisee(utilisateur_connecte(), conversation_id)
    return _afficher_echange(mp.correspondant(conversation, utilisateur_connecte()), conversation)
