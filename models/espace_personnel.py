"""Comptes, profil, journal, cycles et archives de l'espace personnel."""

from datetime import datetime, timezone

from sqlalchemy import Index, text, Boolean, CheckConstraint, Column, Date, DateTime, Float, Integer, LargeBinary, String, Text, Time, UniqueConstraint

from sqlalchemy.orm import column_property, deferred

from extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class UtilisateurEspace(db.Model):
    __tablename__ = "utilisateurs_espace"
    __table_args__ = (
        CheckConstraint("actif IN (0, 1)", name="ck_utilisateurs_espace_actif"),
    )

    id = Column(Integer, primary_key=True)
    prenom = Column(String(100), nullable=False)
    email = Column(String(255), nullable=True, unique=True)
    actif = Column(Integer, nullable=False, default=1)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    mot_de_passe_hash = Column(String(512), nullable=True)
    version_auth = Column(Integer, nullable=False, default=0, server_default="0")
    mot_de_passe_modifie_le = Column(DateTime(timezone=True), nullable=True)
    derniere_connexion_le = Column(DateTime(timezone=True), nullable=True)
    derniere_visite_le = Column(DateTime(timezone=True), nullable=True)
    autoriser_journal_mails = Column(Boolean, nullable=False, default=False, server_default="0")
    journal_mails_choix_le = Column(DateTime(timezone=True), nullable=True)
    avatar_personnage = Column(String(20), nullable=True)
    est_administratrice = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    __table_args__ = (CheckConstraint("actif IN (0, 1)", name="ck_utilisateurs_espace_actif"), Index("uq_espace_administratrice_unique", "est_administratrice", unique=True, sqlite_where=text("est_administratrice = TRUE"), postgresql_where=text("est_administratrice = TRUE")))


class SuiviInscriptionEspace(db.Model):
    """Parcours public inachevé ; aucune donnée de rapport ni jeton en clair."""
    __tablename__ = "suivis_inscriptions_espace"
    __table_args__ = (
        CheckConstraint("etat_initial IN ('attente','en_cours','envoye','incertain','historique_inconnu')", name="ck_inscription_envoi_initial"),
        CheckConstraint("etat_relance IN ('non_tentee','en_cours','envoyee','incertain')", name="ck_inscription_relance"),
    )
    utilisateur_id = Column(Integer, primary_key=True)
    email_reference = Column(String(255), nullable=False)
    demande_id = Column(String(32), nullable=False)
    date_demande = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    derniere_demande = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    suite = Column(String(500), nullable=False, default="/mon-espace/")
    etat_initial = Column(String(20), nullable=False, default="attente")
    initial_tente_le = Column(DateTime(timezone=True))
    initial_envoye_le = Column(DateTime(timezone=True))
    etat_relance = Column(String(20), nullable=False, default="non_tentee")
    relance_tentee_le = Column(DateTime(timezone=True))
    relance_envoyee_le = Column(DateTime(timezone=True))
    terminee_le = Column(DateTime(timezone=True))
    a_verifier = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    verification_raison = Column(String(40))


class PreferenceAccueil(db.Model):
    """Ordre et visibilité des blocs privés, propres à un seul compte."""
    __tablename__ = "preferences_accueil"
    __table_args__ = (CheckConstraint("revision >= 1", name="ck_preferences_accueil_revision"),)

    utilisateur_id = Column(Integer, primary_key=True)
    configuration = Column(Text, nullable=False)
    revision = Column(Integer, nullable=False, default=1)
    date_modification = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class TirageSemaine(db.Model):
    """Tirage collectif édité pour une semaine civile, à partir de son lundi."""

    __bind_key__ = getattr(PreferenceAccueil, "__bind_key__", None)
    __tablename__ = "tirages_semaine"

    lundi = Column(Date, primary_key=True)
    titre = Column(String(140), nullable=False)
    interpretation = Column(Text, nullable=False)
    question = Column(String(500), nullable=False)
    programme = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    revision = Column(Integer, nullable=False, default=1)
    photo_webp = deferred(Column(LargeBinary))
    a_une_photo = column_property(photo_webp.expression.is_not(None))

    __mapper_args__ = {"version_id_col": revision}


class AttenteEspaceAstral(db.Model):
    """Demande ponctuelle d'être prévenu de l'ouverture, sans compte ni achat."""
    __tablename__ = "attente_espace_astral"

    id = Column(String(36), primary_key=True)
    email = Column(String(255), nullable=False, unique=True)
    consentement_version = Column(String(80), nullable=False)
    date_inscription = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class LienConnexionEspace(db.Model):
    __tablename__ = "liens_connexion_espace"

    id = Column(Integer, primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    empreinte_jeton = Column(String(64), nullable=False, unique=True, index=True)
    expire_le = Column(DateTime(timezone=True), nullable=False, index=True)
    utilise_le = Column(DateTime(timezone=True), nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ProfilAstral(db.Model):
    """Profil privé, compatible avec la structure déjà utilisée dans le labo."""

    __tablename__ = "profil_astral"

    id = Column(Integer, primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, unique=True, index=True)
    prenom = Column(String(100), nullable=False)
    date_naissance = Column(Date, nullable=False)
    heure_naissance = Column(Time, nullable=False)
    ville_naissance = Column(String(200), nullable=False)
    fuseau_horaire = Column(String(100), nullable=False)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    ville_cycles = Column(String(200), nullable=True)
    fuseau_cycles = Column(String(100), nullable=True)
    latitude_cycles = Column(Float, nullable=True)
    longitude_cycles = Column(Float, nullable=True)
    theme_natal = Column(Text, nullable=True)
    date_calcul_theme = Column(DateTime(timezone=True), nullable=True)
    situation_foyer = Column(Text, nullable=True)
    situation_amour = Column(Text, nullable=True)
    situation_travail = Column(Text, nullable=True)
    situation_enfants = Column(Text, nullable=True)
    situation_sante = Column(Text, nullable=True)
    preoccupation_actuelle = Column(Text, nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False,
    )


class AbonnementEspace(db.Model):
    """Droits de test ou formule payante, séparés du compte gratuit."""

    __tablename__ = "abonnements_espace"

    id = Column(Integer, primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, unique=True, index=True)
    formule = Column(String(40), nullable=False, default="accompagnement_astral")
    statut = Column(String(30), nullable=False, default="inactif", index=True)
    date_debut = Column(DateTime(timezone=True), nullable=True)
    date_fin = Column(DateTime(timezone=True), nullable=True)
    source = Column(String(80), nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CycleLunaire(db.Model):
    """Cycle mensuel conservé pour les brouillons et leur historique."""

    __tablename__ = "cycles_lunaires"
    __table_args__ = (UniqueConstraint("profil_id", "cle_cycle", name="uq_cycle_lunaire_profil_cle"),)

    id = Column(Integer, primary_key=True)
    profil_id = Column(Integer, nullable=False, index=True)
    cycle_solaire_id = Column(Integer, nullable=True, index=True)
    cle_cycle = Column(String(40), nullable=False)
    debut_cycle_utc = Column(DateTime(timezone=True), nullable=False, index=True)
    fin_cycle_utc = Column(DateTime(timezone=True), nullable=False)
    ville = Column(String(200), nullable=False)
    fuseau_horaire = Column(String(100), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    theme_technique = Column(Text, nullable=False)
    interpretation = Column(Text, nullable=True)
    tokens_entree = Column(Integer, nullable=True)
    tokens_sortie = Column(Integer, nullable=True)
    statut = Column(String(30), nullable=False, default="a_generer")
    date_generation = Column(DateTime(timezone=True), nullable=True)
    date_envoi = Column(DateTime(timezone=True), nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class EmailCycleAbonnement(db.Model):
    """Brouillon de mail et trace d'envoi ; une ligne par cycle et type."""

    __tablename__ = "emails_cycles_abonnement"
    __table_args__ = (
        UniqueConstraint("profil_id", "cycle_lunaire_id", "type_email", name="uq_email_cycle_profil_cycle_type"),
    )

    id = Column(Integer, primary_key=True)
    profil_id = Column(Integer, nullable=False, index=True)
    cycle_lunaire_id = Column(Integer, nullable=True, index=True)
    type_email = Column(String(40), nullable=False, index=True)
    statut = Column(String(30), nullable=False, default="prepare")
    objet = Column(String(250), nullable=True)
    contenu_texte = Column(Text, nullable=True)
    contenu_html = Column(Text, nullable=True)
    declencheur_factuel = Column(Text, nullable=True)
    points_abordes = Column(Text, nullable=True)
    question_journal = Column(Text, nullable=True)
    date_generation = Column(DateTime(timezone=True), nullable=True)
    date_envoi = Column(DateTime(timezone=True), nullable=True, index=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    cle_creneau = Column(String(10), nullable=True)
    date_prevue = Column(DateTime(timezone=True), nullable=True)
    fin_periode = Column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("profil_id", "cycle_lunaire_id", "type_email", name="uq_email_cycle_profil_cycle_type"), UniqueConstraint("profil_id", "cle_creneau", name="uq_email_profil_creneau"))


class CycleSolaire(db.Model):
    """Révolution solaire active, utilisée comme cadre annuel des cycles."""

    __tablename__ = "cycles_solaires"
    __table_args__ = (
        UniqueConstraint(
            "profil_id",
            "cle_cycle",
            name="uq_cycle_solaire_profil_cle",
        ),
    )

    id = Column(Integer, primary_key=True)
    profil_id = Column(Integer, nullable=False, index=True)
    cle_cycle = Column(String(40), nullable=False)
    annee = Column(Integer, nullable=False, index=True)
    debut_cycle_utc = Column(DateTime(timezone=True), nullable=False, index=True)
    fin_cycle_utc = Column(DateTime(timezone=True), nullable=False)
    ville = Column(String(200), nullable=False)
    fuseau_horaire = Column(String(100), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    theme_technique = Column(Text, nullable=False)
    releve_technique = Column(Text, nullable=True)
    rapport_texte = Column(Text, nullable=True)
    rapport_html = Column(Text, nullable=True)
    statut = Column(String(30), nullable=False, default="a_generer")
    date_generation = Column(DateTime(timezone=True), nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )



class AnalysePersonnelle(db.Model):
    """Analyse disponible dans la bibliothèque de l’espace personnel."""

    __tablename__ = "analyses_personnelles"

    id = Column(Integer, primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    type_analyse = Column(String(80), nullable=False, index=True)
    titre = Column(String(160), nullable=False)
    statut = Column(String(30), nullable=False, default="terminee")
    chemin_resultat = Column(Text, nullable=True)
    date_generation = Column(DateTime(timezone=True), nullable=True)
    notes_personnelles = Column(Text, nullable=True)
    entree_journal_id = Column(Integer, nullable=True, index=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )

    cycle_solaire_id = Column(Integer, nullable=True, index=True)



class DroitAnalyseAchetee(db.Model):
    """Droit de générer un rapport ponctuel depuis l'espace personnel."""

    __tablename__ = "droits_analyses_achetees"
    __table_args__ = (
        UniqueConstraint("utilisateur_id", "type_analyse", name="uq_droit_analyse_utilisateur_type"),
    )

    id = Column(Integer, primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    type_analyse = Column(String(80), nullable=False, index=True)
    statut = Column(String(30), nullable=False, default="a_generer", index=True)
    reference_commande = Column(String(120), nullable=True, unique=True)
    analyse_id = Column(Integer, nullable=True, index=True)
    date_achat = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_generation = Column(DateTime(timezone=True), nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)



class CommandeAnalyseEspace(db.Model):
    """Commande PayPal liée à un compte de l’espace personnel."""

    __tablename__ = "commandes_analyses_espace"

    id = Column(String(36), primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    type_analyse = Column(String(80), nullable=False, index=True)
    product_key = Column(String(80), nullable=False)
    montant_centimes = Column(Integer, nullable=False)
    devise = Column(String(3), nullable=False, default="EUR")
    fournisseur = Column(String(20), nullable=False, default="paypal")
    fournisseur_commande_id = Column(String(255), nullable=True, unique=True, index=True)
    fournisseur_paiement_id = Column(String(255), nullable=True, unique=True)
    statut = Column(String(30), nullable=False, default="en_attente", index=True)
    sandbox = Column(Boolean, nullable=False, default=True)
    date_paiement = Column(DateTime(timezone=True), nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)



class SectionAnalyse(db.Model):
    """Chapitre structuré conservé avant la transformation d’une analyse en PDF."""

    __tablename__ = "sections_analyse"
    __table_args__ = (
        UniqueConstraint(
            "analyse_id",
            "cle_section",
            name="uq_section_analyse_cle",
        ),
    )

    id = Column(Integer, primary_key=True)
    analyse_id = Column(Integer, nullable=False, index=True)
    cle_section = Column(String(120), nullable=False)
    titre = Column(String(250), nullable=False)
    contenu = Column(Text, nullable=False)
    ordre = Column(Integer, nullable=False, default=0)
    source_format = Column(String(30), nullable=False, default="generation")
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )



class EnjeuPeriode(db.Model):
    """Grande tendance temporaire extraite d'un rapport de Transits."""

    __tablename__ = "enjeux_periode"
    __table_args__ = (
        UniqueConstraint(
            "analyse_id",
            "ordre",
            name="uq_enjeu_periode_analyse_ordre",
        ),
    )

    id = Column(Integer, primary_key=True)
    analyse_id = Column(Integer, nullable=False, index=True)
    contenu = Column(Text, nullable=False)
    references_astrologiques = Column(Text, nullable=True)
    ordre = Column(Integer, nullable=False)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)



class SuggestionMecanisme(db.Model):
    """Hypothèse proposée par l’IA avant sa validation dans le laboratoire."""

    __tablename__ = "suggestions_mecanisme"
    __table_args__ = (
        CheckConstraint(
            "statut IN ('proposee', 'acceptee', 'rejetee')",
            name="ck_suggestion_mecanisme_statut",
        ),
    )

    id = Column(Integer, primary_key=True)
    analyse_id = Column(Integer, nullable=False, index=True)
    section_id = Column(Integer, nullable=True, index=True)
    titre = Column(String(200), nullable=False)
    hypothese = Column(Text, nullable=False)
    manifestations_possibles = Column(Text, nullable=True)
    extrait_source = Column(Text, nullable=False)
    references_astrologiques = Column(Text, nullable=True)
    priorite = Column(Integer, nullable=False, default=0)
    statut = Column(String(20), nullable=False, default="proposee", index=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )



class MecanismeExploration(db.Model):
    """Hypothèse issue d’une analyse et travaillée consciemment par la personne."""

    __tablename__ = "mecanismes_exploration"

    id = Column(Integer, primary_key=True)
    analyse_id = Column(
        Integer,
        nullable=False,
        index=True,
    )
    titre = Column(String(200), nullable=False)
    extrait_source = Column(Text, nullable=True)
    hypothese = Column(Text, nullable=False)
    effets_possibles = Column(Text, nullable=True)
    ressenti = Column(String(40), nullable=False, default="a_observer")
    statut = Column(String(40), nullable=False, default="a_explorer")
    indices_pour = Column(Text, nullable=True)
    elements_contraires = Column(Text, nullable=True)
    situations_observees = Column(Text, nullable=True)
    piste_experimentation = Column(Text, nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )



class ObservationMecanisme(db.Model):
    """Épisode daté permettant de suivre un mécanisme dans la durée."""

    __tablename__ = "observations_mecanisme"

    id = Column(Integer, primary_key=True)
    mecanisme_id = Column(Integer, nullable=False, index=True)
    entree_journal_id = Column(Integer, nullable=True, index=True)
    date_observation = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    situation = Column(Text, nullable=False)
    reaction_automatique = Column(Text, nullable=True)
    indice_pour = Column(Text, nullable=True)
    element_contraire = Column(Text, nullable=True)
    reaction_testee = Column(Text, nullable=True)
    resultat_obtenu = Column(Text, nullable=True)
    notes_libres = Column(Text, nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )



class EntreeJournal(db.Model):
    """Observation personnelle reliée au contexte astrologique du moment."""

    __tablename__ = "entrees_journal"
    __table_args__ = (
        CheckConstraint(
            "niveau_energie IS NULL OR (niveau_energie >= 1 AND niveau_energie <= 10)",
            name="ck_entree_journal_niveau_energie",
        ),
    )

    id = Column(Integer, primary_key=True)

    utilisateur_id = Column(Integer, nullable=False, index=True)
    cycle_lunaire_id = Column(Integer, nullable=True, index=True)
    enjeu_periode_id = Column(Integer, nullable=True, index=True)

    date_observation = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    niveau_energie = Column(Integer, nullable=True)
    emotions = Column(String(500), nullable=True)
    situation = Column(Text, nullable=True)
    reaction_automatique = Column(Text, nullable=True)
    choix_conscient = Column(Text, nullable=True)
    notes_libres = Column(Text, nullable=True)

    # JSON conservé en texte pour rester compatible avec SQLite en DEV.
    transits_actifs = Column(Text, nullable=True)

    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )

    est_periode = Column(Boolean, nullable=False, default=False, server_default="0")
    date_fin_periode = Column(Date, nullable=True)


class FichierAnalyse(db.Model):
    """PDF privé conservé en base pour ne pas dépendre du disque Railway."""

    __tablename__ = "fichiers_analyses_espace"

    id = Column(Integer, primary_key=True)
    analyse_id = Column(Integer, nullable=False, unique=True, index=True)
    nom_fichier = Column(String(255), nullable=False)
    type_mime = Column(String(100), nullable=False, default="application/pdf")
    contenu = Column(LargeBinary, nullable=False)
    empreinte_sha256 = Column(String(64), nullable=False)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class LienMotDePasseEspace(db.Model):
    """Définition/récupération du mot de passe ; jamais de jeton en clair en base."""

    __tablename__ = "liens_mot_de_passe_espace"

    id = Column(Integer, primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    empreinte_jeton = Column(String(64), nullable=False, unique=True, index=True)
    version_auth = Column(Integer, nullable=False)
    expire_le = Column(DateTime(timezone=True), nullable=False, index=True)
    utilise_le = Column(DateTime(timezone=True), nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class LimiteAccesEspace(db.Model):
    """Compteurs partagés entre les processus, sans adresse IP/e-mail en clair."""

    __tablename__ = "limites_acces_espace"

    cle = Column(String(64), primary_key=True)
    debut_fenetre = Column(DateTime(timezone=True), nullable=False, index=True)
    nombre = Column(Integer, nullable=False)


class AnalyseLunaison(db.Model):
    """Lecture collective de Cécile, avec brouillon et publication distincts."""

    __tablename__ = "analyses_lunaisons"
    __table_args__ = (
        UniqueConstraint("type_lunaison", "date_utc", name="uq_analyse_lunaison"),
        CheckConstraint("type_lunaison IN ('nouvelle_lune', 'pleine_lune')",
                        name="ck_analyse_lunaison_type"),
    )

    id = Column(Integer, primary_key=True)
    type_lunaison = Column(String(20), nullable=False)
    date_utc = Column(String(10), nullable=False)
    instant_utc = Column(DateTime(timezone=True), nullable=False)
    titre = Column(String(200), nullable=False, default="")
    texte = Column(Text, nullable=False, default="")
    titre_valide = Column(String(200), nullable=True)
    texte_valide = Column(Text, nullable=True)
    validee_le = Column(DateTime(timezone=True), nullable=True)
    revision_validee = Column(Integer, nullable=False, default=0, server_default="0")
    revision = Column(Integer, nullable=False, default=0, server_default="0")
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReglageRappelsLunaisons(db.Model):
    """Préférences d’e-mail du compte administratrice."""
    __tablename__ = "reglage_rappels_lunaisons"
    __table_args__ = (CheckConstraint("id = 1", name="ck_reglage_rappel_unique"),)

    id = Column(Integer, primary_key=True)
    utilisateur_id = Column(Integer, nullable=False)
    actif = Column(Boolean, nullable=False, default=False)
    messages_prives_depuis = Column(DateTime(timezone=True))
    feedbacks_depuis = Column(DateTime(timezone=True))
    date_modification = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class RappelRedactionLunaison(db.Model):
    """Une seule remise au transport par lunaison ; aucune relance incertaine."""
    __tablename__ = "rappels_redaction_lunaisons"
    __table_args__ = (UniqueConstraint("type_lunaison", "date_utc", name="uq_rappel_redaction_lunaison"),)

    id = Column(String(36), primary_key=True)
    type_lunaison = Column(String(20), nullable=False)
    date_utc = Column(String(10), nullable=False)
    utilisateur_id = Column(Integer, nullable=False)
    destinataire = Column(String(255), nullable=False)
    statut = Column(String(30), nullable=False)
    date_prevue = Column(DateTime(timezone=True), nullable=False)
    date_tentative = Column(DateTime(timezone=True), nullable=False)
    date_envoi = Column(DateTime(timezone=True))
    identifiant_transport = Column(String(255))
    erreur = Column(Text)


class AlerteEmailAdmin(db.Model):
    """Historique des alertes envoyées à Cécile, sans texte des membres."""
    __tablename__ = "alertes_email_admin"
    __table_args__ = (
        CheckConstraint("nature IN ('message_prive', 'feedback')", name="ck_alerte_email_admin_nature"),
        CheckConstraint("statut IN ('envoi_en_cours', 'envoye', 'envoi_incertain', 'annule')",
                        name="ck_alerte_email_admin_statut"),
    )

    nature = Column(String(24), primary_key=True)
    source_id = Column(Integer, primary_key=True)
    administratrice_id = Column(Integer, nullable=False)
    statut = Column(String(30), nullable=False)
    date_tentative = Column(DateTime(timezone=True), nullable=False)
    date_envoi = Column(DateTime(timezone=True))
    identifiant_transport = Column(String(255))


class EnjeuAnnuel(db.Model):
    """Enjeu temporaire issu d'une version PDF de RS, retenu ou non pour les mails."""

    __tablename__ = "enjeux_annuels"
    __table_args__ = (UniqueConstraint("analyse_id", "ordre", name="uq_enjeu_annuel_analyse_ordre"),)

    id = Column(Integer, primary_key=True)
    analyse_id = Column(Integer, nullable=False, index=True)
    section_id = Column(Integer, nullable=False)
    ordre = Column(Integer, nullable=False)
    titre = Column(String(200), nullable=False)
    contenu = Column(Text, nullable=False)
    manifestations_possibles = Column(Text, nullable=True)
    extrait_source = Column(Text, nullable=False)
    references_astrologiques = Column(Text, nullable=True)
    retenu_email = Column(Boolean, nullable=False, default=False, server_default="0")
    source_validation = Column(String(30), nullable=False, default="extrait_verifie", server_default="extrait_verifie")
    execution_source = Column(String(40), nullable=True)
    numero_source = Column(Integer, nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class DecodageObservationMecanisme(db.Model):
    """Réponses personnelles aux six étapes, rattachées à un épisode daté."""

    __tablename__ = "decodages_observations_mecanisme"
    __table_args__ = (UniqueConstraint("observation_id", name="uq_decodage_observation"),)

    id = Column(Integer, primary_key=True)
    observation_id = Column(Integer, nullable=False)
    reponses = Column(Text, nullable=False, default="{}", server_default="{}")
    revision = Column(Integer, nullable=False, default=1, server_default="1")
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class LectureNouveaute(db.Model):
    """Repère personnel de consultation d'un contenu publié."""
    __tablename__ = "lectures_nouveautes"
    __table_args__ = (
        CheckConstraint("rubrique IN ('lunaisons', 'on_decortique')", name="ck_lecture_nouveaute_rubrique"),
    )
    utilisateur_id = Column(Integer, primary_key=True)
    rubrique = Column(String(24), primary_key=True)
    source_id = Column(String(80), primary_key=True)
    vue_le = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class ConversationPrivee(db.Model):
    """Un échange privé ouvert par Cécile pour un membre, sans salon collectif."""
    __tablename__ = "conversations_privees"
    __table_args__ = (
        CheckConstraint("membre_id <> administratrice_id", name="ck_conversation_privee_distincts"),
        CheckConstraint("dernier_lu_membre_id >= 0 AND dernier_lu_admin_id >= 0", name="ck_conversation_privee_lecture"),
    )
    id = Column(String(36), primary_key=True)
    membre_id = Column(Integer, nullable=False, unique=True)
    administratrice_id = Column(Integer, nullable=False, index=True)
    dernier_lu_membre_id = Column(Integer, nullable=False, default=0, server_default="0")
    dernier_lu_admin_id = Column(Integer, nullable=False, default=0, server_default="0")
    date_creation = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    date_dernier_message = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class MessagePrive(db.Model):
    """Texte accessible uniquement aux deux participants de la conversation."""
    __tablename__ = "messages_prives"
    __table_args__ = (
        UniqueConstraint("auteur_id", "nonce", name="uq_message_prive_envoi"),
        CheckConstraint("length(texte) BETWEEN 1 AND 5000", name="ck_message_prive_longueur"),
        Index("ix_message_prive_conversation_id", "conversation_id", "id"),
    )
    id = Column(Integer, primary_key=True)
    conversation_id = Column(String(36), nullable=False)
    auteur_id = Column(Integer, nullable=False)
    texte = Column(Text, nullable=False)
    nonce = Column(String(32), nullable=False)
    date_creation = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class CarteNataleMembre(db.Model):
    """Document privé déposé par l’administratrice ; aucune interprétation IA."""

    __tablename__ = "cartes_natales_membres"

    utilisateur_id = Column(Integer, primary_key=True)
    nom_fichier = Column(String(180), nullable=False)
    type_mime = Column(String(40), nullable=False)
    taille_octets = Column(Integer, nullable=False)
    contenu = deferred(Column(LargeBinary, nullable=False))
    ajoutee_par = Column(Integer, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class RetourBetaMembre(db.Model):
    """Remarque d’un testeur, consultable uniquement par l’administratrice."""

    __tablename__ = "retours_beta_membres"

    id = Column(Integer, primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    objet = Column(String(140), nullable=False)
    texte = Column(Text, nullable=False)
    page_concernee = Column(String(240), nullable=True)
    nonce = Column(String(32), nullable=False, unique=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class InvitationOffreBeta(db.Model):
    """Adresse autorisée à souscrire à une offre bêta ; aucun envoi d’invitation."""
    __tablename__ = "invitations_offre_beta"

    email = Column(String(255), primary_key=True)
    offre = Column(String(40), primary_key=True)
    actif = Column(Boolean, nullable=False, default=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CommandeAbonnementEspace(db.Model):
    """Paiement unique de la période de lancement ; aucun prélèvement récurrent."""
    __tablename__ = "commandes_abonnements_espace"
    __table_args__ = (UniqueConstraint("utilisateur_id", "offre", "sandbox", name="uq_commande_offre_compte_mode"),)

    id = Column(String(36), primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    offre = Column(String(40), nullable=False)
    montant_centimes = Column(Integer, nullable=False)
    devise = Column(String(3), nullable=False, default="EUR")
    sandbox = Column(Boolean, nullable=False)
    statut = Column(String(40), nullable=False)
    fournisseur = Column(String(20), nullable=False, default="paypal", server_default="paypal")
    tentative_paiement_id = Column(String(36))
    fournisseur_commande_id = Column(String(255), unique=True)
    fournisseur_paiement_id = Column(String(255), unique=True)
    cgv_version = Column(String(40), nullable=False)
    cgv_acceptees_le = Column(DateTime(timezone=True), nullable=False)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_paiement = Column(DateTime(timezone=True))
    date_activation = Column(DateTime(timezone=True))
    erreur = Column(Text)


class RevolutionSolairePackBeta(db.Model):
    """Un rapport RS acquis avec le pack, généré sur demande explicite du membre."""
    __tablename__ = "revolutions_solaires_pack_beta"

    commande_id = Column(String(36), primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    statut = Column(String(30), nullable=False, default="a_preparer")
    preparation_json = Column(Text)
    identifiant_generation = Column(String(120))
    analyse_id = Column(Integer)
    erreur = Column(Text)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_generation = Column(DateTime(timezone=True))


class SouscriptionBoussole(db.Model):
    """Contrat mensuel du compte ; seul un mois payé ouvre les droits."""
    __tablename__ = "souscriptions_boussole"
    id = Column(String(36), primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, unique=True)
    tentative = Column(String(36), nullable=False)
    email_destinataire = Column(String(255), nullable=False)
    formule = Column(String(40), nullable=False, default="boussole_lunaire", server_default="boussole_lunaire")
    montant_centimes = Column(Integer, nullable=False, default=499, server_default="499")
    reference_tarif = Column(String(255))
    tarif_lancement = Column(Boolean, nullable=False, default=False, server_default=text("FALSE"))
    prix_garanti_jusquau = Column(DateTime(timezone=True))
    fournisseur = Column(String(20), nullable=False, default="stripe", server_default="stripe")
    abonnement_paypal = Column(String(80), unique=True)
    approbation_paypal = Column(Text)
    etat_paypal = Column(String(40))
    session_stripe = Column(String(255), unique=True)
    client_stripe = Column(String(255))
    abonnement_stripe = Column(String(255), unique=True)
    statut = Column(String(40), nullable=False, default="preparation")
    annulation_fin_periode = Column(Boolean, nullable=False, default=False)
    debut_paye = Column(DateTime(timezone=True))
    fin_payee = Column(DateTime(timezone=True))
    profil_id = Column(Integer)
    signature_profil = Column(String(64))
    date_planification = Column(DateTime(timezone=True))
    cgv_version = Column(String(80), nullable=False)
    conditions_acceptees_le = Column(DateTime(timezone=True), nullable=False)
    date_creation = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    date_modification = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class TentativePayPalQuittee(db.Model):
    """Autorisation non approuvée quittée ; référence gardée pour les webhooks."""
    __tablename__ = "tentatives_paypal_quittees"
    reference = Column(String(80), primary_key=True)
    souscription_id = Column(String(36), nullable=False, index=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    tentative = Column(String(36), nullable=False)
    plan_paypal = Column(String(80), nullable=False)
    date_creation = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class FactureBoussole(db.Model):
    """Reçu mensuel vérifié Stripe ou PayPal, dédupliqué par référence fournisseur."""
    __tablename__ = "factures_boussole"
    __table_args__ = (CheckConstraint("montant_centimes > 0", name="ck_facture_mensuelle_montant"),)
    id = Column(String(255), primary_key=True)
    souscription_id = Column(String(36), nullable=False, index=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    formule = Column(String(40), nullable=False, default="boussole_lunaire", server_default="boussole_lunaire")
    debut = Column(DateTime(timezone=True), nullable=False)
    fin = Column(DateTime(timezone=True), nullable=False)
    montant_centimes = Column(Integer, nullable=False)
    payee_le = Column(DateTime(timezone=True), nullable=False)
    confirmation_texte = Column(Text)
    confirmation_email = Column(String(255))
    confirmation_statut = Column(String(30))


class InscriptionMailsBeta(db.Model):
    """Adhésion explicite au calendrier bêta, indépendante des anciens brouillons."""
    __tablename__ = "inscriptions_mails_beta"

    utilisateur_id = Column(Integer, primary_key=True)
    profil_id = Column(Integer, nullable=False)
    actif = Column(Boolean, nullable=False, default=True)
    email_destinataire = Column(String(255), nullable=False)
    signature_profil = Column(String(64), nullable=False)
    debut = Column(DateTime(timezone=True), nullable=False)
    fin = Column(DateTime(timezone=True), nullable=False)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_planification = Column(DateTime(timezone=True), nullable=True)


class MailEvenementAbonne(db.Model):
    """Une seule tentative IA/envoi par abonné et événement, avec résultat durable."""
    __tablename__ = "mails_evenements_abonnes"
    __table_args__ = (UniqueConstraint("utilisateur_id", "nature", "cle_evenement", name="uq_mail_abonne_evenement"),)

    id = Column(String(36), primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    profil_id = Column(Integer, nullable=False)
    nature = Column(String(20), nullable=False)
    cle_evenement = Column(String(80), nullable=False)
    instant_evenement = Column(DateTime(timezone=True), nullable=False)
    date_prevue = Column(DateTime(timezone=True), nullable=False, index=True)
    expire_le = Column(DateTime(timezone=True), nullable=False)
    signature_profil = Column(String(64), nullable=False)
    statut = Column(String(40), nullable=False, default="planifie", index=True)
    dossier_json = Column(Text, nullable=True)
    prompt = Column(Text, nullable=True)
    parametres_json = Column(Text, nullable=True)
    reponse_brute = Column(Text, nullable=True)
    usage_json = Column(Text, nullable=True)
    choix_journal_json = Column(Text, nullable=True)
    source_lunaison_json = Column(Text, nullable=True)
    reference_transport = Column(String(255), nullable=True)
    objet = Column(String(250), nullable=True)
    contenu_texte = Column(Text, nullable=True)
    contenu_html = Column(Text, nullable=True)
    erreur = Column(Text, nullable=True)
    date_generation = Column(DateTime(timezone=True), nullable=True)
    date_envoi = Column(DateTime(timezone=True), nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class EtatJournalQuotidien(db.Model):
    """Un ressenti facultatif par compte et date, sans créer d'entrée de journal."""
    __tablename__ = "etats_journal_quotidiens"
    __table_args__ = (
        CheckConstraint("niveau BETWEEN 1 AND 6", name="ck_etat_journal_niveau"),
        CheckConstraint("commentaire IS NULL OR length(commentaire) <= 500", name="ck_etat_journal_commentaire"),
    )
    utilisateur_id = Column(Integer, primary_key=True)
    date_locale = Column(Date, primary_key=True)
    fuseau = Column(String(100), nullable=False)
    niveau = Column(Integer, nullable=False)
    commentaire = Column(String(500))
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class MeteoJour(db.Model):
    """Une seule préparation par membre et date locale, même après un échec."""
    __tablename__ = "meteos_jour"
    __table_args__ = (
        UniqueConstraint("utilisateur_id", "date_locale", name="uq_meteo_compte_jour"),
        CheckConstraint("statut IN ('en_cours', 'generee', 'echec', 'indisponible')", name="ck_meteo_jour_statut"),
    )
    id = Column(String(36), primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    profil_id = Column(Integer, nullable=False)
    date_locale = Column(Date, nullable=False)
    fuseau = Column(String(100), nullable=False)
    signature_profil = Column(String(64), nullable=False)
    version_moteur = Column(String(60), nullable=False)
    statut = Column(String(20), nullable=False)
    texte = Column(Text)
    dossier_json = Column(Text)
    prompt = Column(Text)
    parametres_json = Column(Text)
    reponse_brute = Column(Text)
    usage_json = Column(Text)
    controle_json = Column(Text)
    journal_execution = Column(Text)
    erreur = Column(Text)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_generation = Column(DateTime(timezone=True))


class RessourceCommunaute(db.Model):
    """Lien Drive publié par Cécile ; le document reste hébergé chez Google."""
    __tablename__ = "ressources_communaute"
    id = Column(String(36), primary_key=True)
    groupe = Column(String(40), nullable=False, index=True)
    auteur_id = Column(Integer, nullable=False)
    titre = Column(String(140), nullable=False)
    description = Column(Text, nullable=False)
    url_drive = Column(String(1000), nullable=False)
    publiee = Column(Boolean, nullable=False, default=False, index=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class MotAccueil(db.Model):
    """Mot éditorial de Cécile, avec une visibilité distincte sur l’accueil."""
    __tablename__ = "mots_accueil"
    id = Column(String(36), primary_key=True)
    auteur_id = Column(Integer, nullable=False)
    titre = Column(String(140), nullable=False)
    texte = Column(Text, nullable=False)
    url_lien = Column(String(1000))
    libelle_lien = Column(String(100))
    publie = Column(Boolean, nullable=False, default=False, index=True)
    masque_accueil = Column(Boolean, nullable=False, server_default=text("false"))
    date_publication = Column(DateTime(timezone=True), index=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_modification = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ReponseMotAccueil(db.Model):
    """Réponses publiques des abonnés à un mot précis, conservées avec ses archives."""
    __tablename__ = "reponses_mots_accueil"
    __table_args__ = (
        UniqueConstraint("utilisateur_id", "nonce", name="uq_reponse_mot_envoi"),
        CheckConstraint("length(texte) BETWEEN 1 AND 2000", name="ck_reponse_mot_longueur"),
        Index("ix_reponse_mot_fil", "mot_id", "id"),
    )
    id = Column(Integer, primary_key=True)
    mot_id = Column(String(36), nullable=False)
    utilisateur_id = Column(Integer, nullable=False)
    texte = Column(Text, nullable=False)
    nonce = Column(String(32), nullable=False)
    retire = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    date_creation = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    date_retrait = Column(DateTime(timezone=True))
    retire_par = Column(Integer)


class CarteNatalePartagee(db.Model):
    """Version raster vérifiée pour le partage ; le document original reste privé."""
    __tablename__ = "cartes_natales_partagees"
    utilisateur_id = Column(Integer, primary_key=True)
    source_reference = Column(String(64), nullable=False)
    recette = Column(Text, nullable=False)
    empreinte = Column(String(64), nullable=False)
    contenu = deferred(Column(LargeBinary, nullable=False))
    taille_octets = Column(Integer, nullable=False)
    largeur = Column(Integer, nullable=False)
    hauteur = Column(Integer, nullable=False)
    approuvee_le = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    @property
    def type_mime(self):
        return "image/webp"


class ProfilMembrePartage(db.Model):
    """Choix explicites de visibilité, indépendants du profil astral privé."""
    __tablename__ = "profils_membres_partages"
    utilisateur_id = Column(Integer, primary_key=True)
    identifiant = Column(String(36), nullable=False, unique=True)
    visible = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    ville = Column(String(100), nullable=False, default="", server_default="")
    afficher_ville = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    partager_ville_rl = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    ville_rl_reference = Column(String(200))
    presentation = Column(Text, nullable=False, default="", server_default="")
    partager_carte = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    carte_reference = Column(String(64))
    accepter_messages = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    date_modification = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class ConversationEntreMembres(db.Model):
    """Un fil pour une paire ordonnée ; aucun accès administrateur implicite."""
    __tablename__ = "conversations_entre_membres"
    __table_args__ = (
        UniqueConstraint("membre_un_id", "membre_deux_id", name="uq_conversation_membres_paire"),
        CheckConstraint("membre_un_id < membre_deux_id", name="ck_conversation_membres_distincts"),
        CheckConstraint("lu_un_id >= 0 AND lu_deux_id >= 0", name="ck_conversation_membres_lecture"),
    )
    id = Column(String(36), primary_key=True)
    membre_un_id = Column(Integer, nullable=False, index=True)
    membre_deux_id = Column(Integer, nullable=False, index=True)
    lu_un_id = Column(Integer, nullable=False, default=0, server_default="0")
    lu_deux_id = Column(Integer, nullable=False, default=0, server_default="0")
    date_creation = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    date_dernier_message = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class MessageEntreMembres(db.Model):
    __tablename__ = "messages_entre_membres"
    __table_args__ = (
        UniqueConstraint("auteur_id", "nonce", name="uq_message_membres_envoi"),
        CheckConstraint("length(texte) BETWEEN 1 AND 5000", name="ck_message_membres_longueur"),
        Index("ix_message_membres_conversation", "conversation_id", "id"),
    )
    id = Column(Integer, primary_key=True)
    conversation_id = Column(String(36), nullable=False)
    auteur_id = Column(Integer, nullable=False)
    texte = Column(Text, nullable=False)
    nonce = Column(String(32), nullable=False)
    date_creation = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class ProfilCommunaute(db.Model):
    __tablename__ = "profils_communaute"
    utilisateur_id = Column(Integer, primary_key=True)
    pseudo = Column(String(32), nullable=False)
    pseudo_cle = Column(String(64), nullable=False, unique=True)
    avatar = Column(String(20))
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PublicationCommunaute(db.Model):
    __tablename__ = "publications_communaute"
    id = Column(Integer, primary_key=True)
    groupe = Column(String(40), nullable=False, index=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    titre = Column(String(140), nullable=False)
    texte = Column(Text, nullable=False)
    entree_journal_id = Column(Integer)
    nonce = Column(String(32), nullable=False, unique=True)
    retiree = Column(Boolean, nullable=False, default=False)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    date_modification = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CommentaireCommunaute(db.Model):
    __tablename__ = "commentaires_communaute"
    id = Column(Integer, primary_key=True)
    publication_id = Column(Integer, nullable=False, index=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    texte = Column(Text, nullable=False)
    nonce = Column(String(32), nullable=False, unique=True)
    retire = Column(Boolean, nullable=False, default=False)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class MessageSalonCommunaute(db.Model):
    __tablename__ = "messages_salon_communaute"
    id = Column(Integer, primary_key=True)
    groupe = Column(String(40), nullable=False, index=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    texte = Column(Text, nullable=False)
    nonce = Column(String(32), nullable=False, unique=True)
    retire = Column(Boolean, nullable=False, default=False)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class ReactionCommunaute(db.Model):
    """Une réaction par membre et par commentaire ou message du groupe."""
    __tablename__ = "reactions_communaute"
    __table_args__ = (
        UniqueConstraint("nature", "contenu_id", "utilisateur_id", name="uq_reaction_communaute_membre"),
        CheckConstraint("nature IN ('commentaire', 'message')", name="ck_reaction_communaute_nature"),
        CheckConstraint("reaction IN ('like', 'coeur', 'rire', 'etoiles')", name="ck_reaction_communaute_choix"),
    )
    id = Column(Integer, primary_key=True)
    nature = Column(String(20), nullable=False)
    contenu_id = Column(Integer, nullable=False)
    utilisateur_id = Column(Integer, nullable=False)
    reaction = Column(String(20), nullable=False)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class SignalementCommunaute(db.Model):
    """Signalement privé, avec copie du seul contenu déjà partagé dans le groupe."""
    __tablename__ = "signalements_communaute"
    __table_args__ = (
        UniqueConstraint("signale_par", "nature", "contenu_id", "empreinte_contenu",
                         name="uq_signalement_communaute_version"),
        CheckConstraint("nature IN ('publication', 'commentaire', 'message')",
                        name="ck_signalement_communaute_nature"),
    )
    id = Column(Integer, primary_key=True)
    groupe = Column(String(40), nullable=False, index=True)
    signale_par = Column(Integer, nullable=False, index=True)
    auteur_id = Column(Integer, nullable=False)
    nature = Column(String(20), nullable=False)
    contenu_id = Column(Integer, nullable=False)
    empreinte_contenu = Column(String(64), nullable=False)
    titre_copie = Column(String(160), nullable=False)
    texte_copie = Column(Text, nullable=False)
    motif = Column(String(40), nullable=False)
    precision = Column(Text, nullable=True)
    traite = Column(Boolean, nullable=False, default=False, index=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    traite_le = Column(DateTime(timezone=True), nullable=True)
    traite_par = Column(Integer, nullable=True)


class HoroscopeLunaison(db.Model):
    """Douze lectures par signe, publiées séparément des mails payants."""
    __tablename__ = "horoscopes_lunaisons"
    __table_args__ = (
        UniqueConstraint("nature", "date_utc", name="uq_horoscope_lunaison"),
        CheckConstraint("nature IN ('nouvelle_lune', 'pleine_lune')", name="ck_horoscope_lunaison_nature"),
    )
    id = Column(Integer, primary_key=True)
    nature = Column(String(20), nullable=False)
    date_utc = Column(String(10), nullable=False)
    textes = Column(Text, nullable=False, default="{}")
    textes_publies = Column(Text)
    publie_le = Column(DateTime(timezone=True))
    revision = Column(Integer, nullable=False, default=0, server_default="0")
    auteur_id = Column(Integer, nullable=False)
    date_modification = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class ReponseHoroscopeLunaison(db.Model):
    """Discussion d’une lunaison, visible aux membres connectés, gratuits compris."""
    __tablename__ = "reponses_horoscopes_lunaisons"
    __table_args__ = (
        UniqueConstraint("utilisateur_id", "nonce", name="uq_reponse_horoscope_envoi"),
        CheckConstraint("length(texte) BETWEEN 1 AND 2000", name="ck_reponse_horoscope_longueur"),
        Index("ix_reponse_horoscope_fil", "horoscope_id", "id"),
    )
    id = Column(Integer, primary_key=True)
    horoscope_id = Column(Integer, nullable=False)
    utilisateur_id = Column(Integer, nullable=False)
    texte = Column(Text, nullable=False)
    nonce = Column(String(32), nullable=False)
    retire = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    date_creation = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    date_retrait = Column(DateTime(timezone=True))
    retire_par = Column(Integer)



class CarteLunaison(db.Model):
    """Image collective immuable ; les anciennes publications restent lisibles."""

    __tablename__ = "cartes_lunaisons"
    __table_args__ = (
        CheckConstraint("type_lunaison IN ('nouvelle_lune', 'pleine_lune')",
                        name="ck_carte_lunaison_type"),
        Index("uq_carte_lunaison_brouillon", "type_lunaison", "date_utc", unique=True,
              sqlite_where=text("brouillon_actif = TRUE"),
              postgresql_where=text("brouillon_actif = TRUE")),
        Index("uq_carte_lunaison_validee", "type_lunaison", "date_utc", unique=True,
              sqlite_where=text("version_validee = TRUE"),
              postgresql_where=text("version_validee = TRUE")),
    )

    id = Column(String(64), primary_key=True)
    type_lunaison = Column(String(20), nullable=False)
    date_utc = Column(String(10), nullable=False)
    contenu = deferred(Column(LargeBinary, nullable=False))
    largeur = Column(Integer, nullable=False)
    hauteur = Column(Integer, nullable=False)
    brouillon_actif = Column(Boolean, nullable=False, default=True)
    version_validee = Column(Boolean, nullable=False, default=False)
    publiee_le = Column(DateTime(timezone=True), nullable=True)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class BilanJournal30Jours(db.Model):
    """Une période privée de suivi ; sa consultation ne régénère jamais le bilan."""
    __tablename__ = "bilans_journal_30_jours"
    __table_args__ = (
        UniqueConstraint("utilisateur_id", "debut", "fin", name="uq_bilan_journal_periode"),
        CheckConstraint("statut IN ('prepare', 'sans_notes', 'en_cours', 'genere', 'echec')", name="ck_bilan_journal_statut"),
        CheckConstraint("fin > debut", name="ck_bilan_journal_dates"),
    )
    id = Column(String(36), primary_key=True)
    utilisateur_id = Column(Integer, nullable=False, index=True)
    debut = Column(Date, nullable=False)
    fin = Column(Date, nullable=False)  # Borne exclusive, selon le fuseau du suivi.
    fuseau = Column(String(100), nullable=False)
    statut = Column(String(30), nullable=False, default="prepare")
    dossier_json = Column(Text, nullable=False)
    prompt = Column(Text, nullable=False)
    parametres_json = Column(Text)
    reponse_brute = Column(Text)
    texte = Column(Text)
    memoire_suivi = Column(Text)
    precedent_id = Column(String(36))
    usage_json = Column(Text)
    erreur = Column(Text)
    date_creation = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    date_generation = Column(DateTime(timezone=True))


class NotificationAdminLue(db.Model):
    """État de lecture privé, sans modifier les comptes ou leurs paiements."""
    __tablename__ = "notifications_admin_lues"
    __table_args__ = (
        CheckConstraint(
            "nature IN ('compte_cree', 'paiement_confirme', 'feedback_recu', 'mail_bloque', 'anniversaire_membre')",
            name="ck_notification_admin_nature",
        ),
    )
    administratrice_id = Column(Integer, primary_key=True)
    nature = Column(String(24), primary_key=True)
    source_id = Column(String(100), primary_key=True)
    lue_le = Column(DateTime(timezone=True), nullable=False, default=utcnow)
