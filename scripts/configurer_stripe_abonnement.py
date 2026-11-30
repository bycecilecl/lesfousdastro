"""Prépare le webhook Stripe réel et Railway, sans commande ni paiement.

À exécuter avec les variables Railway de production via railway run.
Sans option : lecture seule. --apply : crée uniquement le webhook dédié
s'il manque, puis enregistre les réglages pour le prochain déploiement.
Les autres webhooks Stripe ne sont pas modifiés.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

import requests

PROJET = "b166cd15-8c6f-4c37-b1e9-077f864955bb"
ENVIRONNEMENT = "ac912c43-634d-4db3-8f71-797b2b16d987"
SERVICE = "7a72b3db-4ee8-4fe3-8f54-9efddfa9e216"
URL = "https://lesfousdastro.fr/mon-espace/abonnement/stripe/webhook"
VERSION = "2025-07-30.basil"
EVENEMENTS = {"checkout.session.completed", "checkout.session.async_payment_succeeded", "charge.refunded"}


def _requete(cle, methode, chemin, **options):
    entetes = {"Stripe-Version": VERSION, **options.pop("headers", {})}
    r = requests.request(methode, "https://api.stripe.com" + chemin, auth=(cle, ""),
        headers=entetes, timeout=25, **options)
    if not r.ok:
        raise ValueError(f"Stripe n’a pas confirmé la configuration (HTTP {r.status_code}). Aucune réponse sensible affichée.")
    return r.json()


def _regler(nom, valeur):
    # La valeur secrète passe par stdin, jamais dans une commande ou un journal.
    r = subprocess.run(["railway", "variable", "set", nom, "--stdin", "--skip-deploys",
        "--project", PROJET, "--environment", ENVIRONNEMENT, "--service", SERVICE],
        input=valeur, text=True, capture_output=True, timeout=90)
    if r.returncode:
        raise ValueError("Railway n’a pas confirmé le réglage " + nom + ". La configuration est à reprendre, aucun secret affiché.")
    print("Réglage enregistré pour le prochain déploiement : " + nom, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    options = parser.parse_args()
    if os.getenv("RAILWAY_ENVIRONMENT_ID") != ENVIRONNEMENT or os.getenv("PAYPAL_ABONNEMENTS_MODE") != "live":
        raise ValueError("Ce lanceur exige les variables du service de production et son mode réel.")
    cle = (os.getenv("STRIPE_SECRET_KEY") or os.getenv("STRIPE_LIVE_SECRET_KEY") or "").strip()
    if not cle.startswith(("sk_live_", "rk_live_")):
        raise ValueError("Clé Stripe réelle indisponible.")
    compte = _requete(cle, "GET", "/v1/account")
    if not compte.get("charges_enabled") or (compte.get("capabilities") or {}).get("card_payments") != "active":
        raise ValueError("Les encaissements par carte ne sont pas activés sur ce compte Stripe.")
    print("Stripe réel : encaissements par carte autorisés.", flush=True)
    webhooks, suite = [], None
    while True:
        params = {"limit": 100}
        if suite:
            params["starting_after"] = suite
        page = _requete(cle, "GET", "/v1/webhook_endpoints", params=params)
        webhooks.extend(page.get("data", []))
        if not page.get("has_more"):
            break
        if not page.get("data"):
            raise ValueError("Inventaire des webhooks incomplet.")
        suite = page["data"][-1]["id"]
    correspondants = [w for w in webhooks if w.get("url") == URL]
    if len(correspondants) > 1:
        raise ValueError("Plusieurs webhooks existent à cette adresse. Aucun changement automatique.")
    webhook = correspondants[0] if correspondants else None
    print("Webhook dédié : " + ("présent." if webhook else "à créer."), flush=True)
    if not options.apply:
        print("Inspection terminée. Aucun webhook créé, aucun réglage modifié, aucun paiement exécuté.")
        return
    # Secours privé en cas d'échec entre la création Stripe et l'écriture Railway.
    dossier = Path(tempfile.gettempdir()) / "lesfousdastro-stripe-webhook-configuration"
    dossier.mkdir(mode=0o700, exist_ok=True)
    os.chmod(dossier, 0o700)
    cache = dossier / (hashlib.sha256((compte["id"] + URL).encode()).hexdigest() + ".json")
    secret = os.getenv("STRIPE_WEBHOOK_SECRET_ABONNEMENTS", "").strip()
    if webhook is None:
        data = [("url", URL), ("api_version", VERSION),
            ("description", "Abonnements espace astral : confirmation du paiement et remboursement intégral"),
            ("metadata[portee]", "abonnement_espace_beta")]
        data += [("enabled_events[]", evenement) for evenement in sorted(EVENEMENTS)]
        webhook = _requete(cle, "POST", "/v1/webhook_endpoints", data=data,
            headers={"Idempotency-Key": "espace-beta-webhook-" + hashlib.sha256(URL.encode()).hexdigest()[:32]})
        secret = webhook.get("secret", "")
        if not secret.startswith("whsec_"):
            raise ValueError("Le secret du nouveau webhook n’a pas été fourni. Aucun paiement ouvert.")
        fd = os.open(cache, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"id": webhook["id"], "secret": secret}, f)
        print("Webhook dédié créé. Aucun webhook existant modifié.", flush=True)
    if (webhook.get("status") != "enabled" or webhook.get("livemode") is not True
            or not (EVENEMENTS <= set(webhook.get("enabled_events", [])) or "*" in webhook.get("enabled_events", []))
            or webhook.get("api_version") != VERSION):
        raise ValueError("Le webhook existant a une configuration différente. Aucun changement automatique.")
    if not secret and cache.is_file():
        sauvegarde = json.loads(cache.read_text())
        if sauvegarde.get("id") == webhook["id"]:
            secret = sauvegarde.get("secret", "")
    if not secret.startswith("whsec_"):
        raise ValueError("Le webhook existe mais son secret doit être renseigné dans Railway. Aucun secret affiché.")
    _regler("STRIPE_WEBHOOK_SECRET_ABONNEMENTS", secret)
    _regler("STRIPE_WEBHOOK_ID_ABONNEMENTS", webhook["id"])
    _regler("STRIPE_ABONNEMENTS_OUVERTS", "1")
    if cache.is_file():
        cache.unlink()
    print("Confirmation Stripe configurée. Les réglages s’appliqueront au prochain déploiement.")
    print("Aucune commande, session de paiement, transaction, génération ou envoi créé.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as erreur:
        raise SystemExit(str(erreur))
    except Exception:
        raise SystemExit("Configuration interrompue. Aucun secret ni réponse sensible affiché. Relire l’état avant de reprendre.")
