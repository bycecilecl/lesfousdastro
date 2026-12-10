"""Autorise l'état lu des feedbacks, en conservant toutes les notifications lues."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3

RACINE = Path(__file__).resolve().parents[1]
CONTRAINTE = "ck_notification_admin_nature"
NATURES = "nature IN ('compte_cree', 'paiement_confirme', 'feedback_recu', 'mail_bloque')"
COLONNES = {"administratrice_id", "nature", "source_id", "lue_le"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--production", action="store_true")
    options = parser.parse_args()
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
                    connexion.execute(text("SELECT pg_advisory_xact_lock(2026120512)"))
                else:
                    connexion.execute(text("SET TRANSACTION READ ONLY"))
                schema = inspect(connexion)
                if not schema.has_table("notifications_admin_lues"):
                    raise ValueError("Préparer d’abord le stockage des notifications administratrice.")
                contraintes = schema.get_check_constraints("notifications_admin_lues")
                actuelle = next((c["sqltext"] for c in contraintes if c["name"] == CONTRAINTE), None)
                if actuelle is None:
                    raise ValueError("Contrainte des notifications inattendue ; aucune modification.")
                prete = all("'"+n+"'" in actuelle for n in ("feedback_recu", "mail_bloque"))
                if options.check and not prete:
                    raise ValueError("Migration des notifications de feedback à appliquer.")
                if options.apply and not prete:
                    connexion.execute(text(f'ALTER TABLE notifications_admin_lues DROP CONSTRAINT "{CONTRAINTE}"'))
                    connexion.execute(text(f'ALTER TABLE notifications_admin_lues ADD CONSTRAINT "{CONTRAINTE}" CHECK ({NATURES})'))
                print("Notifications de feedback et incidents mail :", "prêtes" if prete or options.apply else "migration à appliquer")
        finally:
            moteur.dispose()
    else:
        if any(os.getenv(n) for n in ("RAILWAY_PROJECT_ID", "RAILWAY_ENVIRONMENT_ID", "RAILWAY_SERVICE_ID")):
            raise ValueError("Sur Railway, utiliser explicitement --production.")
        base = RACINE / "instance/journal.db"
        with closing(sqlite3.connect(base.as_uri() + "?mode=rw", uri=True, timeout=20)) as connexion:
            if options.apply:
                connexion.execute("BEGIN IMMEDIATE")
            definition = connexion.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='notifications_admin_lues'").fetchone()
            if not definition:
                raise ValueError("Préparer d’abord le stockage des notifications administratrice.")
            prete = all("'"+n+"'" in definition[0] for n in ("feedback_recu", "mail_bloque"))
            if options.check and not prete:
                raise ValueError("Migration des notifications de feedback à appliquer.")
            if options.apply and not prete:
                colonnes = {c[1] for c in connexion.execute("PRAGMA table_info(notifications_admin_lues)")}
                annexes = connexion.execute("SELECT 1 FROM sqlite_master WHERE tbl_name='notifications_admin_lues' AND type IN ('trigger','index') AND sql IS NOT NULL").fetchone()
                if colonnes != COLONNES or annexes:
                    raise ValueError("Structure des notifications inattendue ; aucune modification.")
                sauvegarde = base.with_name("journal.db.backup-notifications-feedback-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
                with closing(sqlite3.connect(base.as_uri() + "?mode=ro", uri=True)) as source, closing(sqlite3.connect(sauvegarde)) as destination:
                    os.chmod(sauvegarde, 0o600)
                    source.backup(destination)
                connexion.execute(f'''CREATE TABLE notifications_admin_lues_avec_feedback (
                    administratrice_id INTEGER NOT NULL, nature VARCHAR(24) NOT NULL,
                    source_id VARCHAR(100) NOT NULL, lue_le DATETIME NOT NULL,
                    PRIMARY KEY (administratrice_id, nature, source_id),
                    CONSTRAINT {CONTRAINTE} CHECK ({NATURES}))''')
                connexion.execute("INSERT INTO notifications_admin_lues_avec_feedback SELECT administratrice_id, nature, source_id, lue_le FROM notifications_admin_lues")
                connexion.execute("DROP TABLE notifications_admin_lues")
                connexion.execute("ALTER TABLE notifications_admin_lues_avec_feedback RENAME TO notifications_admin_lues")
                print("Sauvegarde :", sauvegarde)
            if options.apply:
                connexion.commit()
            print("Notifications de feedback et incidents mail :", "prêtes" if prete or options.apply else "migration à appliquer")
    print("Aucun feedback ni état de lecture ajouté. Aucun e-mail envoyé.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as erreur:
        raise SystemExit(str(erreur))
    except Exception:
        raise SystemExit("Migration interrompue ; aucun secret ou contenu personnel affiché.")
