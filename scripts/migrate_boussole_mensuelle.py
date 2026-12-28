"""Prépare les souscriptions et factures mensuelles, sans paiement ni envoi."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import sys

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))


COLONNES_SOUSCRIPTION = {
    "fournisseur": "VARCHAR(20) NOT NULL DEFAULT 'stripe'",
    "abonnement_paypal": "VARCHAR(80)", "approbation_paypal": "TEXT", "etat_paypal": "VARCHAR(40)",
    "formule": "VARCHAR(40) NOT NULL DEFAULT 'boussole_lunaire'",
    "montant_centimes": "INTEGER NOT NULL DEFAULT 499",
    "reference_tarif": "VARCHAR(255)", "tarif_lancement": "BOOLEAN NOT NULL DEFAULT FALSE",
}
COLONNES_FACTURE = {
    "formule": "VARCHAR(40) NOT NULL DEFAULT 'boussole_lunaire'",
    "confirmation_texte": "TEXT", "confirmation_email": "VARCHAR(255)", "confirmation_statut": "VARCHAR(30)",
}


def ajouts_colonnes(table, colonnes, *, production):
    declarations = (COLONNES_FACTURE if table.name == "factures_boussole" else
        dict(COLONNES_SOUSCRIPTION, prix_garanti_jusquau="TIMESTAMP WITH TIME ZONE" if production else "DATETIME"))
    manquantes = set(table.c.keys()) - set(colonnes)
    if not manquantes <= declarations.keys():
        raise ValueError("Structure Boussole inattendue ; aucune modification.")
    return [f'ALTER TABLE "{table.name}" ADD COLUMN "{nom}" {declarations[nom]}' for nom in sorted(manquantes)]


def migrer_factures_sqlite(connexion, table):
    from sqlalchemy.dialects.sqlite import dialect
    from sqlalchemy.schema import CreateIndex, CreateTable
    champs = ", ".join(table.c.keys())
    connexion.execute("ALTER TABLE factures_boussole RENAME TO factures_boussole_avant")
    connexion.execute(str(CreateTable(table).compile(dialect=dialect())))
    connexion.execute(f"INSERT INTO factures_boussole ({champs}) SELECT {champs} FROM factures_boussole_avant")
    connexion.execute("DROP TABLE factures_boussole_avant")
    for index in table.indexes:
        connexion.execute(str(CreateIndex(index).compile(dialect=dialect())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--production", action="store_true")
    options = parser.parse_args()
    from models.espace_personnel import SouscriptionBoussole, FactureBoussole, TentativePayPalQuittee
    tables = [SouscriptionBoussole.__table__, FactureBoussole.__table__, TentativePayPalQuittee.__table__]
    if options.production:
        from sqlalchemy import create_engine, inspect, text
        uri = os.getenv("DATABASE_URL", "").replace("postgres://", "postgresql://", 1)
        if not uri.startswith(("postgresql://", "postgresql+psycopg")):
            raise ValueError("DATABASE_URL PostgreSQL requise.")
        moteur = create_engine(uri, hide_parameters=True, echo=False)
        try:
            with moteur.begin() as connexion:
                if options.apply:
                    connexion.execute(text("SET LOCAL lock_timeout = '15s'"))
                    connexion.execute(text("SELECT pg_advisory_xact_lock(2026120916)"))
                else:
                    connexion.execute(text("SET TRANSACTION READ ONLY"))
                schema = inspect(connexion)
                a_creer, ajouts = [], []
                for table in tables:
                    if not schema.has_table(table.name):
                        a_creer.append(table)
                    else:
                        ajouts.extend(ajouts_colonnes(table, [c["name"] for c in schema.get_columns(table.name)], production=True))
                if FactureBoussole.__table__ not in a_creer:
                    contraintes = {c["name"] for c in schema.get_check_constraints("factures_boussole")}
                    if "ck_facture_boussole_montant" in contraintes:
                        ajouts.append("ALTER TABLE factures_boussole DROP CONSTRAINT ck_facture_boussole_montant")
                    if "ck_facture_mensuelle_montant" not in contraintes:
                        ajouts.append("ALTER TABLE factures_boussole ADD CONSTRAINT ck_facture_mensuelle_montant CHECK (montant_centimes > 0)")
                if options.check and (a_creer or ajouts):
                    raise ValueError("Migration des Boussole à appliquer.")
                if options.apply:
                    for ddl in ajouts:
                        connexion.execute(text(ddl))
                    for table in a_creer:
                        table.create(bind=connexion)
                    if any('ADD COLUMN "abonnement_paypal"' in ddl for ddl in ajouts):
                        connexion.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_boussole_abonnement_paypal ON souscriptions_boussole (abonnement_paypal)"))
                print("Abonnements mensuels :", "prêts" if not (a_creer or ajouts) or options.apply else "migration à appliquer")
        finally:
            moteur.dispose()
    else:
        if any(os.getenv(n) for n in ("RAILWAY_PROJECT_ID", "RAILWAY_ENVIRONMENT_ID", "RAILWAY_SERVICE_ID")):
            raise ValueError("Sur Railway, utiliser explicitement --production.")
        from sqlalchemy.dialects.sqlite import dialect
        from sqlalchemy.schema import CreateIndex, CreateTable
        base = RACINE / "instance/journal.db"
        with closing(sqlite3.connect(base.as_uri() + "?mode=rw", uri=True, timeout=20)) as connexion:
            if options.apply:
                connexion.execute("BEGIN IMMEDIATE")
            presentes = {r[0] for r in connexion.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            a_creer, ajouts = [], []
            for table in tables:
                if table.name not in presentes:
                    a_creer.append(table)
                else:
                    ajouts.extend(ajouts_colonnes(table, [c[1] for c in connexion.execute(f'PRAGMA table_info("{table.name}")')], production=False))
            definition = connexion.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='factures_boussole'").fetchone()
            factures_a_migrer = bool(definition and "ck_facture_mensuelle_montant" not in definition[0])
            if options.check and (a_creer or ajouts or factures_a_migrer):
                raise ValueError("Migration des Boussole à appliquer.")
            if options.apply and (a_creer or ajouts or factures_a_migrer):
                sauvegarde = base.with_name("journal.db.backup-boussole-mensuelle-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
                with closing(sqlite3.connect(base.as_uri() + "?mode=ro", uri=True)) as source, closing(sqlite3.connect(sauvegarde)) as destination:
                    os.chmod(sauvegarde, 0o600)
                    source.backup(destination)
                for ddl in ajouts:
                    connexion.execute(ddl)
                if factures_a_migrer:
                    migrer_factures_sqlite(connexion, FactureBoussole.__table__)
                if ajouts:
                    connexion.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_boussole_abonnement_paypal ON souscriptions_boussole (abonnement_paypal)")
                for table in a_creer:
                    connexion.execute(str(CreateTable(table).compile(dialect=dialect())))
                    for index in table.indexes:
                        connexion.execute(str(CreateIndex(index).compile(dialect=dialect())))
                print("Sauvegarde :", sauvegarde)
            if options.apply:
                connexion.commit()
            print("Abonnements mensuels :", "prêts" if not (a_creer or ajouts or factures_a_migrer) or options.apply else "migration à appliquer")
    print("Aucun paiement ni droit modifié. Aucun e-mail ou appel IA envoyé.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as erreur:
        raise SystemExit(str(erreur))
    except Exception:
        raise SystemExit("Migration interrompue ; aucun secret ou contenu personnel affiché.")
