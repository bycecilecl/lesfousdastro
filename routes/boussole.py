"""Souscription mensuelle publique, espace privé et webhook Stripe authentifié."""
from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, url_for

from extensions import db
from utils.auth_espace import autoriser_tentative, utilisateur_connecte, verifier_csrf_espace
from utils import boussole_mensuelle as moteur
from utils.offres_mensuelles_espace import ACCOMPAGNEMENT, BOUSSOLE, OFFRES, offre_mensuelle

boussole_bp = Blueprint("boussole", __name__, url_prefix="/mon-espace")


@boussole_bp.before_request
def proteger():
    if request.endpoint in {"boussole.webhook", "boussole.webhook_paypal"}:
        if moteur.configuration()["local"]:
            abort(404)
        return None
    if utilisateur_connecte() is None:
        suivant = request.full_path.rstrip("?") if request.method == "GET" else url_for("abonnement_client.mon_abonnement")
        return redirect(url_for("espace_personnel.connexion", suivant=suivant))
    if request.method == "POST":
        if request.content_length is not None and request.content_length > 16384:
            abort(413)
        verifier_csrf_espace()
        if not autoriser_tentative("boussole_action", str(utilisateur_connecte().id), maximum=20, secondes=3600):
            abort(429, "Trop de demandes. Réessaie un peu plus tard.")


@boussole_bp.after_request
def prive(reponse):
    reponse.headers["Cache-Control"] = "private, no-store"
    reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["Referrer-Policy"] = "same-origin"
    return reponse


@boussole_bp.route("/boussole")
def index():
    return render_template("espace_personnel/boussole.html", boussole=moteur.contexte(utilisateur_connecte(), BOUSSOLE))


@boussole_bp.route("/accompagnement-astral")
def accompagnement():
    return render_template("espace_personnel/boussole.html", boussole=moteur.contexte(utilisateur_connecte(), ACCOMPAGNEMENT))


def _page_contrat(ligne=None, **options):
    if ligne is None:
        ligne = moteur.trouver(utilisateur_connecte().id)
    endpoint = offre_mensuelle(ligne.formule)["endpoint"] if ligne else "abonnement_client.mon_abonnement"
    return url_for(endpoint, **options)


def _action(action, destination=None):
    try:
        resultat = action()
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "error")
    except Exception as exc:
        db.session.rollback()
        current_app.logger.warning("[BOUSSOLE] Opération à vérifier (%s), données privées non journalisées", type(exc).__name__)
        flash("L’opération reste à vérifier. Utilise « Actualiser mon abonnement » avant de recommencer un paiement.", "error")
    else:
        if isinstance(resultat, str) and resultat.startswith("https://"):
            return redirect(resultat, code=303)
        flash("Ton abonnement est actualisé. Aucun nouveau paiement n’a été lancé par cette vérification.", "success")
    return redirect(destination or _page_contrat(), code=303)


def _offre_demandee():
    formule = request.form.get("formule", BOUSSOLE)
    if formule not in OFFRES:
        abort(400)
    return offre_mensuelle(formule)


def _conditions_acceptees(offre):
    return (request.form.get("conditions") == "oui"
            and (offre["formule"] == BOUSSOLE or request.form.get("acces_immediat") == "oui"))


@boussole_bp.route("/boussole/souscrire", methods=["POST"])
def souscrire():
    offre = _offre_demandee()
    return _action(lambda: moteur.creer_checkout(utilisateur_connecte(), _conditions_acceptees(offre),
                   offre["formule"], request.form.get("prix")), url_for(offre["endpoint"]))


@boussole_bp.route("/boussole/retour")
def retour():
    # Un retour Stripe ne suffit jamais à attribuer un accès et ne déclenche pas de POST caché.
    ligne = moteur.trouver(utilisateur_connecte().id)
    if ligne is None or request.args.get("session_id") != ligne.session_stripe:
        abort(404)
    flash("Tu reviens de Stripe. Clique sur « Actualiser mon abonnement » pour vérifier ton paiement ; aucun nouveau débit ne sera lancé.", "success")
    return redirect(_page_contrat(ligne))


@boussole_bp.route("/boussole/actualiser", methods=["POST"])
def actualiser():
    return _action(lambda: moteur.actualiser(utilisateur_connecte()))


@boussole_bp.route("/boussole/paiement/changer", methods=["POST"])
def changer_paiement():
    fournisseur = request.form.get("fournisseur")
    if fournisseur not in {"stripe", "paypal"}:
        abort(400)

    def quitter():
        if fournisseur == "paypal":
            from utils.boussole_paypal import abandonner_paiement
            ligne = abandonner_paiement(utilisateur_connecte(), request.form.get("tentative"))
            flash("Tu as quitté cette tentative PayPal. Ferme son ancien onglet sans y valider de paiement ; tu peux maintenant choisir Stripe ou PayPal ci-dessous.", "success")
        else:
            ligne = moteur.abandonner_checkout(utilisateur_connecte(), request.form.get("tentative"))
            flash("L’ancienne page Stripe est fermée. Tu peux maintenant choisir PayPal ou Stripe ci-dessous.", "success")
        return ligne

    return _action(quitter)


@boussole_bp.route("/boussole/resilier", methods=["POST"])
def resilier():
    if request.form.get("confirmer") != "oui":
        flash("Confirme l’arrêt du renouvellement avant de continuer.", "error")
        return redirect(_page_contrat(), code=303)
    def arreter():
        ligne = moteur.resilier(utilisateur_connecte())
        if not ligne.annulation_fin_periode:
            raise ValueError("L’arrêt du renouvellement n’est pas encore confirmé. Actualise ton abonnement.")
        flash("Le renouvellement est arrêté. Tu gardes l’accès jusqu’à la fin de la période déjà payée.", "success")
        return ligne
    return _action(arreter)


@boussole_bp.route("/boussole/facturation", methods=["POST"])
def facturation():
    return _action(lambda: moteur.portail(utilisateur_connecte()))


@boussole_bp.route("/accompagnement-astral/contrats/<reference>")
def confirmation_contrat(reference):
    from models.espace_personnel import FactureBoussole
    if not moteur.stockage_pret():
        abort(404)
    facture = FactureBoussole.query.filter(FactureBoussole.id == reference,
        FactureBoussole.utilisateur_id == utilisateur_connecte().id,
        FactureBoussole.confirmation_texte.is_not(None)).first_or_404()
    return current_app.response_class(facture.confirmation_texte, mimetype="text/plain", headers={
        "Content-Disposition": 'attachment; filename="contrat-accompagnement-astral.txt"'})


@boussole_bp.route("/boussole/stripe/webhook", methods=["POST"])
def webhook():
    import os
    import stripe
    if not moteur.stockage_pret() or not os.getenv("STRIPE_WEBHOOK_SECRET_BOUSSOLE", "").startswith("whsec_"):
        abort(503)
    if request.content_length is None or request.content_length > 262144:
        abort(413)
    try:
        return jsonify(statut=moteur.traiter_notification(request.get_data(), request.headers.get("Stripe-Signature", "")))
    except (ValueError, stripe.error.SignatureVerificationError):
        db.session.rollback()
        abort(400)
    except Exception as exc:
        db.session.rollback()
        current_app.logger.warning("[BOUSSOLE] Notification Stripe non traitée (%s)", type(exc).__name__)
        abort(503)


@boussole_bp.route("/boussole/retractation", methods=["POST"])
def retractation():
    if request.form.get("confirmer") != "oui":
        abort(400, "Confirme ta rétractation avant d’envoyer la notification.")
    try:
        retour, nouveau = moteur.enregistrer_retractation(utilisateur_connecte())
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(_page_contrat(), code=303)
    if nouveau:
        from threading import Thread
        from utils.email_sender import envoyer_email_avec_analyse
        email, texte = utilisateur_connecte().email, moteur.accuse_retractation(retour)
        def envoyer_accuse():
            try:
                envoyer_email_avec_analyse(destinataire=email,
                    sujet="Rétractation de ton abonnement — accusé de réception", contenu_txt=texte, smtp_timeout=15)
            except Exception:
                # La notification reste conservée et son reçu reste téléchargeable.
                import logging
                logging.getLogger(__name__).warning("[BOUSSOLE] Accusé e-mail à vérifier ; reçu conservé en base.")
        Thread(target=envoyer_accuse, daemon=True).start()
    flash("Ta rétractation est enregistrée et transmise à Cécile pour traitement. Tu peux télécharger ton accusé de réception ci-dessous.", "success")
    return redirect(_page_contrat(_anchor="retractation-boussole"), code=303)


@boussole_bp.route("/boussole/retractation/<int:retour_id>/recu")
def recu_retractation(retour_id):
    from models.espace_personnel import RetourBetaMembre
    retour = RetourBetaMembre.query.filter(RetourBetaMembre.id == retour_id,
        RetourBetaMembre.utilisateur_id == utilisateur_connecte().id,
        RetourBetaMembre.page_concernee.in_(f"{libelle} · Rétractation" for libelle, *_ in OFFRES.values())).first_or_404()
    return current_app.response_class(moteur.accuse_retractation(retour), mimetype="text/plain", headers={
        "Content-Disposition": 'attachment; filename="retractation-abonnement.txt"'})


@boussole_bp.route("/boussole/paypal/souscrire", methods=["POST"])
def souscrire_paypal():
    from utils.boussole_paypal import creer
    offre = _offre_demandee()
    return _action(lambda: creer(utilisateur_connecte(), _conditions_acceptees(offre),
                   offre["formule"], request.form.get("prix")), url_for(offre["endpoint"]))


@boussole_bp.route("/boussole/paypal/retour")
def retour_paypal():
    ligne = moteur.trouver(utilisateur_connecte().id)
    if not ligne or ligne.fournisseur != "paypal" or request.args.get("subscription_id") != ligne.abonnement_paypal:
        abort(404)
    flash("Tu reviens de PayPal. Actualise ton abonnement pour vérifier le paiement, sans nouveau débit.", "success")
    return redirect(_page_contrat(ligne))


@boussole_bp.route("/boussole/paypal/abandonner", methods=["POST"])
def abandonner_paypal():
    from utils.boussole_paypal import abandonner_paiement

    def abandonner():
        ligne = abandonner_paiement(utilisateur_connecte(), request.form.get("tentative"))
        flash("Tu as quitté cette tentative PayPal. Ferme son ancien onglet sans y valider de paiement ; tu peux maintenant choisir Stripe ou PayPal ci-dessous.", "success")
        return ligne

    return _action(abandonner)


@boussole_bp.route("/boussole/paypal/webhook", methods=["POST"])
def webhook_paypal():
    from utils.boussole_paypal import notification, webhook_configure
    if not moteur.stockage_pret() or not webhook_configure():
        abort(503)
    if request.content_length is None or request.content_length > 262144:
        abort(413)
    try:
        return jsonify(statut=notification(request.get_json(), request.headers))
    except ValueError:
        db.session.rollback()
        abort(400)
    except Exception:
        db.session.rollback()
        current_app.logger.warning("[BOUSSOLE] Notification PayPal à vérifier ; aucun contenu privé affiché")
        abort(503)
