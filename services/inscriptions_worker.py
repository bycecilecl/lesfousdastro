"""Une vérification par heure sur le serveur existant ; jamais active en local."""
from threading import Event, Thread

CLE_VERROU = 202612141230


def passage_avec_verrou(app):
    from sqlalchemy import text
    from extensions import db
    from models.espace_personnel import SuiviInscriptionEspace
    from utils.parcours_inscription import automatique_actif, passer
    if not automatique_actif():
        return {"statut": "desactive"}
    with app.app_context():
        try:
            moteur = db.session.get_bind(mapper=SuiviInscriptionEspace)
            if moteur.dialect.name != "postgresql":
                return {"statut": "hors_production"}
            with moteur.connect() as verrou:
                acquis = verrou.execute(text("SELECT pg_try_advisory_lock(:cle)"), {"cle": CLE_VERROU}).scalar_one()
                verrou.commit()
                if not acquis:
                    return {"statut": "autre_worker_actif"}
                try:
                    return passer()
                finally:
                    db.session.remove()
                    try:
                        verrou.execute(text("SELECT pg_advisory_unlock(:cle)"), {"cle": CLE_VERROU})
                        verrou.commit()
                    except Exception:
                        verrou.invalidate()
        finally:
            db.session.remove()


def demarrer_inscriptions(app):
    from utils.parcours_inscription import automatique_actif
    if app.extensions.get("inscriptions_worker") or not automatique_actif():
        return False
    arret = Event()

    def boucle():
        while not arret.wait(3600) and automatique_actif():
            try:
                resultat = passage_avec_verrou(app)
                if any(resultat.get(cle) for cle in ("relances", "supprimees", "incidents")):
                    app.logger.info("[INSCRIPTIONS] %s", resultat)
            except Exception:
                app.logger.warning("[INSCRIPTIONS] Passage interrompu ; aucun détail personnel journalisé")

    thread = Thread(target=boucle, name="inscriptions-inachevees", daemon=True)
    app.extensions["inscriptions_worker"] = {"thread": thread, "arret": arret}
    app.logger.info("[INSCRIPTIONS] Suivi automatique activé ; premier contrôle dans une heure")
    thread.start()
    return True
