"""Prépare les rappels de lunaison et les alertes e-mail de l’administratrice."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import sys

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

TABLE_REGLAGES = "reglage_rappels_lunaisons"
COLONNES = ("messages_prives_depuis", "feedbacks_depuis")


def ajouts_reglages(colonnes, type_date):
    return [f'ALTER TABLE {TABLE_REGLAGES} ADD COLUMN {nom} {type_date}'
            for nom in COLONNES if colonnes and nom not in colonnes]


def migrer_production(tables, options):
    from sqlalchemy import create_engine, inspect, text
    url = os.getenv("DATABASE_URL", "").replace("postgres://", "postgresql://", 1)
    if not url.startswith(("postgresql://", "postgresql+psycopg")):
        raise ValueError("DATABASE_URL PostgreSQL requise.")
    moteur = create_engine(url, hide_parameters=True, echo=False)
    try:
        with moteur.begin() as connexion:
            if options.apply:
                connexion.execute(text("SET LOCAL lock_timeout = '15s'"))
                connexion.execute(text("SELECT pg_advisory_xact_lock(2026112009)"))
            else:
                connexion.execute(text("SET TRANSACTION READ ONLY"))
            schema = inspect(connexion)
            manquantes = [table for table in tables if not schema.has_table(table.name)]
            colonnes = ({colonne["name"] for colonne in schema.get_columns(TABLE_REGLAGES)}
                        if schema.has_table(TABLE_REGLAGES) else set())
            ajouts = ajouts_reglages(colonnes, "TIMESTAMP WITH TIME ZONE")
            if options.check and (manquantes or ajouts):
                raise ValueError("Migration des rappels et alertes à appliquer.")
            if options.apply:
                for table in manquantes:
                    table.create(connexion)
                for ddl in ajouts:
                    connexion.execute(text(ddl))
            print("Rappels et alertes :", "prêts" if options.apply or not (manquantes or ajouts) else "migration à appliquer")
    finally:
        moteur.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--production", action="store_true")
    options = parser.parse_args()
    from models.espace_personnel import AlerteEmailAdmin, ReglageRappelsLunaisons, RappelRedactionLunaison
    tables = [m.__table__ for m in (ReglageRappelsLunaisons, RappelRedactionLunaison, AlerteEmailAdmin)]
    if options.production:
        migrer_production(tables, options)
        return
    if any(os.getenv(c) for c in ("RAILWAY_ENVIRONMENT_ID", "RAILWAY_SERVICE_ID")):
        raise SystemExit("Sur Railway, ajoute --production.")
    base = RACINE / "instance/journal.db"
    if not base.is_file():
        raise SystemExit("Base locale absente. Aucun fichier vide créé.")
    from sqlalchemy.dialects.sqlite import dialect
    from sqlalchemy.schema import CreateIndex, CreateTable
    with closing(sqlite3.connect(base.as_uri() + "?mode=rw", uri=True)) as connexion:
        if options.apply:
            connexion.execute("BEGIN IMMEDIATE")
        presentes = {r[0] for r in connexion.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        manquantes = [t for t in tables if t.name not in presentes]
        colonnes = {ligne[1] for ligne in connexion.execute(f"PRAGMA table_info({TABLE_REGLAGES})")}
        ajouts = ajouts_reglages(colonnes, "DATETIME")
        if not (manquantes or ajouts):
            print("Stockage des rappels déjà présent. Aucun réglage modifié.")
            return
        if options.check:
            raise ValueError("Migration des rappels et alertes à appliquer.")
        if not options.apply:
            print("Rappels et alertes : migration à appliquer avec --apply.")
            return
        sauvegarde = base.with_name("journal.db.backup-rappels-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
        try:
            with closing(sqlite3.connect(base.as_uri() + "?mode=ro", uri=True)) as source, closing(sqlite3.connect(sauvegarde)) as destination:
                os.chmod(sauvegarde, 0o600)
                source.backup(destination)
            for table in manquantes:
                connexion.execute(str(CreateTable(table).compile(dialect=dialect())))
                for index in table.indexes:
                    connexion.execute(str(CreateIndex(index).compile(dialect=dialect())))
            for ddl in ajouts:
                connexion.execute(ddl)
            connexion.commit()
        except BaseException:
            connexion.rollback()
            raise
    print("Sauvegarde :", sauvegarde)
    print("Stockage des rappels et alertes prêt. Préférences conservées.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as erreur:
        raise SystemExit(str(erreur)) from None
    except Exception:
        raise SystemExit("Migration interrompue. Vérifier la connexion et le schéma.") from None
