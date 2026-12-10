"""Tables additives sur le bind principal ; aucun changement aux commandes existantes."""
import uuid
from datetime import datetime, timezone
from extensions import db


def maintenant():
    return datetime.now(timezone.utc)


class BonCadeau(db.Model):
    __tablename__ = "bons_cadeaux"
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    produit = db.Column(db.String(80), nullable=False)
    libelle = db.Column(db.String(160), nullable=False)
    montant = db.Column(db.Integer, nullable=False)
    produits = db.Column(db.JSON)
    commande_id = db.Column(db.String(36), unique=True)
    email_acheteur = db.Column(db.String(254), nullable=False)
    destinataire = db.Column(db.String(100), nullable=False, default="")
    message = db.Column(db.String(600), nullable=False, default="")
    mode = db.Column(db.String(8), nullable=False)
    etat = db.Column(db.String(24), nullable=False, default="pending")
    stripe_session = db.Column(db.String(255), unique=True)
    stripe_payment = db.Column(db.String(255), unique=True)
    code_hash = db.Column(db.String(64), unique=True, nullable=False)
    cree_le = db.Column(db.DateTime(timezone=True), nullable=False, default=maintenant)
    paye_le = db.Column(db.DateTime(timezone=True))
    email_etat = db.Column(db.String(20), nullable=False, default="pending")
    email_tente_le = db.Column(db.DateTime(timezone=True))
    beneficiaire = db.Column(db.JSON)
    proprietaire_hash = db.Column(db.String(64))
    utilise_le = db.Column(db.DateTime(timezone=True))
    termine_le = db.Column(db.DateTime(timezone=True))
    pdf_url = db.Column(db.Text)
    reference_incident = db.Column(db.String(36))


class LimiteBonCadeau(db.Model):
    __tablename__ = "limites_bons_cadeaux"
    cle = db.Column(db.String(64), primary_key=True)
    debut = db.Column(db.DateTime(timezone=True), nullable=False)
    nombre = db.Column(db.Integer, nullable=False)
