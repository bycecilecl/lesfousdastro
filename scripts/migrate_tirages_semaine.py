"""Prépare le stockage des tirages hebdomadaires et de leurs photos."""

import argparse
import os
from pathlib import Path
import sys

from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import URL
from sqlalchemy.schema import CreateColumn


RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--production", action="store_true")
    options = parser.parse_args()

    from models.espace_personnel import TirageSemaine

    if options.production:
        uri = os.getenv("DATABASE_URL", "").replace("postgres://", "postgresql://", 1)
        if not uri.startswith(("postgresql://", "postgresql+psycopg://", "postgresql+psycopg2://")):
            raise ValueError("DATABASE_URL PostgreSQL requise.")
    else:
        if any(os.getenv(nom) for nom in ("RAILWAY_PROJECT_ID", "RAILWAY_ENVIRONMENT_ID", "RAILWAY_SERVICE_ID")):
            raise ValueError("Sur Railway, utiliser explicitement --production.")
        base = RACINE / "instance" / "journal.db"
        if not base.is_file():
            raise ValueError("Base locale instance/journal.db introuvable.")
        uri = URL.create("sqlite", database=str(base))

    table = TirageSemaine.__table__
    moteur = create_engine(uri, hide_parameters=True)
    try:
        with moteur.begin() as connexion:
            if options.apply:
                if options.production:
                    connexion.exec_driver_sql("SET LOCAL lock_timeout = '15s'")
                    connexion.exec_driver_sql("SELECT pg_advisory_xact_lock(2026122901)")
                else:
                    connexion.exec_driver_sql("BEGIN IMMEDIATE")
                table.create(connexion, checkfirst=True)
            schema = inspect(connexion)
            if not schema.has_table(table.name):
                raise ValueError("La table des tirages est à créer avec --apply.")
            colonnes = {colonne["name"] for colonne in schema.get_columns(table.name)}
            cle = schema.get_pk_constraint(table.name)["constrained_columns"]
            manquantes = set(table.c.keys()) - colonnes
            if manquantes - {"photo_webp"} or cle != ["lundi"]:
                raise ValueError("Structure de la table des tirages inattendue.")
            if manquantes:
                if not options.apply:
                    raise ValueError("Le stockage des photos est à préparer avec --apply.")
                colonne_photo = CreateColumn(table.c.photo_webp).compile(dialect=connexion.dialect)
                connexion.exec_driver_sql(f"ALTER TABLE {table.name} ADD COLUMN {colonne_photo}")
    finally:
        moteur.dispose()
    print("Stockage des tirages de la semaine prêt.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as erreur:
        raise SystemExit(str(erreur))
    except Exception:
        raise SystemExit("Impossible de préparer le stockage des tirages.")
