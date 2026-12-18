"""Parcours cadeaux additionnel ; ne remplace aucun checkout existant."""
import hmac
import re
import secrets
import uuid
from pathlib import Path
import click
from flask import (Blueprint, abort, current_app, redirect, render_template,
                   request, session, url_for, jsonify, send_file)
from sqlalchemy import update
from config.cadeaux import (PRODUITS_CADEAUX, CONTENUS_CADEAUX, actif, catalogue, mode, option,
                            verifier_configuration, secret)
from config.products import PRODUCTS
from extensions import db
from models.cadeaux import BonCadeau, LimiteBonCadeau
from services.cadeaux import (bon_par_code, bon_par_jeton, code_du_bon,
    confirmer_paiement, creer_session, empreinte, envoyer_carte, generer,
    jeton_carte, limiter, proprietaire, reserver, stripe_api, valider_infos)

cadeaux_bp = Blueprint("cadeaux", __name__, url_prefix="/bons-cadeaux")


def csrf():
    if "csrf_cadeau" not in session:
        session["csrf_cadeau"] = secrets.token_urlsafe(32)
    return session["csrf_cadeau"]


def verifier_csrf():
    attendu = session.get("csrf_cadeau", "")
    recu = request.form.get("csrf_token", "")
    if not attendu or not hmac.compare_digest(attendu.encode(), recu.encode()):
        abort(400, "Ta session a expiré. Recharge la page.")


def erreur(texte, statut=400):
    return render_template("cadeaux/message.html", message=texte), statut


def verifie():
    identifiant = session.get("cadeau_verifie")
    if not identifiant:
        return None
    bon = db.session.get(BonCadeau, identifiant)
    if bon and bon.etat == "paid" and bon.mode == mode():
        return {"id": bon.id, "produit": bon.produit, "libelle": bon.libelle}
    if bon and bon.etat in {"running", "complete", "review", "revoked"} and session.get("cadeau_proprietaire") and hmac.compare_digest(bon.proprietaire_hash or "", proprietaire()):
        session["cadeau_utilise"] = bon.id
    session.pop("cadeau_verifie", None)
    return None


@cadeaux_bp.before_request
def disponibilite():
    if request.endpoint == "cadeaux.offrir":
        return None
    try:
        secret()
    except ValueError:
        return erreur("Les bons cadeaux ne sont pas encore ouverts. Reviens un peu plus tard.", 503)


@cadeaux_bp.app_context_processor
def contexte():
    return {"cadeau_csrf": csrf, "cadeau_verifie": verifie(),
            "cadeaux_vente_ouverte": actif("CADEAUX_VENTE_ENABLED")}


@cadeaux_bp.after_app_request
def prive(reponse):
    if request.blueprint == "cadeaux" or session.get("cadeau_verifie"):
        reponse.headers["Cache-Control"] = "no-store, private"
        reponse.headers["Referrer-Policy"] = "no-referrer"
        reponse.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    return reponse


@cadeaux_bp.get("/")
def offrir():
    if request.args.get("nouveau") or "cadeau_achat" not in session:
        session["cadeau_achat"] = str(uuid.uuid4())
    return render_template("cadeaux/offrir.html", produits=catalogue(),
                           mode_test=mode() == "test")


@cadeaux_bp.post("/acheter")
def acheter():
    verifier_csrf()
    if request.form.get("cgv") != "on":
        return erreur("Accepte les conditions générales de vente avant de commander.")
    if not actif("CADEAUX_VENTE_ENABLED"):
        return erreur("Les bons cadeaux ne sont pas encore en vente.", 503)
    try:
        verifier_configuration()
        if not limiter("achat", maximum=8, secondes=3600):
            return erreur("Trop de tentatives. Réessaie un peu plus tard.", 429)
        produit = request.form.get("produit", "")
        selection = next((p for p in catalogue() if p["key"] == produit), None)
        email = request.form.get("email", "").strip().lower()
        destinataire = request.form.get("destinataire", "").strip()
        message = request.form.get("message", "").strip()
        if selection is None or len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            return erreur("Choisis une analyse et renseigne une adresse email valide.")
        if len(destinataire) > 100 or len(message) > 600:
            return erreur("Le prénom ou le message est trop long.")
        identifiant = session.get("cadeau_achat")
        if not identifiant or request.form.get("achat_id") != identifiant:
            return erreur("Recharge la page avant de commander.")
        bon = db.session.get(BonCadeau, identifiant)
        if bon:
            if (bon.produit, bon.email_acheteur, bon.destinataire, bon.message, bon.mode) != (produit, email, destinataire, message, mode()):
                return erreur("Une commande est déjà commencée. Reviens à la page cadeau pour en créer une autre.")
            if bon.stripe_session:
                paiement = stripe_api("checkout/sessions/" + bon.stripe_session)
                if paiement.get("status") == "open" and paiement.get("url"):
                    return redirect(paiement["url"], code=303)
                return redirect(url_for("cadeaux.retour", jeton=jeton_carte(bon)), code=303)
        else:
            prix = selection["price_cents"]
            if not isinstance(prix, int) or prix <= 0:
                raise ValueError("Prix catalogue invalide.")
            bon = BonCadeau(id=identifiant, produit=produit,
                libelle=selection["label"], montant=prix, produits=list(CONTENUS_CADEAUX[produit]), email_acheteur=email,
                destinataire=destinataire, message=message, mode=mode())
            bon.code_hash = empreinte(code_du_bon(bon))
            db.session.add(bon)
            db.session.commit()
        return redirect(creer_session(bon), code=303)
    except Exception:
        db.session.rollback()
        current_app.logger.error("Commande cadeau indisponible ; vérifier la configuration et le journal Stripe.")
        return erreur("Le paiement est momentanément indisponible. Aucun code n’a été émis. Si tu as déjà payé, contacte-moi avant de recommander.", 503)


@cadeaux_bp.get("/retour/<jeton>")
def retour(jeton):
    bon = bon_par_jeton(jeton)
    if not bon:
        abort(404)
    if bon.stripe_session:
        try:
            confirmer_paiement(bon.stripe_session)
        except Exception:
            db.session.rollback()
    return redirect(url_for("cadeaux.carte", jeton=jeton), code=303)


@cadeaux_bp.get("/carte/<jeton>")
def carte(jeton):
    bon = bon_par_jeton(jeton)
    if not bon:
        abort(404)
    if bon.etat == "pending":
        return render_template("cadeaux/attente.html", bon=bon, jeton=jeton), 202
    if bon.etat == "revoked":
        return erreur("Ce bon n’est plus actif. Contacte-moi avec ta référence de commande.", 409)
    return render_template("cadeaux/carte.html", bon=bon, code=code_du_bon(bon),
                           mode_test=bon.mode == "test")


@cadeaux_bp.post("/renvoyer/<jeton>")
def renvoyer(jeton):
    verifier_csrf()
    if not limiter("renvoi", maximum=3, secondes=3600):
        return erreur("Attends un peu avant de demander un nouvel envoi.", 429)
    bon = bon_par_jeton(jeton)
    if not bon:
        abort(404)
    # Un envoi en cours ne peut pas être doublé. Une erreur SMTP peut être ambiguë.
    if bon.email_etat == "failed":
        db.session.execute(update(BonCadeau).where(
            BonCadeau.id == bon.id, BonCadeau.email_etat == "failed",
        ).values(email_etat="pending"))
        db.session.commit()
    envoyer_carte(bon)
    return redirect(url_for("cadeaux.carte", jeton=jeton), code=303)


@cadeaux_bp.post("/verifier")
def verifier():
    verifier_csrf()
    if not limiter("code", maximum=15):
        return erreur("Trop de tentatives. Réessaie dans quelques minutes.", 429)
    bon = bon_par_code(request.form.get("code", ""))
    if not bon:
        return erreur("Ce code est invalide ou n’est pas disponible. Vérifie-le sur ta carte.")
    if bon.etat in {"complete", "running", "review"} and session.get("cadeau_proprietaire") and hmac.compare_digest(bon.proprietaire_hash or "", proprietaire()):
        session["cadeau_utilise"] = bon.id
        return redirect(url_for("cadeaux.resultat"), code=303)
    if bon.etat != "paid":
        return erreur("Ce code est invalide ou n’est plus disponible. Si tu l’as déjà utilisé, contacte-moi pour retrouver ton analyse.", 409)
    proprietaire()  # Cookie envoyé avant toute génération longue.
    session["cadeau_verifie"] = bon.id
    if bon.produit == "profil_amoureux_duo":
        return redirect(url_for("cadeaux.duo"), code=303)
    return redirect(url_for("main.index", _anchor="informations-personnelles"), code=303)


@cadeaux_bp.post("/annuler-verification")
def annuler_verification():
    verifier_csrf()
    session.pop("cadeau_verifie", None)
    return redirect(url_for("main.index"), code=303)


@cadeaux_bp.post("/utiliser")
def utiliser():
    verifier_csrf()
    # Un double POST retourne l’état ; il ne relance jamais le moteur.
    if session.get("cadeau_utilise") and not session.get("cadeau_verifie"):
        return redirect(url_for("cadeaux.resultat"), code=303)
    bon = db.session.get(BonCadeau, session.get("cadeau_verifie")) if session.get("cadeau_verifie") else None
    if not bon or bon.mode != mode() or request.form.get("product_key") != bon.produit:
        return erreur("Vérifie d’abord ton code cadeau sur la page des analyses.")
    if not actif("CADEAUX_GENERATION_ENABLED"):
        return erreur("La génération des bons cadeaux n’est pas encore ouverte. Ton code reste disponible.", 503)
    try:
        if bon.produit == "profil_amoureux_duo":
            from services.cadeaux_duo import valider_duo_cadeau
            infos = valider_duo_cadeau(request.form)
        else:
            infos = valider_infos(request.form)
    except ValueError as exc:
        return erreur(str(exc))
    if not reserver(bon, infos):
        db.session.refresh(bon)
        if session.get("cadeau_proprietaire") and hmac.compare_digest(bon.proprietaire_hash or "", proprietaire()):
            session["cadeau_utilise"] = bon.id
            session.pop("cadeau_verifie", None)
            return redirect(url_for("cadeaux.resultat"), code=303)
        return erreur("Ce bon est déjà utilisé ou en cours de traitement. Aucune nouvelle analyse n’a été lancée.", 409)
    session.pop("cadeau_verifie", None)
    session["cadeau_utilise"] = bon.id
    db.session.refresh(bon)
    generer(bon)
    return redirect(url_for("cadeaux.resultat"), code=303)


@cadeaux_bp.get("/resultat")
def resultat():
    identifiant = session.get("cadeau_verifie") or session.get("cadeau_utilise")
    bon = db.session.get(BonCadeau, identifiant) if identifiant else None
    if not bon or not session.get("cadeau_proprietaire") or not hmac.compare_digest(bon.proprietaire_hash or "", proprietaire()):
        abort(404)
    from services.cadeaux_commandes import rapports_du_bon
    return render_template("cadeaux/resultat.html", bon=bon, rapports=rapports_du_bon(bon))


@cadeaux_bp.get("/telecharger")
def telecharger():
    identifiant = session.get("cadeau_verifie") or session.get("cadeau_utilise")
    bon = db.session.get(BonCadeau, identifiant) if identifiant else None
    if not bon or bon.etat != "complete" or not session.get("cadeau_proprietaire") or not hmac.compare_digest(bon.proprietaire_hash or "", proprietaire()):
        abort(404)
    from services.cadeaux_commandes import lien_rapport
    lien = lien_rapport(bon, request.args.get("analyse"))
    if not lien:
        return erreur("Ce rapport n’est pas disponible. Contacte-moi avec ta référence : " + bon.id, 409)
    return redirect(lien, code=303)


@cadeaux_bp.post("/stripe-webhook")
def webhook():
    import stripe
    try:
        evenement = stripe.Webhook.construct_event(
            request.get_data(cache=False), request.headers.get("Stripe-Signature", ""),
            option("CADEAUX_STRIPE_WEBHOOK_" + mode().upper()),
        )
    except Exception:
        return jsonify(error="signature"), 400
    if evenement.get("livemode") is not (mode() == "live"):
        return jsonify(error="mode"), 400
    objet = evenement["data"]["object"]
    try:
        if evenement["type"] in {"checkout.session.completed", "checkout.session.async_payment_succeeded"}:
            if (objet.get("metadata") or {}).get("usage") == "bon_cadeau":
                confirmer_paiement(objet["id"])
        elif evenement["type"] in {"charge.refunded", "charge.dispute.created"}:
            # Un remboursement même partiel ou un litige suspend l’usage du bon.
            identifiant = objet.get("payment_intent")
            if identifiant:
                from models.analysis_orders import AnalysisOrder
                commandes = [bon.commande_id for bon in BonCadeau.query.filter_by(
                    stripe_payment=identifiant, mode=mode()).all() if bon.commande_id]
                db.session.execute(update(BonCadeau).where(
                    BonCadeau.stripe_payment == identifiant, BonCadeau.mode == mode(),
                ).values(etat="revoked"))
                if commandes:
                    db.session.execute(update(AnalysisOrder).where(
                        AnalysisOrder.id.in_(commandes), AnalysisOrder.provider == "gift",
                    ).values(status="revoked"))
                db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify(error="traitement"), 500
    return jsonify(ok=True)


@cadeaux_bp.cli.command("initialiser")
def initialiser():
    """Créer uniquement les deux nouvelles tables. À lancer par Cécile."""
    BonCadeau.__table__.create(db.engine, checkfirst=True)
    LimiteBonCadeau.__table__.create(db.engine, checkfirst=True)
    click.echo("Tables bons cadeaux prêtes. Aucun paiement, email ou appel IA effectué.")


@cadeaux_bp.get("/duo")
def duo():
    bon = db.session.get(BonCadeau, session.get("cadeau_verifie")) if session.get("cadeau_verifie") else None
    if not bon or bon.mode != mode() or bon.etat != "paid" or bon.produit != "profil_amoureux_duo":
        return erreur("Vérifie d’abord ton code cadeau pour les deux profils.")
    return render_template("cadeaux/duo.html", offre="profil_amoureux_duo",
        produit={"label": bon.libelle}, nombre=2, erreur=None)


@cadeaux_bp.get("/lire")
def lire():
    identifiant = session.get("cadeau_verifie") or session.get("cadeau_utilise")
    bon = db.session.get(BonCadeau, identifiant) if identifiant else None
    if not bon or bon.etat != "complete" or not session.get("cadeau_proprietaire") or not hmac.compare_digest(bon.proprietaire_hash or "", proprietaire()):
        abort(404)
    from services.cadeaux_commandes import rapports_du_bon
    produit = request.args.get("analyse")
    if produit not in {rapport["produit"] for rapport in rapports_du_bon(bon)}:
        abort(404)
    from services.nouvelles_offres_resultats import PRODUITS, afficher_resultat
    if produit not in PRODUITS:
        abort(404)
    from models.analysis_orders import AnalysisJob, AnalysisOrder
    commande = db.session.get(AnalysisOrder, bon.commande_id)
    if not commande or commande.status != "paid" or produit not in commande.products:
        abort(404)
    job = AnalysisJob.query.filter_by(order_id=commande.id, product=produit, status="complete").one_or_none()
    if job is None:
        abort(404)
    return afficher_resultat(job, dict(commande.beneficiary))
