"""Prépare la liste d’attente Espace Astral, sans inscription, paiement ou envoi."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import sys

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--production", action="store_true")
    options = parser.parse_args()
    from models.espace_personnel import AttenteEspaceAstral
    tables = [AttenteEspaceAstral.__table__]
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
                    connexion.execute(text("SELECT pg_advisory_xact_lock(2026121019)"))
                else:
                    connexion.execute(text("SET TRANSACTION READ ONLY"))
                schema = inspect(connexion)
                a_creer = []
                for table in tables:
                    if not schema.has_table(table.name):
                        a_creer.append(table)
                    elif not set(table.c.keys()).issubset(c["name"] for c in schema.get_columns(table.name)):
                        raise ValueError("Structure de la liste d’attente inattendue ; aucune modification.")
                if options.check and a_creer:
                    raise ValueError("Migration de la liste d’attente à appliquer.")
                if options.apply:
                    for table in a_creer:
                        table.create(bind=connexion)
                print("Liste d’attente :", "prêtes" if not a_creer or options.apply else "migration à appliquer")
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
            a_creer = []
            for table in tables:
                if table.name not in presentes:
                    a_creer.append(table)
                elif not set(table.c.keys()).issubset(c[1] for c in connexion.execute(f'PRAGMA table_info("{table.name}")')):
                    raise ValueError("Structure de la liste d’attente inattendue ; aucune modification.")
            if options.check and a_creer:
                raise ValueError("Migration de la liste d’attente à appliquer.")
            if options.apply and a_creer:
                sauvegarde = base.with_name("journal.db.backup-attente-espace-astral-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
                with closing(sqlite3.connect(base.as_uri() + "?mode=ro", uri=True)) as source, closing(sqlite3.connect(sauvegarde)) as destination:
                    os.chmod(sauvegarde, 0o600)
                    source.backup(destination)
                for table in a_creer:
                    connexion.execute(str(CreateTable(table).compile(dialect=dialect())))
                    for index in table.indexes:
                        connexion.execute(str(CreateIndex(index).compile(dialect=dialect())))
                print("Sauvegarde :", sauvegarde)
            if options.apply:
                connexion.commit()
            print("Liste d’attente :", "prêtes" if not a_creer or options.apply else "migration à appliquer")
    print("Aucune inscription créée. Aucun paiement, e-mail ni appel IA.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as erreur:
        raise SystemExit(str(erreur))
    except Exception:
        raise SystemExit("Migration interrompue ; aucun secret ou contenu personnel affiché.")
