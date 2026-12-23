"""Migration PostgreSQL additive des horoscopes, sans Flask ni contenu créé."""
import argparse
import os
from pathlib import Path
import sys

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))


def verifier_structure(connexion, table):
    from sqlalchemy import inspect, UniqueConstraint, CheckConstraint
    schema = inspect(connexion)
    if {c["name"] for c in schema.get_columns(table.name)} != set(table.c.keys()):
        raise ValueError(f"Colonnes inattendues pour {table.name}. Aucune modification automatique.")
    if schema.get_pk_constraint(table.name)["constrained_columns"] != ["id"]:
        raise ValueError(f"Clé primaire inattendue pour {table.name}.")
    uniques = {tuple(c["column_names"]) for c in schema.get_unique_constraints(table.name)}
    requis = {tuple(c.name for c in contrainte.columns) for contrainte in table.constraints
              if isinstance(contrainte, UniqueConstraint)}
    if not requis <= uniques:
        raise ValueError(f"Contraintes d’unicité manquantes pour {table.name}.")
    controles = {c["name"] for c in schema.get_check_constraints(table.name)}
    attendus = {c.name for c in table.constraints if isinstance(c, CheckConstraint)}
    if not attendus <= controles:
        raise ValueError(f"Contraintes de contenu manquantes pour {table.name}.")
    indexes = {(i["name"], tuple(i["column_names"])) for i in schema.get_indexes(table.name)}
    necessaires = {(i.name, tuple(c.name for c in i.columns)) for i in table.indexes}
    if not necessaires <= indexes:
        raise ValueError(f"Index manquants pour {table.name}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--production", action="store_true")
    options = parser.parse_args()
    if not options.production:
        raise ValueError("Ce lanceur exige --production et PostgreSQL. Pour SQLite, utiliser le lanceur local dédié.")
    uri = os.getenv("DATABASE_URL", "").replace("postgres://", "postgresql://", 1)
    if not uri.startswith(("postgresql://", "postgresql+psycopg")):
        raise ValueError("DATABASE_URL PostgreSQL requise.")
    from sqlalchemy import create_engine, inspect, text
    from models.espace_personnel import HoroscopeLunaison, ReponseHoroscopeLunaison
    tables = [HoroscopeLunaison.__table__, ReponseHoroscopeLunaison.__table__]
    moteur = create_engine(uri, hide_parameters=True, echo=False)
    try:
        with moteur.begin() as connexion:
            if options.apply:
                connexion.execute(text("SET LOCAL lock_timeout = '15s'"))
                connexion.execute(text("SELECT pg_advisory_xact_lock(2026122303)"))
            else:
                connexion.execute(text("SET TRANSACTION READ ONLY"))
            for table in tables:
                existe = inspect(connexion).has_table(table.name)
                if existe:
                    verifier_structure(connexion, table)
                elif options.check:
                    raise ValueError(f"Migration à appliquer pour {table.name}.")
                elif options.apply:
                    table.create(bind=connexion)
                    verifier_structure(connexion, table)
                print("Horoscopes :", table.name,
                      "prête" if existe or options.apply else "création à appliquer", flush=True)
    finally:
        moteur.dispose()
    print("Migration additive uniquement. Aucun compte, journal, abonnement ou contenu modifié. Aucun appel IA ni mail.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        raise SystemExit(str(exc))
    except Exception:
        raise SystemExit("Migration des horoscopes interrompue ; aucun secret ou contenu personnel affiché.")
