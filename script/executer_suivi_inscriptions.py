"""Sans option : compteurs en lecture seule. --executer : passage réel sur Railway uniquement."""
import argparse
import json
import os
from pathlib import Path
import sys

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--production", action="store_true")
    parser.add_argument("--executer", action="store_true")
    options = parser.parse_args()
    if options.executer and not options.production:
        raise ValueError("Aucun envoi ni effacement n’est autorisé par ce lanceur local.")
    from dotenv import load_dotenv
    load_dotenv(RACINE / '.env')
    if options.production:
        uri = os.getenv('DATABASE_URL', '').replace('postgres://', 'postgresql://', 1)
        if not uri.startswith(('postgresql://', 'postgresql+psycopg')):
            raise ValueError('DATABASE_URL PostgreSQL requise.')
    else:
        if os.getenv('RAILWAY_ENVIRONMENT_ID'):
            raise ValueError('Sur Railway, utiliser --production.')
        uri = 'sqlite:///' + str(RACINE / 'instance/journal.db')
    from flask import Blueprint, Flask
    from sqlalchemy import func, select
    from extensions import db
    from models.espace_personnel import SuiviInscriptionEspace, utcnow
    from routes.auth_espace import enregistrer_routes_auth
    from utils.parcours_inscription import DELAI_NETTOYAGE, DELAI_RELANCE, automatique_actif, stockage_pret
    app = Flask('suivi_inscriptions', root_path=str(RACINE))
    app.config.update(SECRET_KEY=os.getenv('SECRET_KEY'), SQLALCHEMY_DATABASE_URI=uri,
        SQLALCHEMY_BINDS={'journal': uri} if getattr(SuiviInscriptionEspace, '__bind_key__', None) else {},
        SQLALCHEMY_TRACK_MODIFICATIONS=False, SQLALCHEMY_ENGINE_OPTIONS={'hide_parameters': True})
    db.init_app(app)
    bp = Blueprint('espace_personnel', __name__, url_prefix='/mon-espace')
    enregistrer_routes_auth(bp)
    app.register_blueprint(bp)
    with app.app_context():
        if not stockage_pret():
            raise ValueError('Préparer le suivi avec scripts/migrate_suivi_inscriptions.py.')
        if options.executer:
            if not automatique_actif():
                raise ValueError('Automatisation non activée ; aucun envoi ni effacement.')
            from services.inscriptions_worker import passage_avec_verrou
            print(json.dumps(passage_avec_verrou(app), ensure_ascii=False))
        else:
            maintenant = utcnow()
            def nombre(*criteres):
                return db.session.execute(select(func.count()).select_from(SuiviInscriptionEspace).where(*criteres)).scalar_one()
            print(json.dumps({'mode': 'lecture_seule', 'automatique_actif': automatique_actif(),
                'suivis': nombre(),
                'relances_a_examiner': nombre(SuiviInscriptionEspace.terminee_le.is_(None),
                    SuiviInscriptionEspace.a_verifier.is_(False),
                    SuiviInscriptionEspace.etat_relance == 'non_tentee',
                    SuiviInscriptionEspace.derniere_demande <= maintenant - DELAI_RELANCE,
                    SuiviInscriptionEspace.derniere_demande > maintenant - DELAI_NETTOYAGE),
                'effacements_a_controler': nombre(SuiviInscriptionEspace.terminee_le.is_(None),
                    SuiviInscriptionEspace.a_verifier.is_(False),
                    SuiviInscriptionEspace.derniere_demande <= maintenant - DELAI_NETTOYAGE)}, ensure_ascii=False))
        db.session.remove()


if __name__ == '__main__':
    try:
        main()
    except ValueError as erreur:
        raise SystemExit(str(erreur))
    except Exception:
        raise SystemExit('Passage interrompu ; aucune donnée personnelle ni secret affiché.')
