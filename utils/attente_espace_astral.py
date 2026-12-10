"""Liste d'attente pour l'ouverture d'Espace Astral. Aucun envoi de mail."""
import re
from uuid import uuid4

from sqlalchemy import inspect
from extensions import db
from models.espace_personnel import AttenteEspaceAstral, utcnow

VERSION = "ouverture_espace_astral_janvier_2027_v1"
CONSENTEMENT = "Je souhaite recevoir un email pour l’ouverture d’Espace Astral en janvier 2027."


def stockage_pret():
    return inspect(db.session.get_bind(mapper=AttenteEspaceAstral)).has_table(AttenteEspaceAstral.__tablename__)


def email_valide(valeur):
    email = (valeur or "").strip().lower()
    if len(email) > 255 or not re.fullmatch(
        r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,63}", email,
    ) or '..' in email:
        raise ValueError("Renseigne une adresse email valide.")
    return email


def inscrire(email):
    dialecte = db.session.get_bind(mapper=AttenteEspaceAstral).dialect.name
    if dialecte == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialecte == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        raise RuntimeError("Stockage non pris en charge.")
    requete = insert(AttenteEspaceAstral).values(
        id=str(uuid4()), email=email, consentement_version=VERSION, date_inscription=utcnow(),
    ).on_conflict_do_nothing(index_elements=["email"])
    db.session.execute(requete, bind_arguments={"mapper": AttenteEspaceAstral})
    db.session.commit()
