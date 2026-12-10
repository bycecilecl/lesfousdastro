"""Migration additive des bons cadeaux, sans importer l'application ni les moteurs."""
import argparse
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine, inspect, text
from models.cadeaux import BonCadeau, LimiteBonCadeau


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choix = parser.add_mutually_exclusive_group(required=True)
    choix.add_argument('--apply', action='store_true')
    choix.add_argument('--check', action='store_true')
    options = parser.parse_args()
    uri = os.getenv('DATABASE_URL', '').replace('postgres://', 'postgresql://', 1)
    if not uri.startswith(('postgresql://', 'postgresql+psycopg')):
        raise SystemExit('DATABASE_URL PostgreSQL requise. Aucune base locale modifiée.')
    moteur = create_engine(uri, echo=False, hide_parameters=True, pool_pre_ping=True)
    try:
        with moteur.begin() as connexion:
            if options.apply:
                connexion.execute(text("SET LOCAL lock_timeout = '15s'"))
                connexion.execute(text('SELECT pg_advisory_xact_lock(2026121001)'))
            else:
                connexion.execute(text('SET TRANSACTION READ ONLY'))
            schema = inspect(connexion)
            if not all(schema.has_table(nom) for nom in ('analysis_orders', 'analysis_jobs')):
                raise ValueError('Le registre des commandes doit être initialisé avant les cadeaux.')
            for modele in (BonCadeau, LimiteBonCadeau):
                table = modele.__table__
                if options.apply:
                    table.create(connexion, checkfirst=True)
                elif not schema.has_table(table.name):
                    raise ValueError('Table cadeaux absente : ' + table.name)
            colonnes = {c['name'] for c in inspect(connexion).get_columns('bons_cadeaux')}
            for nom, definition in (('produits', 'JSON'), ('commande_id', 'VARCHAR(36)')):
                if nom not in colonnes:
                    if not options.apply:
                        raise ValueError('Colonne cadeaux absente : ' + nom)
                    connexion.execute(text(f'ALTER TABLE bons_cadeaux ADD COLUMN {nom} {definition}'))
            if options.apply:
                connexion.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS uq_bon_commande ON bons_cadeaux (commande_id)'))
            print('Stockage des bons cadeaux prêt. Aucune commande existante modifiée.')
    finally:
        moteur.dispose()


if __name__ == '__main__':
    main()
