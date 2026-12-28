"""Configure Stripe et Railway pour Boussole, sans client, session ou paiement.

Sans --apply : uniquement inventaire de la configuration réelle.
Avec --apply : produit, tarif 5 EUR/mois, portail et webhook dédiés,
puis réglages Railway sans déploiement implicite. Ne journalise aucun secret.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils.offres_mensuelles_espace import TARIF_BOUSSOLE, prix_affiche

PROJET = "b166cd15-8c6f-4c37-b1e9-077f864955bb"
ENV = "ac912c43-634d-4db3-8f71-797b2b16d987"
SERVICE = "7a72b3db-4ee8-4fe3-8f54-9efddfa9e216"
BASE = "https://lesfousdastro.fr"
URL = BASE + "/mon-espace/boussole/stripe/webhook"
PORTEE = "boussole_mensuelle_v1"
VERSION = "2025-07-30.basil"
LOOKUP = f"fda_boussole_{TARIF_BOUSSOLE}_eur_mois_v1"
EVENEMENTS = {"checkout.session.completed", "checkout.session.async_payment_succeeded", "invoice.paid",
              "invoice.payment_failed", "customer.subscription.created", "customer.subscription.updated",
              "customer.subscription.deleted"}


def variables():
    r = subprocess.run(["railway", "variable", "list", "--project", PROJET, "--environment", ENV,
                        "--service", SERVICE, "--json"], capture_output=True, text=True, timeout=40)
    if r.returncode:
        raise ValueError("Lecture des réglages Railway impossible ; aucun secret affiché.")
    return json.loads(r.stdout[r.stdout.index('{'):])


def regler(nom, valeur):
    r = subprocess.run(["railway", "variable", "set", nom, "--stdin", "--skip-deploys",
                        "--project", PROJET, "--environment", ENV, "--service", SERVICE],
                       input=valeur, text=True, capture_output=True, timeout=40)
    if r.returncode:
        raise ValueError("Réglage Railway non confirmé : " + nom + ". Aucun secret affiché.")
    print("Réglage enregistré : " + nom, flush=True)


def api(cle, methode, chemin, *, donnees=None, parametres=None, idempotence=None):
    headers = {"Stripe-Version": VERSION}
    if idempotence:
        headers["Idempotency-Key"] = idempotence
    r = requests.request(methode, "https://api.stripe.com" + chemin, auth=(cle, ""),
                         headers=headers, data=donnees, params=parametres, timeout=25)
    if not r.ok:
        raise ValueError(f"Configuration Stripe non confirmée (HTTP {r.status_code}). Aucune réponse sensible affichée.")
    return r.json()


def lister(cle, chemin):
    resultat, suite = [], None
    while True:
        params = {"limit": 100}
        if suite:
            params["starting_after"] = suite
        page = api(cle, "GET", chemin, parametres=params)
        resultat.extend(page.get("data", []))
        if not page.get("has_more"):
            return resultat
        if not page.get("data"):
            raise ValueError("Inventaire Stripe incomplet.")
        suite = page["data"][-1]["id"]


def unique(lignes, nom):
    if len(lignes) > 1:
        raise ValueError("Plusieurs configurations dédiées existent : " + nom + ". Vérification nécessaire.")
    return lignes[0] if lignes else None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apply", action="store_true")
    args = p.parse_args()
    v = variables()
    if v.get("RAILWAY_ENVIRONMENT_ID") != ENV:
        raise ValueError("Le service attendu n’est pas confirmé.")
    cle = (v.get("STRIPE_SECRET_KEY") or v.get("STRIPE_LIVE_SECRET_KEY") or "").strip()
    if not cle.startswith(("sk_live_", "rk_live_")):
        raise ValueError("Clé Stripe réelle indisponible.")
    compte = api(cle, "GET", "/v1/account")
    if not compte.get("charges_enabled") or (compte.get("capabilities") or {}).get("card_payments") != "active":
        raise ValueError("Les encaissements par carte ne sont pas activés.")
    print("Stripe réel : encaissements par carte actifs.", flush=True)
    prix = unique([x for x in lister(cle, "/v1/prices") if x.get("lookup_key") == LOOKUP], "tarif")
    webhook = unique([x for x in lister(cle, "/v1/webhook_endpoints") if x.get("url") == URL], "webhook")
    portail = unique([x for x in lister(cle, "/v1/billing_portal/configurations")
                      if (x.get("metadata") or {}).get("portee") == PORTEE], "portail")
    print("Tarif / webhook / portail dédiés : " + " / ".join("présent" if x else "à créer" for x in (prix, webhook, portail)), flush=True)
    if not args.apply:
        print("Inspection terminée. Aucun réglage, client, paiement ou envoi modifié.")
        return
    if prix is None:
        produit = unique([x for x in lister(cle, "/v1/products")
                          if (x.get("metadata") or {}).get("portee") == PORTEE], "produit")
        if produit is None:
            produit = api(cle, "POST", "/v1/products", donnees={"name": "Boussole lunaire",
                "description": "Une lecture de Révolution Lunaire avec le thème natal par cycle, journal et calendrier collectif. Sans météo quotidienne.",
                "metadata[portee]": PORTEE}, idempotence="fda-boussole-produit-v1")
        prix = api(cle, "POST", "/v1/prices", donnees={"currency": "eur", "unit_amount": TARIF_BOUSSOLE,
            "recurring[interval]": "month", "recurring[interval_count]": 1, "product": produit["id"],
            "lookup_key": LOOKUP, "metadata[portee]": PORTEE}, idempotence=f"fda-boussole-prix-{TARIF_BOUSSOLE}-v1")
        print("Produit et tarif mensuel préparés.", flush=True)
    rec = prix.get("recurring") or {}
    if (prix.get("livemode") is not True or prix.get("active") is not True or prix.get("currency") != "eur"
            or prix.get("unit_amount") != TARIF_BOUSSOLE or rec.get("interval") != "month" or rec.get("interval_count") != 1):
        raise ValueError(f"Le tarif ne correspond pas à {prix_affiche(TARIF_BOUSSOLE)} € par mois.")
    if portail is None:
        portail = api(cle, "POST", "/v1/billing_portal/configurations", donnees={
            "features[invoice_history][enabled]": "true", "features[payment_method_update][enabled]": "true",
            "features[subscription_cancel][enabled]": "true", "features[subscription_cancel][mode]": "at_period_end",
            "features[subscription_update][enabled]": "false", "features[customer_update][enabled]": "false",
            "business_profile[headline]": "Boussole lunaire — Les Fous d’Astro",
            "business_profile[privacy_policy_url]": BASE + "/politique-confidentialite",
            "business_profile[terms_of_service_url]": BASE + "/cgv#boussole",
            "default_return_url": BASE + "/mon-espace/boussole", "metadata[portee]": PORTEE,
        }, idempotence="fda-boussole-portail-v1")
        print("Portail dédié préparé.", flush=True)
    f = portail.get("features") or {}
    if (portail.get("livemode") is not True or portail.get("active") is not True
            or not f.get("invoice_history", {}).get("enabled") or not f.get("payment_method_update", {}).get("enabled")
            or not f.get("subscription_cancel", {}).get("enabled")
            or f.get("subscription_cancel", {}).get("mode") != "at_period_end"
            or f.get("subscription_update", {}).get("enabled") or f.get("customer_update", {}).get("enabled")):
        raise ValueError("Le portail dédié doit être vérifié avant l’ouverture.")
    dossier = Path(tempfile.gettempdir()) / "lesfousdastro-boussole-configuration"
    dossier.mkdir(mode=0o700, exist_ok=True)
    os.chmod(dossier, 0o700)
    cache = dossier / (hashlib.sha256((compte["id"] + URL).encode()).hexdigest() + ".json")
    secret = (v.get("STRIPE_WEBHOOK_SECRET_BOUSSOLE") or "").strip()
    if webhook is None:
        donnees = [("url", URL), ("api_version", VERSION), ("metadata[portee]", PORTEE),
                   ("description", "Boussole lunaire : factures mensuelles et état de la souscription")]
        donnees += [("enabled_events[]", x) for x in sorted(EVENEMENTS)]
        webhook = api(cle, "POST", "/v1/webhook_endpoints", donnees=donnees, idempotence="fda-boussole-webhook-v1")
        secret = webhook.get("secret", "")
        if not secret.startswith("whsec_"):
            raise ValueError("Secret du webhook non confirmé.")
        fd = os.open(cache, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as fichier:
            json.dump({"id": webhook["id"], "secret": secret}, fichier)
        print("Webhook dédié préparé.", flush=True)
    if (webhook.get("livemode") is not True or webhook.get("status") != "enabled"
            or webhook.get("api_version") != VERSION or not EVENEMENTS <= set(webhook.get("enabled_events", []))):
        raise ValueError("Le webhook dédié doit être vérifié.")
    if not secret and cache.is_file():
        ancien = json.loads(cache.read_text())
        if ancien.get("id") == webhook["id"]:
            secret = ancien.get("secret", "")
    if not secret.startswith("whsec_"):
        raise ValueError("Secret du webhook manquant. Aucun paiement ouvert.")
    for nom, valeur in {f"STRIPE_PRICE_BOUSSOLE_{TARIF_BOUSSOLE}": prix["id"],
        "STRIPE_PORTAL_CONFIGURATION_BOUSSOLE": portail["id"],
        "STRIPE_WEBHOOK_ID_BOUSSOLE": webhook["id"], "STRIPE_WEBHOOK_SECRET_BOUSSOLE": secret,
        "BOUSSOLE_OUVERTE": "1", "MAILS_EVENEMENTS_ACTIFS": "1"}.items():
        if v.get(nom) != valeur:
            regler(nom, valeur)
    if cache.exists():
        cache.unlink()
    print("Configuration prête pour le prochain déploiement. Aucun client, session Checkout, prélèvement, mail ou appel IA créé.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        raise SystemExit(str(exc))
    except Exception:
        raise SystemExit("Configuration interrompue ; aucun secret affiché. Relire l’état avant de reprendre.")
