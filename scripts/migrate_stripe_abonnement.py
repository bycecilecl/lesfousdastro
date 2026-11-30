"""Ajout du fournisseur des commandes, sans paiement ni lancement de l'application."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3

RACINE = Path(__file__).resolve().parents[1]
COLONNES = {"fournisseur": "VARCHAR(20) NOT NULL DEFAULT 'paypal'", "tentative_paiement_id": "VARCHAR(36)"}


def migration_locale(appliquer, verifier=False):
    if any(os.getenv(n) for n in ("RAILWAY_ENVIRONMENT_ID", "RAILWAY_SERVICE_ID", "RAILWAY_PROJECT_ID")):
        raise ValueError("Sur Railway, utilise explicitement --production.")
    base = RACINE / "instance/journal.db"
    if not base.is_file():
        raise ValueError("Base SQLite locale introuvable.")
    with closing(sqlite3.connect(base.as_uri() + "?mode=rw", uri=True, timeout=20)) as connexion:
        presentes = {r[1] for r in connexion.execute('PRAGMA table_info("commandes_abonnements_espace")')}
        if not presentes:
            raise ValueError("La table des commandes doit déjà exister.")
        ajouts = {nom: ddl for nom, ddl in COLONNES.items() if nom not in presentes}
        print("Colonnes à ajouter :", list(ajouts))
        if verifier and ajouts:
            raise ValueError("Schéma Stripe incomplet. Appliquer la migration avant le démarrage.")
        if not ajouts or not appliquer:
            return
        sauvegarde = base.with_name("journal.db.backup-stripe-abonnement-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
        connexion.execute("BEGIN IMMEDIATE")
        try:
            with closing(sqlite3.connect(base.as_uri() + "?mode=ro", uri=True)) as source, closing(sqlite3.connect(sauvegarde)) as destination:
                os.chmod(sauvegarde, 0o600)
                source.backup(destination)
            for nom, ddl in ajouts.items():
                connexion.execute(f'ALTER TABLE "commandes_abonnements_espace" ADD COLUMN "{nom}" {ddl}')
            connexion.commit()
        except BaseException:
            connexion.rollback()
            raise
        print("Sauvegarde :", sauvegarde)
    print("Structure locale prête ; les commandes existantes restent associées à PayPal. Aucun paiement exécuté.")


def migration_production(appliquer, verifier=False):
    from sqlalchemy import create_engine, inspect, text
    uri = os.getenv("DATABASE_URL", "").replace("postgres://", "postgresql://", 1)
    if not uri.startswith(("postgresql://", "postgresql+psycopg")):
        raise ValueError("DATABASE_URL PostgreSQL requise.")
    moteur = create_engine(uri, hide_parameters=True, echo=False)
    try:
        with moteur.begin() as connexion:
            if not appliquer:
                connexion.execute(text("SET TRANSACTION READ ONLY"))
            else:
                connexion.execute(text("SET LOCAL lock_timeout = '15s'"))
                connexion.execute(text("SELECT pg_advisory_xact_lock(2026113017)"))
                connexion.execute(text('LOCK TABLE "commandes_abonnements_espace" IN SHARE ROW EXCLUSIVE MODE'))
            colonnes = {c["name"]: c for c in inspect(connexion).get_columns("commandes_abonnements_espace")}
            ajouts = {nom: ddl for nom, ddl in COLONNES.items() if nom not in colonnes}
            elargir = [n for n in ("fournisseur_commande_id", "fournisseur_paiement_id")
                if getattr(colonnes[n]["type"], "length", None) is not None and colonnes[n]["type"].length < 255]
            print("Colonnes à ajouter :", list(ajouts), "; références à élargir :", elargir)
            if verifier and (ajouts or elargir):
                raise ValueError("Schéma Stripe incomplet. Appliquer la migration avant le démarrage.")
            if appliquer:
                for nom, ddl in ajouts.items():
                    connexion.execute(text(f'ALTER TABLE "commandes_abonnements_espace" ADD COLUMN "{nom}" {ddl}'))
                for nom in elargir:
                    connexion.execute(text(f'ALTER TABLE "commandes_abonnements_espace" ALTER COLUMN "{nom}" TYPE VARCHAR(255)'))
    finally:
        moteur.dispose()
    print("Migration terminée." if appliquer else "Inspection seulement. Aucune modification.")
    print("Aucun paiement, génération ou envoi exécuté.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--production", action="store_true")
    options = parser.parse_args()
    (migration_production if options.production else migration_locale)(options.apply, options.check)


if __name__ == "__main__":
    try:
        main()
    except ValueError as erreur:
        raise SystemExit(str(erreur))
    except Exception:
        raise SystemExit("Migration interrompue. Aucune donnée de paiement ni aucun secret affiché.")
