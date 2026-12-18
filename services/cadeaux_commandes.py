"""Relie les bons aux commandes et aux tâches persistantes de production."""
from threading import Thread
from urllib.parse import unquote, urlsplit
import uuid

from flask import abort, current_app, session
from sqlalchemy import update

from config.cadeaux import ANALYSES_CADEAUX, CONTENUS_CADEAUX, actif
from config.products import PRODUCTS
from extensions import db
from models.analysis_orders import AnalysisJob, AnalysisOrder
from models.cadeaux import BonCadeau, maintenant


def reserver_commande(bon, infos):
    from services.analysis_orders import owner_hash
    from services.cadeaux import proprietaire

    produits = bon.produits or list(CONTENUS_CADEAUX.get(bon.produit, ()))
    if (not produits or len(produits) != len(set(produits))
            or any(p not in ANALYSES_CADEAUX for p in produits)):
        abort(409, "Le contenu de ce bon demande une vérification.")
    commande = AnalysisOrder(
        id=str(uuid.uuid4()), owner_hash=owner_hash(), provider="gift", status="paid", sandbox=bon.mode == "test",
        provider_id="gift:bon:" + bon.id, payment_id="gift:bon:" + bon.id,
        items=[{"key": bon.produit, "quantity": 1, "price_cents": bon.montant}],
        products=list(produits), beneficiary=dict(infos), amount_cents=bon.montant, currency="EUR",
    )
    revendication = db.session.execute(update(BonCadeau).where(
        BonCadeau.id == bon.id, BonCadeau.etat == "paid", BonCadeau.commande_id.is_(None),
    ).values(etat="running", commande_id=commande.id, beneficiaire=dict(infos),
             proprietaire_hash=proprietaire(), utilise_le=maintenant()))
    if revendication.rowcount != 1:
        db.session.rollback()
        return False
    db.session.add(commande)
    db.session.flush()
    for produit in [*produits, "__delivery", "__clarification"]:
        db.session.add(AnalysisJob(order_id=commande.id, product=produit))
    db.session.commit()
    session["analysis_order_id"] = commande.id
    return True


def cle_s3_du_rapport(url):
    """Extrait une clé dans notre bucket ; n'effectue aucune requête à l'URL."""
    from utils.s3_utils import _S3_BUCKET, _REGION
    morceaux = urlsplit(url)
    if morceaux.scheme != "https" or not _S3_BUCKET:
        raise ValueError("Rapport privé non confirmé.")
    hote = morceaux.hostname
    if hote in {f"{_S3_BUCKET}.s3.amazonaws.com", f"{_S3_BUCKET}.s3.{_REGION}.amazonaws.com",
                f"{_S3_BUCKET}.s3-{_REGION}.amazonaws.com"}:
        cle = unquote(morceaux.path.lstrip("/"))
    elif hote in {"s3.amazonaws.com", f"s3.{_REGION}.amazonaws.com"} and morceaux.path.startswith("/" + _S3_BUCKET + "/"):
        cle = unquote(morceaux.path[len(_S3_BUCKET) + 2:])
    else:
        raise ValueError("Le rapport ne provient pas du stockage privé configuré.")
    if not cle or not cle.endswith(".pdf"):
        raise ValueError("Clé du rapport invalide.")
    return cle


def lancer(bon):
    app = current_app._get_current_object()
    Thread(target=_executer, args=(app, bon.id), name="cadeau-" + bon.id[:8], daemon=True).start()


def _executer(app, bon_id):
    with app.app_context():
        bon = db.session.get(BonCadeau, bon_id)
        if not bon or bon.etat != "running" or not bon.commande_id:
            return
        try:
            from routes.checkout import generer_analyse_pack, envoyer_email_pack_termine
            from services.analysis_orders import claim_notice
            commande = db.session.get(AnalysisOrder, bon.commande_id)
            if not commande or commande.status != "paid":
                raise ValueError("Commande cadeau indisponible.")
            rapports = []
            for produit in commande.products:
                db.session.refresh(bon)
                if bon.etat != "running":
                    return
                rapport = generer_analyse_pack(produit, {"secure_order_id": commande.id,
                    "infos_utilisateur": dict(commande.beneficiary)})
                cle = cle_s3_du_rapport(rapport["pdf_url"])
                tache = AnalysisJob.query.filter_by(order_id=commande.id, product=produit).one()
                tache.result = {**tache.result, "cadeau_s3_key": cle}
                db.session.commit()
                rapports.append(rapport)
            termine = db.session.execute(update(BonCadeau).where(
                BonCadeau.id == bon_id, BonCadeau.etat == "running",
            ).values(etat="complete", termine_le=maintenant()))
            db.session.commit()
            if termine.rowcount != 1:
                return
            if actif("CADEAUX_EMAILS_ENABLED") and claim_notice(commande.id, "__delivery"):
                try:
                    envoye = envoyer_email_pack_termine(commande.beneficiary, rapports)
                except Exception:
                    envoye = False
                tache = AnalysisJob.query.filter_by(order_id=commande.id, product="__delivery").one()
                tache.status = "complete" if envoye else "review"
                db.session.commit()
        except Exception:
            db.session.rollback()
            reference = str(uuid.uuid4())
            db.session.execute(update(BonCadeau).where(
                BonCadeau.id == bon_id, BonCadeau.etat == "running",
            ).values(etat="review", reference_incident=reference))
            db.session.commit()
            current_app.logger.error("Bon cadeau %s : contrôle requis, incident %s", bon_id, reference)


def rapports_du_bon(bon):
    if not bon.commande_id:
        return []
    commande = db.session.get(AnalysisOrder, bon.commande_id)
    if not commande or commande.status != "paid":
        return []
    rapports = []
    for produit in commande.products:
        tache = AnalysisJob.query.filter_by(order_id=commande.id, product=produit).one_or_none()
        resultat = tache.result if tache and isinstance(tache.result, dict) else {}
        rapports.append({"produit": produit, "libelle": resultat.get("label") or PRODUCTS.get(produit, {}).get("label", produit)})
    return rapports


def lien_rapport(bon, produit):
    from utils.s3_utils import _s3, _S3_BUCKET, _EXPIRES
    if bon.etat != "complete":
        return None
    rapports = rapports_du_bon(bon)
    if not produit and len(rapports) == 1:
        produit = rapports[0]["produit"]
    if produit not in {r["produit"] for r in rapports}:
        return None
    tache = AnalysisJob.query.filter_by(order_id=bon.commande_id, product=produit, status="complete").first()
    if tache and produit in {"voie_pro", "duo_amoureux_1", "duo_amoureux_2"}:
        from services.nouvelles_offres_resultats import presentation_resultat
        commande = db.session.get(AnalysisOrder, bon.commande_id)
        try:
            presentation_resultat(tache, dict(commande.beneficiary))
        except Exception:
            db.session.rollback()
            current_app.logger.error("Mise en page à vérifier pour le bon %s, produit %s", bon.id, produit)
    cle = (tache.result or {}).get("cadeau_s3_key") if tache else None
    if not cle:
        return None
    return _s3.generate_presigned_url("get_object", Params={"Bucket": _S3_BUCKET, "Key": cle,
        "ResponseContentType": "application/pdf", "ResponseContentDisposition": 'attachment; filename="Mon_analyse.pdf"'},
        ExpiresIn=min(_EXPIRES, 3600))
