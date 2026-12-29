"""Point d'entrée Railway : ajoute l'espace personnel à l'application existante."""

from main import app

try:
    from routes.espace_personnel import espace_personnel_bp

    app.register_blueprint(espace_personnel_bp)
    from routes.admin_lunaisons import admin_lunaisons_bp
    app.register_blueprint(admin_lunaisons_bp)
    from routes.lunaisons import lunaisons_bp
    app.register_blueprint(lunaisons_bp)
    from routes.nouveautes import nouveautes_bp
    app.register_blueprint(nouveautes_bp)
    from routes.abonnement_client import abonnement_client_bp
    app.register_blueprint(abonnement_client_bp)
    from routes.communaute import communaute_bp
    app.register_blueprint(communaute_bp)
    from routes.outils_membres import outils_membres_bp
    app.register_blueprint(outils_membres_bp)
    from routes.messagerie import messagerie_bp
    app.register_blueprint(messagerie_bp)
    from routes.profils_membres import profils_membres_bp
    app.register_blueprint(profils_membres_bp)
    from routes.etats_journal import etats_journal_bp
    app.register_blueprint(etats_journal_bp)
    from routes.journal_transits import journal_transits_bp
    app.register_blueprint(journal_transits_bp)
    from routes.reponses_mot import reponses_mot_bp
    app.register_blueprint(reponses_mot_bp)
    from routes.boussole import boussole_bp
    app.register_blueprint(boussole_bp)
    from routes.archives_meteo import archives_meteo_bp
    app.register_blueprint(archives_meteo_bp)
    from routes.admin_essais_mails import admin_essais_mails_bp
    app.register_blueprint(admin_essais_mails_bp)
    from routes.admin_envois_automatiques import admin_envois_automatiques_bp
    app.register_blueprint(admin_envois_automatiques_bp)
    from routes.admin_beta import admin_beta_bp
    app.register_blueprint(admin_beta_bp)
except Exception:
    app.logger.exception("Espace personnel indisponible ; application principale conservée")

from services.mails_evenements_worker import demarrer_mails_evenements
demarrer_mails_evenements(app)

from services.rappels_lunaisons_worker import demarrer_rappels_lunaisons
demarrer_rappels_lunaisons(app)

from services.bilans_journal_worker import demarrer_bilans_journal
demarrer_bilans_journal(app)

from services.revolution_solaire_worker import demarrer_relances_rs
demarrer_relances_rs(app)

from services.instagram_bd_worker import start_instagram_bd
start_instagram_bd(app)

from services.inscriptions_worker import demarrer_inscriptions
demarrer_inscriptions(app)
