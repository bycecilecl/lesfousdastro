"""Maintenance ciblée : sans option, lecture seule. Pas de serveur ni de worker démarré."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--email", required=True)
    actions = p.add_mutually_exclusive_group()
    actions.add_argument("--resynchroniser", action="store_true", help="Répare les dates futures sans IA ni envoi.")
    actions.add_argument("--rattraper", action="store_true", help="Répare le calendrier et traite une fois le mail ciblé.")
    actions.add_argument("--relancer-budget", action="store_true", help="Relance un mail bloqué pour taille avant tout appel IA, dans son créneau normal.")
    p.add_argument("--mail")
    p.add_argument("--autoriser-envoi", action="store_true")
    o = p.parse_args()
    if o.rattraper and (not o.mail or not o.autoriser_envoi):
        p.error("Le rattrapage exige --mail et --autoriser-envoi, sur demande explicite de Cécile.")
    if o.relancer_budget and (not o.mail or not o.autoriser_envoi):
        p.error("La relance de budget exige --mail et --autoriser-envoi, sur demande explicite de Cécile.")
    from utils.application_mails_evenements import creer_application
    from extensions import db
    from sqlalchemy import text
    from models.espace_personnel import MailEvenementAbonne, UtilisateurEspace
    app = creer_application()
    with app.app_context():
        moteur = db.session.get_bind(mapper=MailEvenementAbonne)
        try:
            if not (o.resynchroniser or o.rattraper or o.relancer_budget):
                compte = UtilisateurEspace.query.filter_by(email=o.email.strip().lower()).one()
                mails = MailEvenementAbonne.query.filter_by(utilisateur_id=compte.id).order_by(MailEvenementAbonne.date_prevue).all()
                print(json.dumps([{"id":m.id,"nature":m.nature,"statut":m.statut,"date_prevue":m.date_prevue,"date_envoi":m.date_envoi,"erreur":m.erreur} for m in mails],default=str,ensure_ascii=False))
                return
            if moteur.dialect.name != "postgresql":
                raise ValueError("La réparation réelle exige PostgreSQL en production ; aucun essai local implicite.")
            # Même verrou que les quatre workers : pas de course avec le programme automatique.
            with moteur.connect() as verrou:
                if not verrou.execute(text("SELECT pg_try_advisory_lock(202612010915)")).scalar_one():
                    raise ValueError("Un worker traite déjà les mails. Aucun changement ni appel engagé.")
                verrou.commit()
                try:
                    from utils.maintenance_mails_evenements import resynchroniser, rattraper, relancer_budget
                    if o.relancer_budget:
                        resultat = relancer_budget(o.email, o.mail)
                    elif o.rattraper:
                        resultat = rattraper(o.email, o.mail)
                    else:
                        compte, inscription, avant, nouveaux = resynchroniser(o.email)
                        resultat = {"statut":"resynchronise","compte":compte.id,"rendez_vous_ajoutes":nouveaux,"appels_IA":0,"envois":0}
                    print("RESULTAT_REPARATION=" + json.dumps(resultat,default=str,ensure_ascii=False),flush=True)
                finally:
                    db.session.remove()
                    try:
                        verrou.execute(text("SELECT pg_advisory_unlock(202612010915)"));verrou.commit()
                    except Exception:
                        verrou.invalidate()
        finally:
            db.session.remove()
            for engine in db.engines.values():
                engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        raise SystemExit(str(exc))
