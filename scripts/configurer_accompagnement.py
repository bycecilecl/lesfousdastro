"""Prépare les tarifs Stripe et PayPal en production, sans lancer de déploiement."""
import argparse
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import sys

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from configurer_boussole_stripe import BASE, ENV, EVENEMENTS as STRIPE_EVENTS, api, lister, regler, unique, variables
from configurer_boussole_paypal import EVENEMENTS as PAYPAL_EVENTS
from utils.offres_mensuelles_espace import PARIS, TARIF_LANCEMENT


PORTEE = "accompagnement_astral_mensuel_v1"
LOOKUP = "fda_accompagnement_1300_eur_mois_v1"
NOM = "Accompagnement Astral"
NOM_PLAN = "Accompagnement Astral — 13 EUR/mois — FDA v1"


class PayPal:
    def __init__(self, config):
        reponse = requests.post("https://api-m.paypal.com/v1/oauth2/token",
            auth=(config.get("PAYPAL_CLIENT_ID_LIVE", ""), config.get("PAYPAL_CLIENT_SECRET_LIVE", "")),
            data={"grant_type": "client_credentials"}, timeout=20)
        if not reponse.ok:
            raise ValueError("La connexion PayPal réelle est indisponible.")
        self.jeton = reponse.json()["access_token"]

    def api(self, methode, chemin, *, donnees=None, cle=None):
        entetes = {"Authorization": "Bearer " + self.jeton, "Prefer": "return=representation"}
        if cle:
            entetes["PayPal-Request-Id"] = cle
        reponse = requests.request(methode, "https://api-m.paypal.com" + chemin, headers=entetes,
                                    json=donnees, timeout=25)
        if not reponse.ok:
            raise ValueError(f"Configuration PayPal non confirmée (HTTP {reponse.status_code}).")
        return reponse.json()

    def liste(self, chemin, champ):
        lignes = []
        for page in range(1, 101):
            data = self.api("GET", f"{chemin}?page={page}&page_size=20&total_required=true")
            lignes.extend(data.get(champ, []))
            if not any(lien.get("rel") == "next" for lien in data.get("links", [])):
                return lignes
        raise ValueError("Inventaire PayPal incomplet.")


def verifier_webhooks(config, cle, paypal):
    stripe_hook = unique([x for x in lister(cle, "/v1/webhook_endpoints")
        if x.get("url") == BASE + "/mon-espace/boussole/stripe/webhook"], "webhook Stripe mensuel")
    if (not stripe_hook or stripe_hook.get("status") != "enabled"
            or not STRIPE_EVENTS <= set(stripe_hook.get("enabled_events", []))
            or not config.get("STRIPE_WEBHOOK_SECRET_BOUSSOLE", "").startswith("whsec_")):
        raise ValueError("Le webhook Stripe mensuel partagé doit être opérationnel.")
    paypal_hook = unique([x for x in paypal.api("GET", "/v1/notifications/webhooks").get("webhooks", [])
        if x.get("url") == BASE + "/mon-espace/boussole/paypal/webhook"], "webhook PayPal mensuel")
    if (not paypal_hook or paypal_hook.get("id") != config.get("PAYPAL_WEBHOOK_ID_BOUSSOLE")
            or not PAYPAL_EVENTS <= {x.get("name") for x in paypal_hook.get("event_types", [])}):
        raise ValueError("Le webhook PayPal mensuel partagé doit être opérationnel.")


def stripe_tarif(cle, appliquer):
    prix = unique([x for x in lister(cle, "/v1/prices") if x.get("lookup_key") == LOOKUP], "tarif Stripe Accompagnement")
    portail = unique([x for x in lister(cle, "/v1/billing_portal/configurations")
        if (x.get("metadata") or {}).get("portee") == PORTEE], "portail Stripe Accompagnement")
    if appliquer and prix is None:
        produit = unique([x for x in lister(cle, "/v1/products")
            if (x.get("metadata") or {}).get("portee") == PORTEE], "produit Stripe Accompagnement")
        if produit is None:
            produit = api(cle, "POST", "/v1/products", donnees={"name": NOM, "metadata[portee]": PORTEE},
                          idempotence="fda-accompagnement-produit-v1")
        prix = api(cle, "POST", "/v1/prices", donnees={"currency": "eur", "unit_amount": TARIF_LANCEMENT,
            "recurring[interval]": "month", "product": produit["id"], "lookup_key": LOOKUP}, idempotence=LOOKUP)
    if appliquer and portail is None:
        portail = api(cle, "POST", "/v1/billing_portal/configurations", donnees={
            "features[invoice_history][enabled]": "true", "features[payment_method_update][enabled]": "true",
            "features[subscription_cancel][enabled]": "true", "features[subscription_cancel][mode]": "at_period_end",
            "features[subscription_update][enabled]": "false", "features[customer_update][enabled]": "false",
            "business_profile[headline]": "Accompagnement Astral — Les Fous d’Astro",
            "business_profile[privacy_policy_url]": BASE + "/politique-confidentialite",
            "business_profile[terms_of_service_url]": BASE + "/conditions#accompagnement-astral",
            "default_return_url": BASE + "/mon-espace/accompagnement-astral",
            "metadata[portee]": PORTEE}, idempotence="fda-accompagnement-portail-v1")
    if prix:
        cycle = prix.get("recurring") or {}
        if (not prix.get("livemode") or not prix.get("active") or prix.get("unit_amount") != TARIF_LANCEMENT
                or prix.get("currency") != "eur" or cycle.get("interval") != "month" or cycle.get("interval_count") != 1):
            raise ValueError("Le tarif Stripe doit être exactement de 13 EUR par mois.")
    if portail:
        fonctions = portail.get("features") or {}
        annulation = fonctions.get("subscription_cancel") or {}
        if (not portail.get("livemode") or not portail.get("active") or not annulation.get("enabled")
                or annulation.get("mode") != "at_period_end" or fonctions.get("subscription_update", {}).get("enabled")
                or not fonctions.get("invoice_history", {}).get("enabled") or not fonctions.get("payment_method_update", {}).get("enabled")):
            raise ValueError("Le portail Stripe doit être vérifié avant l’ouverture.")
    return prix, portail


def paypal_tarif(paypal, appliquer):
    resume = unique([x for x in paypal.liste("/v1/billing/plans", "plans") if x.get("name") == NOM_PLAN], "plan PayPal Accompagnement")
    if appliquer and resume is None:
        produit = unique([x for x in paypal.liste("/v1/catalogs/products", "products") if x.get("name") == NOM], "produit PayPal Accompagnement")
        if produit is None:
            produit = paypal.api("POST", "/v1/catalogs/products", donnees={"name": NOM, "type": "SERVICE", "category": "SOFTWARE"},
                                 cle="fda-accompagnement-produit-v1")
        resume = paypal.api("POST", "/v1/billing/plans", cle="fda-accompagnement-plan-1300-v1", donnees={
            "product_id": produit["id"], "name": NOM_PLAN, "status": "ACTIVE", "quantity_supported": False,
            "billing_cycles": [{"frequency": {"interval_unit": "MONTH", "interval_count": 1}, "tenure_type": "REGULAR",
                "sequence": 1, "total_cycles": 0, "pricing_scheme": {"fixed_price": {"value": "13.00", "currency_code": "EUR"}}}],
            "payment_preferences": {"auto_bill_outstanding": False, "payment_failure_threshold": 1}})
    if resume is None:
        return None
    plan = paypal.api("GET", "/v1/billing/plans/" + resume["id"])
    cycles = plan.get("billing_cycles", [])
    montant = cycles[0].get("pricing_scheme", {}).get("fixed_price", {}) if len(cycles) == 1 else {}
    preferences = plan.get("payment_preferences") or {}
    if (not montant or plan.get("status") != "ACTIVE" or plan.get("quantity_supported") or preferences.get("auto_bill_outstanding")
            or montant.get("currency_code") != "EUR" or Decimal(str(montant.get("value"))) != Decimal("13.00")
            or Decimal(str(preferences.get("setup_fee", {}).get("value", "0"))) != 0
            or Decimal(str((plan.get("taxes") or {}).get("percentage", "0"))) != 0
            or cycles[0].get("tenure_type") != "REGULAR" or cycles[0].get("total_cycles") != 0
            or cycles[0].get("frequency") != {"interval_unit": "MONTH", "interval_count": 1}):
        raise ValueError("Le plan PayPal doit être exactement de 13 EUR par mois.")
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Créer les réglages nécessaires et les préparer dans Railway.")
    parser.add_argument("--date-ouverture", type=date.fromisoformat, help="Date locale de lancement (AAAA-MM-JJ).")
    arguments = parser.parse_args()
    config = variables()
    if config.get("RAILWAY_ENVIRONMENT_ID") != ENV:
        raise ValueError("Le service de production attendu n’est pas confirmé.")
    if config.get("MAILS_EVENEMENTS_ACTIFS", "").lower() not in {"1", "true", "oui"}:
        raise ValueError("Active les mails des abonnés pour assurer les confirmations et les rendez-vous promis.")
    valeur_existante = config.get("ACCOMPAGNEMENT_DATE_OUVERTURE", "").strip()
    ouverture = date.fromisoformat(valeur_existante) if valeur_existante else (arguments.date_ouverture or datetime.now(PARIS).date())
    if arguments.date_ouverture and arguments.date_ouverture != ouverture:
        raise ValueError("La date du lancement a déjà été enregistrée.")
    if arguments.apply and config.get("ACCOMPAGNEMENT_PRIX_CENTIMES", str(TARIF_LANCEMENT)) != str(TARIF_LANCEMENT):
        raise ValueError("Un tarif ultérieur est configuré. Le script de lancement ne le remplace pas.")
    cle = (config.get("STRIPE_SECRET_KEY") or config.get("STRIPE_LIVE_SECRET_KEY") or "").strip()
    if not cle.startswith(("sk_live_", "rk_live_")) or not api(cle, "GET", "/v1/account").get("charges_enabled"):
        raise ValueError("Les encaissements Stripe réels doivent être disponibles.")
    paypal = PayPal(config)
    verifier_webhooks(config, cle, paypal)
    prix, portail = stripe_tarif(cle, arguments.apply)
    plan = paypal_tarif(paypal, arguments.apply)
    if not arguments.apply:
        print("Tarif Stripe, portail Stripe et plan PayPal :", ", ".join("présent" if x else "à créer" for x in (prix, portail, plan)))
        return
    for nom, valeur in {"STRIPE_PRICE_ACCOMPAGNEMENT": prix["id"],
                        "STRIPE_PORTAL_CONFIGURATION_ACCOMPAGNEMENT": portail["id"],
                        "PAYPAL_PLAN_ACCOMPAGNEMENT": plan["id"],
                        "ACCOMPAGNEMENT_DATE_OUVERTURE": ouverture.isoformat(),
                        "PAYPAL_ACCOMPAGNEMENT_OUVERT": "1", "ACCOMPAGNEMENT_OUVERT": "1"}.items():
        if config.get(nom) != valeur:
            regler(nom, valeur)
    print("Ouverture préparée dans Railway. Aucun client, abonnement, paiement, envoi ou déploiement créé.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    except Exception:
        raise SystemExit("Configuration interrompue. Aucun secret affiché.") from None
