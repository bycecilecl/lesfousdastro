"""Notifications privées des comptes, paiements et feedbacks. Aucun envoi de mail."""
from datetime import datetime, timezone

from sqlalchemy import Integer, String, and_, cast, func, inspect, literal, select, union_all

from extensions import db
from models.espace_personnel import FactureBoussole, CommandeAbonnementEspace, NotificationAdminLue, RetourBetaMembre, UtilisateurEspace, MailEvenementAbonne


def stockage_pret():
    moteur = db.session.get_bind(mapper=NotificationAdminLue)
    return inspect(moteur).has_table(NotificationAdminLue.__tablename__)


def _requete(administratrice_id):
    # Les sources existantes restent la vérité : aucune écriture ajoutée au paiement.
    comptes = select(
        literal("compte_cree").label("nature"),
        (cast(UtilisateurEspace.id, String(20)) + literal(":")
         + cast(UtilisateurEspace.date_creation, String(50))).label("source_id"),
        UtilisateurEspace.prenom.label("prenom"), UtilisateurEspace.email.label("email"),
        UtilisateurEspace.date_creation.label("date_evenement"),
        cast(literal(None), Integer).label("montant_centimes"),
        cast(literal(None), String(3)).label("devise"),
        cast(literal(None), String(40)).label("statut_paiement"),
        cast(literal(None), String(140)).label("objet"),
    ).where(UtilisateurEspace.est_administratrice.is_(False))
    paiements = select(
        literal("paiement_confirme").label("nature"),
        CommandeAbonnementEspace.id.label("source_id"),
        UtilisateurEspace.prenom, UtilisateurEspace.email,
        CommandeAbonnementEspace.date_paiement.label("date_evenement"),
        CommandeAbonnementEspace.montant_centimes, CommandeAbonnementEspace.devise,
        CommandeAbonnementEspace.statut.label("statut_paiement"),
        cast(literal(None), String(140)).label("objet"),
    ).select_from(CommandeAbonnementEspace).join(
        UtilisateurEspace, UtilisateurEspace.id == CommandeAbonnementEspace.utilisateur_id,
    ).where(
        CommandeAbonnementEspace.sandbox.is_(False),
        CommandeAbonnementEspace.date_paiement.isnot(None),
        CommandeAbonnementEspace.fournisseur_paiement_id.isnot(None),
        CommandeAbonnementEspace.fournisseur_paiement_id != "",
        CommandeAbonnementEspace.statut.in_(("payee", "active", "rembourse", "revoque")),
    )
    # Relire les retours existants inclut aussi ceux reçus avant cette évolution.
    # La soumission reste indépendante des alertes : aucune perte ni duplication.
    retours = select(
        literal("feedback_recu").label("nature"),
        cast(RetourBetaMembre.id, String(100)).label("source_id"),
        UtilisateurEspace.prenom, UtilisateurEspace.email,
        RetourBetaMembre.date_creation.label("date_evenement"),
        cast(literal(None), Integer).label("montant_centimes"),
        cast(literal(None), String(3)).label("devise"),
        cast(literal(None), String(40)).label("statut_paiement"),
        RetourBetaMembre.objet.label("objet"),
    ).select_from(RetourBetaMembre).outerjoin(
        UtilisateurEspace, UtilisateurEspace.id == RetourBetaMembre.utilisateur_id,
    )
    moteur = db.session.get_bind(mapper=RetourBetaMembre)
    # Les anciennes installations sans table de feedback restent consultables.
    evenements = [comptes, paiements]
    if inspect(moteur).has_table(RetourBetaMembre.__tablename__):
        evenements.append(retours)
    if inspect(moteur).has_table(FactureBoussole.__tablename__):
        evenements.append(select(
            literal("paiement_confirme").label("nature"),
            (literal("boussole:") + cast(FactureBoussole.id, String(90))).label("source_id"),
            UtilisateurEspace.prenom, UtilisateurEspace.email,
            FactureBoussole.payee_le.label("date_evenement"),
            FactureBoussole.montant_centimes, literal("EUR").label("devise"),
            literal("active").label("statut_paiement"),
            literal("Boussole lunaire · mensualité").label("objet"),
        ).select_from(FactureBoussole).join(
            UtilisateurEspace, UtilisateurEspace.id == FactureBoussole.utilisateur_id))
    if inspect(moteur).has_table(MailEvenementAbonne.__tablename__):
        evenements.append(select(
            literal("mail_bloque").label("nature"),
            (MailEvenementAbonne.id + literal(":") + cast(MailEvenementAbonne.date_modification, String(40))).label("source_id"),
            UtilisateurEspace.prenom, UtilisateurEspace.email,
            MailEvenementAbonne.date_modification.label("date_evenement"),
            cast(literal(None), Integer).label("montant_centimes"), cast(literal(None), String(3)).label("devise"),
            MailEvenementAbonne.statut.label("statut_paiement"),
            MailEvenementAbonne.erreur.label("objet"),
        ).select_from(MailEvenementAbonne).join(UtilisateurEspace, UtilisateurEspace.id == MailEvenementAbonne.utilisateur_id).where(
            MailEvenementAbonne.statut.in_(("bloque", "suspendu", "generation_echouee", "envoi_incertain", "expire")),
            ~MailEvenementAbonne.cle_evenement.startswith("essai-")))
    sources = union_all(*evenements).subquery("notifications_sources")
    jointure = sources.outerjoin(NotificationAdminLue, and_(
        NotificationAdminLue.administratrice_id == administratrice_id,
        NotificationAdminLue.nature == sources.c.nature,
        NotificationAdminLue.source_id == sources.c.source_id,
    ))
    return select(*sources.c, NotificationAdminLue.lue_le).select_from(jointure)


def _executer(requete):
    return db.session.execute(requete, bind_arguments={"mapper": UtilisateurEspace})


def compteurs_non_lus(administratrice_id):
    """Même état de lecture pour le total et l'alerte dédiée aux retours."""
    if not stockage_pret():
        return {"non_lues": 0, "retours_beta": 0}
    requete = _requete(administratrice_id).where(NotificationAdminLue.lue_le.is_(None)).subquery()
    nombres = dict(_executer(select(requete.c.nature, func.count()).group_by(requete.c.nature)).all())
    return {"non_lues": sum(nombres.values()), "retours_beta": nombres.get("feedback_recu", 0)}


def nombre_non_lues(administratrice_id):
    return compteurs_non_lus(administratrice_id)["non_lues"]


def marquer_retours_lus(administratrice_id, identifiants):
    """Ne marque que les retours effectivement chargés sur la page consultée."""
    if not stockage_pret():
        return
    identifiants = {str(identifiant) for identifiant in identifiants
                    if isinstance(identifiant, int) and not isinstance(identifiant, bool) and identifiant > 0}
    if not identifiants:
        return
    dialecte = db.session.get_bind(mapper=NotificationAdminLue).dialect.name
    if dialecte == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialecte == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        raise ValueError("Stockage des notifications non pris en charge.")
    maintenant = datetime.now(timezone.utc)
    valeurs = [{"administratrice_id": administratrice_id, "nature": "feedback_recu",
                "source_id": identifiant, "lue_le": maintenant} for identifiant in sorted(identifiants)]
    db.session.execute(insert(NotificationAdminLue).values(valeurs).on_conflict_do_nothing(
        index_elements=("administratrice_id", "nature", "source_id")),
        bind_arguments={"mapper": NotificationAdminLue})
    db.session.commit()


def lister(administratrice_id, page=1, non_lues=False):
    requete = _requete(administratrice_id)
    if non_lues:
        requete = requete.where(NotificationAdminLue.lue_le.is_(None))
    nombre = _executer(select(func.count()).select_from(requete.subquery())).scalar_one()
    pages = max(1, (nombre + 29) // 30)
    page = min(pages, max(1, page))
    lignes = _executer(requete.order_by(
        requete.selected_columns.date_evenement.desc(),
        requete.selected_columns.nature, requete.selected_columns.source_id.desc(),
    ).offset((page - 1) * 30).limit(30)).mappings().all()
    return lignes, nombre, page, pages


def marquer_lues(administratrice_id, *, nature=None, source_id=None):
    """Marque seulement les événements présents à la demande, sans toucher aux sources."""
    requete = _requete(administratrice_id).where(NotificationAdminLue.lue_le.is_(None))
    if nature is not None:
        if nature not in {"compte_cree", "paiement_confirme", "feedback_recu", "mail_bloque"} or not source_id or len(source_id) > 100:
            return
        requete = requete.where(
            requete.selected_columns.nature == nature,
            requete.selected_columns.source_id == source_id,
        )
    evenements = _executer(requete).mappings().all()
    if not evenements:
        return
    dialecte = db.session.get_bind(mapper=NotificationAdminLue).dialect.name
    if dialecte == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialecte == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        raise ValueError("Stockage des notifications non pris en charge.")
    maintenant = datetime.now(timezone.utc)
    for evenement in evenements:
        db.session.execute(insert(NotificationAdminLue).values(
            administratrice_id=administratrice_id, nature=evenement["nature"],
            source_id=evenement["source_id"], lue_le=maintenant,
        ).on_conflict_do_nothing(index_elements=("administratrice_id", "nature", "source_id")))
    db.session.commit()
