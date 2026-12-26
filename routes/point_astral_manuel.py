"""Demandes de Point Astral réalisées personnellement par Cécile."""
from datetime import date, datetime
from decimal import Decimal
import secrets

from flask import Blueprint, abort, current_app, make_response, redirect, render_template, request, session, url_for

from extensions import db
from models.commandes import Beneficiaire, Client, Commande, LigneCommande, Paiement, StatutCommande, StatutPaiement
from utils.auth_espace import jeton_csrf_espace, limiter_formulaire, verifier_csrf_espace
from utils.attente_espace_astral import email_valide


point_astral_manuel_bp = Blueprint("point_astral_manuel", __name__)
PAIEMENTS = {"virement": ("Virement bancaire", Decimal("49.00")),
             "stripe": ("Stripe (carte bancaire)", Decimal("53.00")),
             "paypal": ("PayPal", Decimal("53.00"))}


def valider(formulaire):
    infos = {}
    for cle, maximum in (("prenom", 120), ("nom", 120), ("lieu_naissance", 255)):
        infos[cle] = formulaire.get(cle, "").strip()
        if not infos[cle] or len(infos[cle]) > maximum:
            raise ValueError("Renseigne ton prénom, ton nom et ton lieu de naissance (ville et pays).")
    infos["email"] = email_valide(formulaire.get("email"))
    try:
        infos["date_naissance"] = date.fromisoformat(formulaire.get("date_naissance", ""))
        infos["heure_naissance"] = datetime.strptime(formulaire.get("heure_naissance", ""), "%H:%M").time()
        if infos["date_naissance"] > date.today():
            raise ValueError
    except ValueError:
        raise ValueError("Renseigne une date de naissance passée ou actuelle et une heure de naissance valide.") from None
    infos["paiement"] = formulaire.get("paiement", "")
    if infos["paiement"] not in PAIEMENTS:
        raise ValueError("Choisis un moyen de paiement.")
    if formulaire.get("confidentialite") != "oui":
        raise ValueError("Confirme que tu as pris connaissance de l’utilisation de tes informations.")
    return infos


def enregistrer(infos):
    montant = PAIEMENTS[infos["paiement"]][1]
    remise = Decimal("53.00") - montant
    client = Client.query.filter_by(email=infos["email"]).first()
    if client is None:
        client = Client(prenom=infos["prenom"], nom=infos["nom"], email=infos["email"])
        db.session.add(client)
    beneficiaire = Beneficiaire(
        prenom=infos["prenom"], nom=infos["nom"],
        date_naissance=infos["date_naissance"], heure_naissance=infos["heure_naissance"],
        lieu_naissance=infos["lieu_naissance"], infos_completes=True,
    )
    commande = Commande(
        prestation="Point Astral manuel", client=client, beneficiaire=beneficiaire,
        prix_normal=Decimal("53.00"), montant_remise=remise, prix_convenu=montant,
        statut=StatutCommande.EN_ATTENTE_PAIEMENT,
        delai_annonce="PDF sous 7 jours maximum après réception du paiement et des informations complètes",
    )
    commande.definir_token()
    commande.lignes.append(LigneCommande(
        code_produit="point_astral_manuel", libelle="Point Astral interprété par Cécile",
        quantite=1, prix_unitaire=Decimal("53.00"), montant_remise=remise, montant_total=montant,
    ))
    commande.paiements.append(Paiement(
        devise="EUR", montant=montant, prestataire=infos["paiement"],
        moyen_paiement=infos["paiement"], statut=StatutPaiement.EN_ATTENTE,
    ))
    db.session.add(commande)
    db.session.commit()
    return commande


@point_astral_manuel_bp.route("/prestations/point-astral", methods=["GET", "POST"])
def formulaire():
    erreur, code = None, 200
    if request.method == "POST":
        if request.content_length is not None and request.content_length > 8192:
            abort(413)
        verifier_csrf_espace()
        nonce = request.form.get("demande_token", "")
        derniere = session.get("point_astral_manuel_confirmation", {})
        if nonce and nonce == derniere.get("token"):
            return redirect(url_for("point_astral_manuel.confirmation"), code=303)
        attendu = session.get("point_astral_manuel_token", "")
        if not attendu or not secrets.compare_digest(nonce.encode("utf-8"), attendu.encode("utf-8")):
            abort(400, "Recharge le formulaire avant de réessayer.")
        try:
            infos = valider(request.form)
            if request.form.get("site_web"):
                raise ValueError("La demande n’a pas pu être envoyée.")
            if not limiter_formulaire("point_astral_manuel", infos["email"]):
                erreur, code = "Trop de tentatives. Réessaie plus tard.", 429
            else:
                commande = enregistrer(infos)
                reference = commande.reference
                session["point_astral_manuel_confirmation"] = {"reference": reference, "token": nonce}
                session.pop("point_astral_manuel_token", None)
                # La demande est conservée même si la notification échoue.
                try:
                    from utils.email_sender import envoyer_email_avec_analyse
                    succes = envoyer_email_avec_analyse(
                        destinataire="contact@lesfousdastro.fr",
                        sujet=f"Demande Point Astral manuel {reference}",
                        contenu_txt=(
                            f"Référence : {reference}\n"
                            f"Prénom : {infos['prenom']}\nNom : {infos['nom']}\nEmail : {infos['email']}\n"
                            f"Naissance : {infos['date_naissance'].strftime('%d/%m/%Y')} à {infos['heure_naissance'].strftime('%H:%M')}\n"
                            f"Lieu : {infos['lieu_naissance']}\n"
                            f"Paiement choisi : {PAIEMENTS[infos['paiement']][0]}\n"
                            f"Montant : {PAIEMENTS[infos['paiement']][1]} EUR\n"
                            "Paiement en attente. Envoie au client les instructions de paiement.\n"
                            "PDF sous 7 jours maximum après réception du paiement et des informations complètes."
                        ), smtp_timeout=15,
                    )
                except Exception:
                    succes = False
                if not succes:
                    current_app.logger.error("Notification Point Astral manuel non confirmée pour %s ; demande conservée", reference)
                return redirect(url_for("point_astral_manuel.confirmation"), code=303)
        except ValueError as exc:
            db.session.rollback()
            erreur, code = str(exc), 400
        except Exception:
            db.session.rollback()
            current_app.logger.error("Enregistrement Point Astral manuel non confirmé")
            erreur, code = "La demande n’a pas pu être enregistrée. Réessaie plus tard ou écris à contact@lesfousdastro.fr.", 503
    if "point_astral_manuel_token" not in session:
        session["point_astral_manuel_token"] = secrets.token_urlsafe(32)
    reponse = make_response(render_template(
        "pages/point_astral_manuel.html", active="prestations", erreur=erreur,
        valeurs=request.form if request.method == "POST" else {},
        csrf_token=jeton_csrf_espace(), demande_token=session["point_astral_manuel_token"],
    ), code)
    reponse.headers["Cache-Control"] = "private, no-store"
    return reponse


@point_astral_manuel_bp.get("/prestations/point-astral/confirmation")
def confirmation():
    demande = session.get("point_astral_manuel_confirmation")
    if not demande:
        return redirect(url_for("point_astral_manuel.formulaire"))
    reponse = make_response(render_template("pages/point_astral_manuel.html", active="prestations", confirmation=demande))
    reponse.headers["Cache-Control"] = "private, no-store"
    return reponse
