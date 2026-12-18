"""Présentation publique des offres ; aucune génération avant paiement."""
from flask import Blueprint, render_template, redirect, url_for
from config.products import get_product

nouvelles_offres_bp = Blueprint('nouvelles_offres', __name__)


@nouvelles_offres_bp.get('/ma-voie-pro')
def voie_pro():
    return redirect(url_for('main.index', analyse='voie_pro', _anchor='informations-personnelles'))


@nouvelles_offres_bp.get('/profil-amoureux/duo')
def duo():
    produit = get_product('profil_amoureux_duo')
    reference = get_product('profil_amoureux')['price_cents'] * 2
    return render_template('nouvelles_offres/duo.html', offre='profil_amoureux_duo',
        produit=produit, prix_reference=reference, economie=reference-produit['price_cents'],
        nombre=2, erreur=None)


@nouvelles_offres_bp.get('/profil-amoureux/duo/suivi')
def duo_suivi():
    from services.analysis_orders import owned_order
    from models.analysis_orders import AnalysisJob
    from flask import abort
    order = owned_order(paid=True)
    if not {'duo_amoureux_1', 'duo_amoureux_2'} <= set(order.products):
        abort(403)
    jobs = [AnalysisJob.query.filter_by(order_id=order.id, product=key).one()
            for key in ('duo_amoureux_1', 'duo_amoureux_2')]
    response = render_template('nouvelles_offres/duo_suivi.html', jobs=jobs,
        profils=order.beneficiary['duo_profils'], email=order.beneficiary['email'],
        en_cours=any(job.status in {'pending', 'running'} for job in jobs))
    from flask import make_response
    response = make_response(response)
    response.headers['Cache-Control'] = 'private, no-store'
    response.headers['X-Robots-Tag'] = 'noindex, nofollow'
    return response
