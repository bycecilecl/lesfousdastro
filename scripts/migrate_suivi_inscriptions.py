"""Prépare le suivi des inscriptions, sans relance ni effacement de compte."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import sys

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))


def verifier_structure(colonnes, cles, table):
    if set(colonnes) != set(table.c.keys()) or set(cles) != {"utilisateur_id"}:
        raise ValueError("Structure des inscriptions inattendue ; aucune modification.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--production", action="store_true")
    options = parser.parse_args()
    from models.espace_personnel import SuiviInscriptionEspace
    table = SuiviInscriptionEspace.__table__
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
                    connexion.execute(text("SELECT pg_advisory_xact_lock(2026121412)"))
                else:
                    connexion.execute(text("SET TRANSACTION READ ONLY"))
                schema = inspect(connexion)
                existe = schema.has_table(table.name)
                if existe:
                    verifier_structure([c["name"] for c in schema.get_columns(table.name)],
                        schema.get_pk_constraint(table.name)["constrained_columns"], table)
                elif options.check:
                    raise ValueError("Migration des inscriptions d’accueil à appliquer.")
                elif options.apply:
                    table.create(bind=connexion)
                print("Suivi des inscriptions :", "prêtes" if existe or options.apply else "migration à appliquer")
        finally:
            moteur.dispose()
    else:
        if any(os.getenv(n) for n in ("RAILWAY_PROJECT_ID", "RAILWAY_ENVIRONMENT_ID", "RAILWAY_SERVICE_ID")):
            raise ValueError("Sur Railway, utiliser explicitement --production.")
        from sqlalchemy.dialects.sqlite import dialect
        from sqlalchemy.schema import CreateTable, CreateIndex
        base = RACINE / "instance/journal.db"
        with closing(sqlite3.connect(base.as_uri() + "?mode=rw", uri=True, timeout=20)) as connexion:
            if options.apply:
                connexion.execute("BEGIN IMMEDIATE")
            existe = bool(connexion.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table.name,)).fetchone())
            if existe:
                colonnes = connexion.execute('PRAGMA table_info("suivis_inscriptions_espace")').fetchall()
                verifier_structure([c[1] for c in colonnes], [c[1] for c in colonnes if c[5]], table)
            elif options.check:
                raise ValueError("Migration des inscriptions d’accueil à appliquer.")
            elif options.apply:
                sauvegarde = base.with_name("journal.db.backup-inscriptions-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
                with closing(sqlite3.connect(base.as_uri() + "?mode=ro", uri=True)) as source, closing(sqlite3.connect(sauvegarde)) as destination:
                    os.chmod(sauvegarde, 0o600)
                    source.backup(destination)
                connexion.execute(str(CreateTable(table).compile(dialect=dialect())))
                for index in table.indexes:
                    connexion.execute(str(CreateIndex(index).compile(dialect=dialect())))
                print("Sauvegarde :", sauvegarde)
            if options.apply:
                connexion.commit()
            print("Suivi des inscriptions :", "prêtes" if existe or options.apply else "migration à appliquer")
    print("Aucun réglage, compte ou abonnement modifié. Aucun e-mail, calcul astrologique ou appel IA lancé.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as erreur:
        raise SystemExit(str(erreur))
    except Exception:
        raise SystemExit("Migration interrompue ; aucun secret ou contenu personnel affiché.")
