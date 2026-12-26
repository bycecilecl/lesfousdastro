from flask import Blueprint
from config.approfondissement_rapport import APPROFONDISSEMENT_RAPPORT
from flask import render_template, request, redirect
from utils.email_sender import envoyer_email_contact
from utils.google.sheets_writer import ajouter_email_au_sheet
from utils.brevo_contacts import ajouter_contact_brevo
import os
import requests

pages_bp = Blueprint("pages_bp", __name__)

@pages_bp.app_context_processor
def injecter_promotion_analyses():
    from config.products import load_products
    from config.analysis_promotion import promotion_context
    return promotion_context(load_products())


def verifier_turnstile():
    token = request.form.get("cf-turnstile-response", "").strip()
    secret = os.getenv("TURNSTILE_SECRET_KEY", "").strip()

    if not token or not secret:
        return False

    try:
        reponse = requests.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data={
                "secret": secret,
                "response": token,
                "remoteip": request.remote_addr,
            },
            timeout=8,
        )

        resultat = reponse.json()

    except (requests.RequestException, ValueError):
        return False

    return (
        resultat.get("success") is True
        and resultat.get("hostname")
        in {"lesfousdastro.fr", "www.lesfousdastro.fr"}
    )

@pages_bp.app_context_processor
def injecter_cle_turnstile():
    return {
        "turnstile_site_key": os.getenv(
            "TURNSTILE_SITE_KEY",
            "",
        ).strip()
    }

@pages_bp.route("/analyses")
def analyses():
    from config.products import presentation_offre_rs
    return render_template("pages/analyses.html", active="analyses", **presentation_offre_rs())

@pages_bp.route("/boutique")
def boutique():
    from config.boutique import EBOOKS
    from config.cadeaux import catalogue
    cadeaux = catalogue()
    return render_template("pages/boutique.html", active="boutique", ebooks=EBOOKS,
        cadeaux=cadeaux, prix_cadeau_min=min((p["price_cents"] for p in cadeaux), default=None))


@pages_bp.route("/abonnements", methods=["GET", "POST"])
def abonnements():
    from flask import current_app, make_response, redirect, request, session, url_for
    from extensions import db
    from utils.auth_espace import jeton_csrf_espace, limiter_formulaire, verifier_csrf_espace
    from utils.attente_espace_astral import CONSENTEMENT, email_valide, inscrire, stockage_pret
    pret = stockage_pret()
    erreur, code, email = None, 200, ""
    if request.method == "POST":
        if request.content_length is not None and request.content_length > 8192:
            from flask import abort
            abort(413)
        verifier_csrf_espace()
        try:
            if not pret:
                raise ValueError("La liste d’attente n’est pas encore ouverte. Reviens dans quelques instants.")
            email = email_valide(request.form.get("email"))
            if not limiter_formulaire("attente_espace_astral", email):
                erreur, code = "Trop de tentatives. Réessaie un peu plus tard.", 429
            elif request.form.get("consentement") != "oui":
                raise ValueError("Confirme que tu souhaites recevoir l’email d’ouverture.")
            else:
                # Champ invisible anti-robot. Même réponse, sans création d'inscription.
                if not request.form.get("site_web"):
                    inscrire(email)
                session["attente_espace_astral_message"] = "Ta demande est enregistrée. Je te préviendrai à l’ouverture d’Espace Astral."
                return redirect(url_for("pages_bp.abonnements", _anchor="liste-attente-espace-astral"), code=303)
        except ValueError as exc:
            erreur, code = str(exc), 400
        except Exception:
            db.session.rollback()
            current_app.logger.warning("[ATTENTE ESPACE ASTRAL] Inscription non confirmée ; aucune adresse journalisée")
            erreur, code = "L’inscription n’a pas pu être confirmée. Tu peux réessayer.", 503
    reponse = make_response(render_template(
        "pages/abonnements.html", active="abonnements", attente_prete=pret,
        csrf_attente=jeton_csrf_espace(), consentement_attente=CONSENTEMENT,
        erreur_attente=erreur, email_attente=email,
        url_boussole=url_for("boussole.index") if "boussole.index" in current_app.view_functions
        else url_for("pages_bp.presentation_boussole"),
        message_attente=session.pop("attente_espace_astral_message", None),
    ), code)
    reponse.headers["Cache-Control"] = "private, no-store"
    return reponse


@pages_bp.route("/abonnements/boussole")
def presentation_boussole():
    from flask import url_for
    return redirect(url_for("boussole.index"))


@pages_bp.route("/abonnements-beta")
def offre_beta():
    from flask import redirect, url_for, request
    return redirect(url_for("pages_bp.abonnements"), code=303 if request.method == "POST" else 302)


@pages_bp.route("/offre-beta")
def ancienne_offre_beta():
    from flask import url_for
    return redirect(url_for("pages_bp.offre_beta"), code=302)

@pages_bp.route("/formations")
def formations():
    return render_template("pages/formations.html", active="formations")

@pages_bp.route("/ateliers")
def ateliers():
    return render_template("pages/ateliers.html", active="ateliers")


@pages_bp.route("/prestations")
def prestations():
    return render_template("pages/prestations.html", active="prestations",
                           approfondissement=APPROFONDISSEMENT_RAPPORT)

@pages_bp.route("/prestations/demande", methods=["POST"])
def demande_prestation():
    guidances = {
        "Guidance sur une question ou un domaine": (28, 2),
        "Guidance complète sur trois domaines": (63, 3),
    }
    prestations_autorisees = {
        "Lecture du Thème Natal",
        "Révolution Solaire",
        "Accompagnement en connaissance de soi",
        APPROFONDISSEMENT_RAPPORT["visio_libelle"],
    }

    prestations_autorisees.update(guidances)

    prestation = request.form.get(
        "prestation",
        "",
    ).strip()

    nom = request.form.get(
        "nom",
        "",
    ).strip()

    email = request.form.get(
        "email",
        "",
    ).strip()

    message = request.form.get(
        "message",
        "",
    ).strip()

    moyens_paiement = {"stripe": "Carte bancaire via Stripe", "paypal": "PayPal", "virement": "Virement bancaire"}
    moyen_paiement = request.form.get("moyen_paiement", "").strip()
    tarifs = {
        "Lecture du Thème Natal": 134,
        "Révolution Solaire": 114,
        "Accompagnement en connaissance de soi": 129,
        APPROFONDISSEMENT_RAPPORT["visio_libelle"]: APPROFONDISSEMENT_RAPPORT["visio_prix"],
    }

    tarifs.update({libelle: prix for libelle, (prix, _) in guidances.items()})
    domaines = [request.form.get(f"guidance_domaine_{numero}", "").strip() for numero in range(1, 4)]
    guidance_incomplete = (
        (prestation == "Guidance sur une question ou un domaine" and not message)
        or (prestation == "Guidance complète sur trois domaines" and any(not domaine or len(domaine) > 255 for domaine in domaines))
    )

    accord_contact = (
        request.form.get("accord_contact") == "1"
    )

    if (
        prestation not in prestations_autorisees
        or moyen_paiement not in moyens_paiement
        or not nom
        or not email
        or not accord_contact
        or guidance_incomplete
        or len(message) > 8000
    ):
        return render_template(
            "pages/prestations.html",
            active="prestations",
            approfondissement=APPROFONDISSEMENT_RAPPORT,
            demande_erreur=(
                "Merci de remplir les champs obligatoires "
                "et d’accepter d’être recontacté(e). Pour une guidance, précise ta question ou les trois domaines choisis."
            ),
        ), 400

    remise_virement = guidances[prestation][1] if prestation in guidances else 4
    remise = remise_virement if moyen_paiement == "virement" else 0
    montant = tarifs[prestation] - remise

    details_guidance = ""
    if prestation == "Guidance complète sur trois domaines":
        details_guidance = "Domaines demandés :\n" + "\n".join(f"{numero}. {domaine}" for numero, domaine in enumerate(domaines, 1))
    if prestation in guidances:
        details_guidance += "\nPDF par email sous 7 jours maximum après réception du paiement et des informations nécessaires."

    contenu = f"""
Nouvelle demande de prestation.

Prestation : {prestation}
Nom : {nom}
Email : {email}
Moyen de paiement souhaité : {moyens_paiement[moyen_paiement]}
Tarif : {tarifs[prestation]} EUR
Remise virement : {remise} EUR
Montant à régler : {montant} EUR
Paiement en attente. Envoie les instructions correspondantes au client.

{details_guidance}

Message :
{message or "Aucune précision renseignée."}

La personne a accepté d’être recontactée au sujet de cette demande.
"""

    email_envoye = envoyer_email_contact(
        nom=nom,
        email=email,
        sujet=f"Demande de prestation : {prestation}",
        message=contenu,
    )

    return render_template(
        "pages/prestations.html",
        active="prestations",
        approfondissement=APPROFONDISSEMENT_RAPPORT,
        demande_succes=email_envoye,
        demande_erreur=(
            None
            if email_envoye
            else "La demande n’a pas pu être envoyée. Merci de réessayer."
        ),
    )

# @pages_bp.route("/contact", methods=["GET", "POST"])
# def contact():
#     return render_template("pages/contact.html", active="contact")


@pages_bp.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        if not verifier_turnstile():
            return render_template(
                "pages/contact.html",
                active="contact",
                erreur=(
                    "La vérification anti-spam a échoué. "
                    "Merci de réessayer."
                ),
            ), 400
        nom = request.form.get("nom", "").strip()
        email = request.form.get("email", "").strip()
        sujet = request.form.get("sujet", "").strip()
        message = request.form.get("message", "").strip()
        newsletter = request.form.get("newsletter") == "oui"

        # Envoi du message
        email_envoye = envoyer_email_contact(
            nom=nom,
            email=email,
            sujet=sujet,
            message=message,
        )

        # Inscription newsletter
        # Inscription newsletter depuis le formulaire de contact
        if newsletter:
            try:
                ajouter_email_au_sheet(email, nom or "Inconnu")
                print(f"✅ Newsletter ajoutée au Google Sheet : {email}")
            except Exception as e:
                print(f"❌ Erreur Google Sheet newsletter : {e}")

            try:
                brevo_ok = ajouter_contact_brevo(
                    email=email,
                    nom=nom,
                    liste="site",
                )

                if brevo_ok:
                    print(f"✅ Newsletter ajoutée à Brevo : {email}")
                else:
                    print(f"❌ Échec ajout newsletter Brevo : {email}")

            except Exception as e:
                print(f"❌ Exception ajout newsletter Brevo : {e}")

        return render_template(
            "pages/contact.html",
            active="contact",
            succes=email_envoye,
            erreur=(
                None
                if email_envoye
                else "Le message n’a pas pu être envoyé. Merci de réessayer."
            ),
)

    return render_template("pages/contact.html", active="contact")


@pages_bp.route("/newsletter/inscription", methods=["POST"])
def inscription_newsletter():
    nom = request.form.get("newsletter_nom", "").strip()
    email = request.form.get("newsletter_email", "").strip()

    if not email:
        return render_template(
            "pages/contact.html",
            active="contact",
            newsletter_erreur="Merci de renseigner ton adresse email.",
        )

    try:
        ajouter_email_au_sheet(email, nom or "Inconnu")
        print(f"✅ Newsletter ajoutée au Google Sheet : {email}")

    except Exception as e:
        print(f"❌ Erreur Google Sheet newsletter : {e}")

        return render_template(
            "pages/contact.html",
            active="contact",
            newsletter_erreur="Une erreur est survenue. Merci de réessayer.",
        )

    try:
        brevo_ok = ajouter_contact_brevo(
            email=email,
            nom=nom,
            liste="site",
        )

        if brevo_ok:
            print(f"✅ Newsletter ajoutée à Brevo : {email}")
        else:
            print(f"❌ Échec ajout newsletter Brevo : {email}")

    except Exception as e:
        print(f"❌ Exception ajout newsletter Brevo : {e}")

    # return render_template(
    #     "pages/contact.html",
    #     active="contact",
    #     newsletter_succes=True,
    # )

    return redirect(request.referrer or "/")
