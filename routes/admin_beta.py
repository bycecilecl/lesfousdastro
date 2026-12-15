"""Invitations, inscriptions et paiements de la bêta, sans envoi ni génération."""
from datetime import datetime, timezone

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import and_, case, inspect, or_

from extensions import db
from models.espace_personnel import (
    AbonnementEspace, CommandeAbonnementEspace, InscriptionMailsBeta, InvitationOffreBeta, UtilisateurEspace,
)
from utils.acces_abonnement import FORMULES_ABONNEMENT, STATUTS_ACTIFS, acces_abonnement
from utils.auth_espace import administratrice_connectee, utilisateur_connecte, verifier_csrf_espace
from utils.invitations_beta import OFFRE_BETA, autoriser_adresses_beta, stockage_invitations_pret
from utils.mails_evenements import PARIS, utc
from utils.souscription_espace import configuration_paiement

admin_beta_bp = Blueprint('admin_beta', __name__, url_prefix='/admin/beta-testeurs')
STATUTS_PAIEMENT = {
    'creation_en_cours': 'Préparation du paiement', 'prete': 'Paiement à terminer',
    'changement_en_cours': 'Changement de paiement en cours',
    'verification_requise': 'Paiement à vérifier',
    'creation_incertaine': 'Préparation à vérifier', 'capture_en_cours': 'Confirmation en cours',
    'modification_en_cours': 'Changement d’option en cours', 'modification_incertaine': 'Changement d’option à reprendre',
    'capture_incertaine': 'Confirmation à vérifier', 'payee': 'Payé · profil à compléter',
    'active': 'Payé · inscription confirmée', 'rembourse': 'Remboursé', 'revoque': 'Révoqué',
}


@admin_beta_bp.before_request
def proteger():
    if not administratrice_connectee():
        abort(404)
    if request.method == 'POST':
        verifier_csrf_espace()


@admin_beta_bp.after_request
def prive(reponse):
    reponse.headers['Cache-Control'] = 'private, no-store'
    reponse.headers['X-Robots-Tag'] = 'noindex, nofollow'
    return reponse


def _table_prete(modele):
    return inspect(db.session.get_bind(mapper=modele)).has_table(modele.__tablename__)


@admin_beta_bp.route('/liste-attente-espace-astral', methods=['GET', 'POST'])
def attente_espace_astral():
    import csv
    import io
    from flask import Response
    from models.espace_personnel import AttenteEspaceAstral
    prete = _table_prete(AttenteEspaceAstral)
    if request.method == 'POST':
        if not prete:
            abort(503)
        if request.form.get('action') == 'retirer':
            ligne = db.session.get(AttenteEspaceAstral, request.form.get('id', ''))
            if ligne:
                db.session.delete(ligne)
                db.session.commit()
            flash('Adresse retirée de la liste d’attente.', 'success')
            return redirect(url_for('admin_beta.attente_espace_astral'), code=303)
        if request.form.get('action') == 'exporter':
            sortie = io.StringIO(newline='')
            ecrire = csv.writer(sortie)
            ecrire.writerow(['Email', 'Inscription UTC', 'Consentement'])
            for ligne in AttenteEspaceAstral.query.order_by(AttenteEspaceAstral.date_inscription).all():
                # Neutraliser les formules lors d'une ouverture dans un tableur.
                email = ("'" + ligne.email) if ligne.email[:1] in '=+-@' else ligne.email
                ecrire.writerow([email, utc(ligne.date_inscription).isoformat(), ligne.consentement_version])
            reponse = Response('\ufeff' + sortie.getvalue(), content_type='text/csv; charset=utf-8')
            reponse.headers['Content-Disposition'] = 'attachment; filename="attente-espace-astral.csv"'
            return reponse
        abort(400)
    nombre = AttenteEspaceAstral.query.count() if prete else 0
    pages = max(1, (nombre + 49) // 50)
    page = min(pages, max(1, request.args.get('page', 1, type=int) or 1))
    lignes = AttenteEspaceAstral.query.order_by(AttenteEspaceAstral.date_inscription.desc()).offset((page-1)*50).limit(50).all() if prete else []
    return render_template('admin/attente_espace_astral.html', lignes=lignes, nombre=nombre,
                           prete=prete, page=page, pages=pages)


@admin_beta_bp.route('/comptes')
def comptes():
    """Tous les comptes et leurs droits actuels, sans charger leurs données privées."""
    maintenant = datetime.now(timezone.utc)
    recherche = request.args.get('q', '').strip()[:200]
    formules = {
        'toutes': 'Toutes les formules',
        'gratuit': 'Espace gratuit',
        'rl': 'Boussole lunaire · RL',
        'complet': 'Accompagnement complet · bêta incluse',
    }
    filtre = request.args.get('formule', 'toutes')
    if filtre not in formules:
        filtre = 'toutes'
    parcours = request.args.get('parcours', 'tous')
    if parcours not in {'tous', 'mot_de_passe', 'premiere_connexion', 'utilise'}:
        parcours = 'tous'
    requete = db.session.query(
        UtilisateurEspace.id, UtilisateurEspace.prenom, UtilisateurEspace.email,
        UtilisateurEspace.actif, UtilisateurEspace.est_administratrice,
        UtilisateurEspace.date_creation, UtilisateurEspace.derniere_connexion_le,
        UtilisateurEspace.derniere_visite_le, AbonnementEspace,
    ).select_from(UtilisateurEspace).outerjoin(
        AbonnementEspace, AbonnementEspace.utilisateur_id == UtilisateurEspace.id)
    total = requete.count()
    if recherche:
        terme = '%' + recherche.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        requete = requete.filter(or_(
            UtilisateurEspace.prenom.ilike(terme, escape='\\'),
            UtilisateurEspace.email.ilike(terme, escape='\\'),
        ))
    # Même règle de statut et de dates que acces_abonnement(), appliquée au filtre SQL.
    formule_effective = case((and_(
        UtilisateurEspace.actif == 1,
        AbonnementEspace.statut.in_(tuple(STATUTS_ACTIFS)),
        AbonnementEspace.formule.in_(tuple(FORMULES_ABONNEMENT)),
        or_(AbonnementEspace.date_debut.is_(None), AbonnementEspace.date_debut <= maintenant),
        or_(AbonnementEspace.date_fin.is_(None), AbonnementEspace.date_fin > maintenant),
    ), AbonnementEspace.formule), else_='espace_gratuit')
    codes = {
        'gratuit': ('espace_gratuit',),
        'rl': ('boussole_lunaire',),
        'complet': ('accompagnement_astral', 'beta_accompagnement'),
    }
    if filtre in codes:
        requete = requete.filter(formule_effective.in_(codes[filtre]))
    sans_acces = and_(UtilisateurEspace.derniere_connexion_le.is_(None), UtilisateurEspace.derniere_visite_le.is_(None))
    avec_mot_de_passe = and_(UtilisateurEspace.mot_de_passe_hash.isnot(None), UtilisateurEspace.mot_de_passe_hash != '')
    if parcours == 'mot_de_passe':
        requete = requete.filter(sans_acces, ~avec_mot_de_passe, UtilisateurEspace.actif == 1, UtilisateurEspace.est_administratrice.is_(False))
    elif parcours == 'premiere_connexion':
        requete = requete.filter(sans_acces, avec_mot_de_passe, UtilisateurEspace.actif == 1, UtilisateurEspace.est_administratrice.is_(False))
    elif parcours == 'utilise':
        requete = requete.filter(~sans_acces)
    nombre = requete.count() if recherche or filtre != 'toutes' or parcours != 'tous' else total
    pages = max(1, (nombre + 49) // 50)
    page = min(pages, max(1, request.args.get('page', 1, type=int)))
    lignes = requete.order_by(UtilisateurEspace.date_creation.desc(), UtilisateurEspace.id.desc()).offset(
        (page - 1) * 50).limit(50).all()
    comptes_affiches = []
    for identifiant, prenom, email, actif, admin, creation, derniere_connexion, derniere_visite, abonnement in lignes:
        droits = acces_abonnement(abonnement, maintenant)
        etat = 'Gratuit'
        if abonnement:
            if abonnement.formule not in FORMULES_ABONNEMENT:
                etat = 'Formule à vérifier'
            elif abonnement.statut not in STATUTS_ACTIFS:
                etat = 'Inactif'
            elif abonnement.date_fin and utc(abonnement.date_fin) <= maintenant:
                etat = 'Terminé'
            elif abonnement.date_debut and utc(abonnement.date_debut) > maintenant:
                etat = 'À venir'
            elif droits['actif']:
                etat = 'Test / accès offert' if abonnement.statut == 'test' else 'Actif'
        comptes_affiches.append({
            'id': identifiant, 'prenom': prenom, 'email': email, 'actif': actif == 1,
            'administratrice': admin, 'creation': creation,
            'derniere_connexion': derniere_connexion,
            'derniere_visite': derniere_visite,
            'dernier_acces': max((utc(d) for d in (derniere_visite, derniere_connexion) if d is not None), default=None),
            'acces': droits['libelle'] if actif == 1 else 'Aucun accès · compte désactivé',
            'etat': etat, 'debut': droits['date_debut'],
            'fin': droits['date_fin'],
        })
    from utils.parcours_inscription import etats_pour_comptes, automatique_actif
    etats = etats_pour_comptes([c['id'] for c in comptes_affiches])
    for compte in comptes_affiches:
        compte['inscription'] = etats.get(compte['id'], {})
    return render_template('admin/comptes_abonnements.html', comptes=comptes_affiches,
        total=total, nombre=nombre, page=page, pages=pages, recherche=recherche,
        filtre=filtre, formules=formules, utc=utc, paris=PARIS,
        inscriptions_automatiques=automatique_actif(), filtre_parcours=parcours)


@admin_beta_bp.route('/comptes/<int:utilisateur_id>')
def fiche_client(utilisateur_id):
    """Résumé administratif en lecture seule, sans contenu des observations."""
    from sqlalchemy import func
    from models.espace_personnel import (
        AnalysePersonnelle, BilanJournal30Jours, CommentaireCommunaute, CycleLunaire,
        EntreeJournal, EtatJournalQuotidien, MailEvenementAbonne, MeteoJour,
        ProfilAstral, PublicationCommunaute,
    )
    compte = db.session.get(UtilisateurEspace, utilisateur_id)
    if compte is None:
        abort(404)
    abonnement = AbonnementEspace.query.filter_by(utilisateur_id=utilisateur_id).first()
    droits = acces_abonnement(abonnement)
    profil = ProfilAstral.query.filter_by(utilisateur_id=utilisateur_id).first()
    activites = []
    for libelle, modele, identifiant, date_colonne in (
        ('Notes du journal', EntreeJournal, EntreeJournal.id, EntreeJournal.date_observation),
        ('États du jour', EtatJournalQuotidien, EtatJournalQuotidien.date_locale, EtatJournalQuotidien.date_locale),
        ('Analyses enregistrées', AnalysePersonnelle, AnalysePersonnelle.id, AnalysePersonnelle.date_creation),
        ('Bilans du journal', BilanJournal30Jours, BilanJournal30Jours.id, BilanJournal30Jours.date_creation),
        ('Météos personnelles', MeteoJour, MeteoJour.id, MeteoJour.date_creation),
        ('Publications communautaires', PublicationCommunaute, PublicationCommunaute.id, PublicationCommunaute.date_creation),
        ('Commentaires communautaires', CommentaireCommunaute, CommentaireCommunaute.id, CommentaireCommunaute.date_creation),
    ):
        if not _table_prete(modele):
            activites.append({'libelle': libelle, 'nombre': None})
            continue
        nombre, derniere = db.session.query(func.count(identifiant), func.max(date_colonne)).filter(
            modele.utilisateur_id == utilisateur_id
        ).one()
        date_affichee = (utc(derniere).astimezone(PARIS).strftime('%d/%m/%Y')
                         if isinstance(derniere, datetime) else
                         derniere.strftime('%d/%m/%Y') if derniere else None)
        activites.append({'libelle': libelle, 'nombre': nombre, 'date_affichee': date_affichee})
    nombre = CycleLunaire.query.filter_by(profil_id=profil.id).count() if profil else 0
    activites.append({'libelle': 'Cycles lunaires enregistrés', 'nombre': nombre})
    if _table_prete(MailEvenementAbonne):
        nombre, derniere = db.session.query(func.count(MailEvenementAbonne.id),
            func.max(MailEvenementAbonne.date_envoi)).filter(
            MailEvenementAbonne.utilisateur_id == utilisateur_id,
            MailEvenementAbonne.date_envoi.isnot(None),
        ).one()
        activites.append({'libelle': 'Mails événementiels envoyés', 'nombre': nombre,
            'date_affichee': utc(derniere).astimezone(PARIS).strftime('%d/%m/%Y') if derniere else None})
    return render_template('admin/fiche_client.html', compte=compte, abonnement=abonnement,
        droits=droits, profil_present=profil is not None, activites=activites,
        dernier_acces=max((utc(d) for d in (compte.derniere_visite_le, compte.derniere_connexion_le)
                          if d is not None), default=None), utc=utc, paris=PARIS)


@admin_beta_bp.route('/comptes/<int:utilisateur_id>/relancer-inscription', methods=['POST'])
def relancer_inscription(utilisateur_id):
    from utils.auth_espace import labo_local
    from utils.parcours_inscription import relancer
    try:
        resultat = relancer(utilisateur_id, manuel=True, apercu=labo_local())
        if isinstance(resultat, dict) and resultat.get('statut') == 'apercu_local':
            return render_template('admin/apercu_relance_inscription.html', lien=resultat['lien'])
        if resultat == 'envoyee':
            flash('L’unique relance de cette inscription a été envoyée.', 'success')
        elif resultat == 'incertain':
            flash('L’envoi n’est pas confirmé. Aucun renvoi automatique ne sera effectué.', 'error')
        else:
            flash('Aucun mail envoyé : l’inscription a changé ou n’est plus éligible.', 'error')
    except ValueError as erreur:
        db.session.rollback()
        flash(str(erreur), 'error')
    except Exception:
        db.session.rollback()
        flash('La relance n’est pas confirmée. Vérifie son état avant toute autre action.', 'error')
    return redirect(url_for('admin_beta.comptes'), code=303)


@admin_beta_bp.route('')
@admin_beta_bp.route('/')
def index():
    invitations_pretes = stockage_invitations_pret()
    invitations = InvitationOffreBeta.query.filter_by(offre=OFFRE_BETA).order_by(
        InvitationOffreBeta.email).all() if invitations_pretes else []
    paiements_prets = _table_prete(CommandeAbonnementEspace)
    commandes = CommandeAbonnementEspace.query.filter_by(offre=OFFRE_BETA).order_by(
        CommandeAbonnementEspace.date_creation.desc()).limit(100).all() if paiements_prets else []
    inscriptions_pretes = _table_prete(InscriptionMailsBeta)
    inscriptions = InscriptionMailsBeta.query.order_by(
        InscriptionMailsBeta.date_creation.desc()).all() if inscriptions_pretes else []
    ids = {c.utilisateur_id for c in commandes} | {i.utilisateur_id for i in inscriptions}
    utilisateurs = {u.id: u for u in UtilisateurEspace.query.filter(
        UtilisateurEspace.id.in_(ids)).all()} if ids else {}
    return render_template('admin/beta_testeurs.html', invitations=invitations,
        invitations_pretes=invitations_pretes, commandes=commandes, paiements_prets=paiements_prets,
        inscriptions=inscriptions, inscriptions_pretes=inscriptions_pretes, utilisateurs=utilisateurs,
        paiement_ouvert=configuration_paiement()['ouvert'], statuts_paiement=STATUTS_PAIEMENT,
        utc=utc, paris=PARIS)


@admin_beta_bp.route('/invitations', methods=['POST'])
def invitations():
    if not stockage_invitations_pret():
        abort(503)
    try:
        action = request.form.get('action')
        if action == 'retirer':
            invitation = db.session.get(InvitationOffreBeta, (request.form.get('email', '').strip().lower(), OFFRE_BETA))
            if invitation is None:
                abort(404)
            invitation.actif = False
            message = 'Adresse retirée. Un abonnement déjà payé est conservé.'
        elif action == 'ajouter':
            total = autoriser_adresses_beta(request.form.get('adresses', ''))
            message = f'{total} adresse(s) autorisée(s). Aucun compte créé ni message envoyé.'
        else:
            abort(400)
        db.session.commit()
        flash(message, 'success')
    except ValueError as erreur:
        db.session.rollback()
        flash(str(erreur), 'error')
    return redirect(url_for('admin_beta.index', _anchor='invitations'))


@admin_beta_bp.app_context_processor
def contexte_notifications_admin():
    if not administratrice_connectee():
        return {"nombre_notifications_admin": 0, "nombre_retours_beta_non_lus": 0}
    from utils.notifications_admin import compteurs_non_lus
    nombres = compteurs_non_lus(utilisateur_connecte().id)
    return {"nombre_notifications_admin": nombres["non_lues"],
            "nombre_retours_beta_non_lus": nombres["retours_beta"]}


@admin_beta_bp.route('/notifications')
def notifications():
    from utils.notifications_admin import lister, stockage_pret
    pret = stockage_pret()
    non_lues = request.args.get("filtre") == "non_lues"
    lignes, nombre, page, pages = [], 0, 1, 1
    if pret:
        lignes, nombre, page, pages = lister(utilisateur_connecte().id,
            page=request.args.get("page", 1, type=int) or 1, non_lues=non_lues)
    return render_template("admin/notifications.html", pret=pret, notifications=lignes,
        nombre=nombre, page=page, pages=pages, non_lues=non_lues,
        statuts_paiement=STATUTS_PAIEMENT, utc=utc, paris=PARIS)


@admin_beta_bp.route('/notifications/compteur')
def compteur_notifications():
    from utils.notifications_admin import compteurs_non_lus
    return jsonify(compteurs_non_lus(utilisateur_connecte().id))


@admin_beta_bp.route('/notifications/lire', methods=['POST'])
def lire_notification():
    from utils.notifications_admin import marquer_lues, stockage_pret
    if not stockage_pret():
        abort(503)
    marquer_lues(utilisateur_connecte().id, nature=request.form.get("nature", ""),
                 source_id=request.form.get("source_id", ""))
    return redirect(url_for("admin_beta.notifications"))


@admin_beta_bp.route('/notifications/tout-lire', methods=['POST'])
def lire_notifications():
    from utils.notifications_admin import marquer_lues, stockage_pret
    if not stockage_pret():
        abort(503)
    marquer_lues(utilisateur_connecte().id)
    return redirect(url_for("admin_beta.notifications"))
