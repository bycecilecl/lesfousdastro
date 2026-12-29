"""Vérifie les rappels et alertes e-mail de l’administratrice."""
import os
from threading import Event, Thread


CLE_VERROU = 202611200901


def passage_avec_verrou(app):
    from sqlalchemy import text
    from extensions import db
    from models.espace_personnel import ReglageRappelsLunaisons
    from utils.alertes_email_admin import passer_alertes
    from utils.rappels_lunaisons import passer_rappels, stockage_pret
    with app.app_context():
        try:
            if not stockage_pret():
                return {"statut": "stockage_absent"}
            moteur = db.session.get_bind(mapper=ReglageRappelsLunaisons)
            if moteur.dialect.name != "postgresql":
                return {"statut": "hors_production"}
            with moteur.connect() as verrou:
                acquis = verrou.execute(text("SELECT pg_try_advisory_lock(:cle)"), {"cle": CLE_VERROU}).scalar_one()
                verrou.commit()
                if not acquis:
                    return {"statut": "autre_worker_actif"}
                try:
                    try:
                        resultat = passer_rappels()
                    except Exception:
                        app.logger.exception("[RAPPELS LUNAISONS] Passage interrompu")
                        resultat = {"statut": "erreur"}
                    finally:
                        db.session.remove()
                    try:
                        resultat["alertes_envoyees"] = passer_alertes()
                    except Exception:
                        app.logger.exception("[ALERTES ADMIN] Passage interrompu")
                    return resultat
                finally:
                    db.session.remove()
                    try:
                        verrou.execute(text("SELECT pg_advisory_unlock(:cle)"), {"cle": CLE_VERROU})
                        verrou.commit()
                    except Exception:
                        verrou.invalidate()
        finally:
            db.session.remove()


def demarrer_rappels_lunaisons(app):
    if app.extensions.get("rappels_lunaisons_worker") or not os.getenv("RAILWAY_ENVIRONMENT_ID"):
        return False
    arret = Event()

    def boucle():
        dernier = None
        while not arret.is_set():
            try:
                resultat = passage_avec_verrou(app)
                if resultat["statut"] != dernier or resultat.get("envoyes") or resultat.get("alertes_envoyees"):
                    app.logger.info("[RAPPELS LUNAISONS] %s", resultat)
                dernier = resultat["statut"]
            except Exception:
                app.logger.exception("[RAPPELS LUNAISONS] Passage interrompu ; aucune tentative engagée rejouée")
            arret.wait(60)

    thread = Thread(target=boucle, name="rappels-lunaisons", daemon=True)
    app.extensions["rappels_lunaisons_worker"] = {"thread": thread, "arret": arret}
    thread.start()
    return True
