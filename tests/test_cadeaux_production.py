"""À lancer par Cécile : SQLite, paiements et moteurs factices, aucun réseau."""
import importlib.util
from pathlib import Path
import sys
import types
import uuid

import pytest
from flask import Blueprint, Flask

from config.cadeaux import CONTENUS_CADEAUX, catalogue
from config.products import PRODUCTS
from extensions import db
from models.analysis_orders import AnalysisJob, AnalysisOrder
from models.cadeaux import BonCadeau
from services.cadeaux import code_du_bon, empreinte

RACINE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('cadeaux_prod_test', RACINE / 'routes/cadeaux.py')
controleur = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controleur)


@pytest.fixture
def app(tmp_path, monkeypatch):
    import requests
    def interdit(*args, **kwargs):
        raise AssertionError('Aucun réseau autorisé dans ces tests.')
    monkeypatch.setattr(requests, 'get', interdit)
    monkeypatch.setattr(requests, 'post', interdit)
    application = Flask(__name__, template_folder=str(RACINE / 'templates'), static_folder=str(RACINE / 'static'))
    application.config.update(TESTING=True, SECRET_KEY='session-factice', SQLALCHEMY_DATABASE_URI='sqlite://',
        CADEAUX_SECRET='secret-factice-tests-uniquement-0000000000', CADEAUX_MODE='test',
        CADEAUX_VENTE_ENABLED=True, CADEAUX_GENERATION_ENABLED=True, CADEAUX_EMAILS_ENABLED=False,
        CADEAUX_STRIPE_SECRET_TEST='sk_test_factice', CADEAUX_STRIPE_WEBHOOK_TEST='whsec_factice')
    principal = Blueprint('main', __name__)
    principal.add_url_rule('/', 'index', lambda: 'formulaire')
    application.register_blueprint(principal)
    application.register_blueprint(controleur.cadeaux_bp)
    db.init_app(application)
    with application.app_context():
        db.create_all()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


def client(app):
    c = app.test_client()
    with c.session_transaction() as seance:
        seance['csrf_cadeau'] = 'csrf-factice'
    return c


def bon_paye(app, produit):
    with app.app_context():
        bon = BonCadeau(id=str(uuid.uuid4()), produit=produit, libelle=PRODUCTS[produit]['label'],
            montant=PRODUCTS[produit]['price_cents'], produits=list(CONTENUS_CADEAUX[produit]),
            email_acheteur='acheteur@example.invalid', mode='test', etat='paid')
        code = code_du_bon(bon)
        bon.code_hash = empreinte(code)
        db.session.add(bon)
        db.session.commit()
        return bon.id, code


def utiliser(c, code, produit, verifier=True):
    if verifier:
        verification = c.post('/bons-cadeaux/verifier', data={'csrf_token': 'csrf-factice', 'code': code})
        assert verification.status_code == 303
    return c.post('/bons-cadeaux/utiliser', data=dict(csrf_token='csrf-factice', product_key=produit,
        consentement='on', nom='Test', email='beneficiaire@example.invalid', gender='female',
        date_naissance='1990-01-02', heure_naissance='12:30', lieu_naissance='Paris, France',
        lat='48.85', lon='2.35', tzid='Europe/Paris'))


def test_catalogue_exclut_ciel_en_mouvement_et_pack_rs(app):
    with app.app_context():
        cles = {p['key'] for p in catalogue()}
    assert cles == set(CONTENUS_CADEAUX)
    assert not cles & {'flash_transits', 'revolution_solaire', 'pack_rs_forces_defis', 'clarification_questions'}


@pytest.mark.parametrize('produit', list(CONTENUS_CADEAUX))
def test_bon_et_pack_creent_exactement_leurs_taches(app, monkeypatch, produit):
    departs = []
    monkeypatch.setattr(controleur, 'generer', lambda bon: departs.append(bon.id))
    identifiant, code = bon_paye(app, produit)
    c = client(app)
    assert utiliser(c, code, produit).status_code == 303
    with app.app_context():
        bon = db.session.get(BonCadeau, identifiant)
        commande = db.session.get(AnalysisOrder, bon.commande_id)
        assert commande.provider == 'gift' and commande.status == 'paid'
        assert commande.products == list(CONTENUS_CADEAUX[produit])
        assert commande.amount_cents == bon.montant
        taches = AnalysisJob.query.filter_by(order_id=commande.id).all()
        assert {t.product for t in taches} == set(commande.products) | {'__delivery', '__clarification'}
    assert departs == [identifiant]


def test_deux_beneficiaires_et_rejeu_ne_creent_pas_deux_commandes(app, monkeypatch):
    departs = []
    monkeypatch.setattr(controleur, 'generer', lambda bon: departs.append(bon.id))
    identifiant, code = bon_paye(app, 'pack_integral')
    a, b = client(app), client(app)
    assert b.post('/bons-cadeaux/verifier', data={'csrf_token': 'csrf-factice', 'code': code}).status_code == 303
    assert utiliser(a, code, 'pack_integral').status_code == 303
    assert utiliser(b, code, 'pack_integral', verifier=False).status_code == 409
    assert utiliser(a, code, 'pack_integral', verifier=False).status_code == 303
    with app.app_context():
        assert AnalysisOrder.query.count() == 1
    assert departs == [identifiant]


def test_affichage_ne_lance_rien_et_csrf_obligatoire(app, monkeypatch):
    monkeypatch.setattr(controleur, 'generer', lambda bon: pytest.fail('Aucune génération au GET'))
    c = client(app)
    assert c.get('/bons-cadeaux/').status_code == 200
    assert c.post('/bons-cadeaux/acheter', data={'produit': 'pack_integral'}).status_code == 400
    assert c.get('/bons-cadeaux/telecharger').status_code == 404


def test_tarif_serveur_ne_depends_pas_du_prix_du_navigateur(app, monkeypatch):
    monkeypatch.setattr(controleur, 'creer_session', lambda bon: 'https://example.invalid/paiement')
    monkeypatch.setitem(PRODUCTS, 'point_astral_famille', {**PRODUCTS['point_astral_famille'], 'price_cents': 3700})
    c = client(app)
    c.get('/bons-cadeaux/')
    with c.session_transaction() as seance:
        achat_id = seance['cadeau_achat']
    reponse = c.post('/bons-cadeaux/acheter', data=dict(csrf_token='csrf-factice', cgv='on',
        achat_id=achat_id, produit='point_astral_famille', email='achat@example.invalid', montant='1'))
    assert reponse.status_code == 303
    with app.app_context():
        assert db.session.get(BonCadeau, achat_id).montant == 3700


def test_remboursement_suspend_bon_et_commande(app, monkeypatch):
    import stripe
    monkeypatch.setattr(controleur, 'generer', lambda bon: None)
    identifiant, code = bon_paye(app, 'pack_origines')
    c = client(app)
    utiliser(c, code, 'pack_origines')
    with app.app_context():
        bon = db.session.get(BonCadeau, identifiant)
        bon.stripe_payment = 'pi_factice'
        commande_id = bon.commande_id
        db.session.commit()
    monkeypatch.setattr(stripe.Webhook, 'construct_event', lambda *args: {
        'livemode': False, 'type': 'charge.refunded', 'data': {'object': {'payment_intent': 'pi_factice'}}})
    assert c.post('/bons-cadeaux/stripe-webhook', data=b'{}').status_code == 200
    with app.app_context():
        assert db.session.get(BonCadeau, identifiant).etat == 'revoked'
        assert db.session.get(AnalysisOrder, commande_id).status == 'revoked'
    assert c.get('/bons-cadeaux/telecharger').status_code == 404


@pytest.mark.parametrize('echec', [False, True])
def test_pack_archive_chaque_rapport_et_ne_relance_pas_un_echec(app, monkeypatch, echec):
    from services import cadeaux_commandes as adaptateur
    from services.analysis_orders import run_job
    monkeypatch.setattr(controleur, 'generer', lambda bon: None)
    identifiant, code = bon_paye(app, 'pack_origines')
    c = client(app)
    utiliser(c, code, 'pack_origines')
    appels = []
    def moteur(produit, pending):
        def fabriquer(infos):
            appels.append(produit)
            if echec and produit == 'analyse_karmique':
                raise ValueError('Échec factice, sans appel IA')
            return {'product_id': produit, 'label': produit, 'pdf_url': 'https://example.invalid/' + produit + '.pdf'}
        return run_job(pending['secure_order_id'], produit, fabriquer)
    factice = types.ModuleType('routes.checkout')
    factice.generer_analyse_pack = moteur
    factice.envoyer_email_pack_termine = lambda *a: pytest.fail('Aucun email réel ou factice attendu')
    monkeypatch.setitem(sys.modules, 'routes.checkout', factice)
    monkeypatch.setattr(adaptateur, 'cle_s3_du_rapport', lambda url: 'prive/' + url.rsplit('/', 1)[-1])
    adaptateur._executer(app, identifiant)
    with app.app_context():
        bon = db.session.get(BonCadeau, identifiant)
        assert bon.etat == ('review' if echec else 'complete')
        premier = AnalysisJob.query.filter_by(order_id=bon.commande_id, product='point_astral_famille').one()
        assert premier.status == 'complete'
        assert premier.result['cadeau_s3_key'] == 'prive/point_astral_famille.pdf'
    adaptateur._executer(app, identifiant)
    assert appels == ['point_astral_famille', 'analyse_karmique']
