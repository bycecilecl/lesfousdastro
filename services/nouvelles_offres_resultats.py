"""Lecture et remise en page d'un rapport acheté, sans aucun appel au moteur IA."""
from collections import Counter
from io import BytesIO
from pathlib import Path
import re
from uuid import uuid4
from flask import current_app
from extensions import db
from models.analysis_orders import AnalysisJob

PRODUITS = frozenset({'voie_pro', 'duo_amoureux_1', 'duo_amoureux_2'})


def _profil(produit, infos):
    if produit == 'voie_pro':
        return dict(infos)
    from services.nouvelles_offres import valider_duo
    return valider_duo(infos.get('duo_profils'))[{'duo_amoureux_1': 0, 'duo_amoureux_2': 1}[produit]]


def _extraire_texte_pdf(contenu, titre, profil):
    """Dernier recours pour les anciens jobs dont seule la copie PDF est durable."""
    import pdfplumber
    morceaux, paragraphe = [], []
    def terminer():
        if paragraphe:
            morceaux.append(' '.join(paragraphe))
            paragraphe.clear()
    with pdfplumber.open(BytesIO(contenu)) as document:
        tailles = Counter(round(char['size'], 1) for page in document.pages for char in page.chars
                          if str(char.get('text', '')).strip())
        if not tailles:
            raise ValueError('Le PDF ne contient pas de texte récupérable.')
        taille = tailles.most_common(1)[0][0]
        for page in document.pages:
            precedent = None
            for ligne in page.extract_text_lines(return_chars=True):
                texte = ligne['text'].strip()
                if (not texte or texte in {titre, profil.get('nom', ''), 'Les Fous d’Astro'}
                    or 'Droits réservés' in texte or re.fullmatch(r'Page\s+\d+\s*/\s*\d+', texte)
                    or ligne['top'] < 35 or ligne['bottom'] > page.height - 35):
                    continue
                font = max((char.get('size', 0) for char in ligne.get('chars', [])), default=taille)
                if font > taille * 1.15:
                    terminer()
                    if morceaux and morceaux[-1].startswith('## ') and precedent is not None and ligne['top'] - precedent < taille:
                        morceaux[-1] += ' ' + texte
                    else:
                        morceaux.append('## ' + texte)
                elif texte.startswith(('• ', '▪ ')):
                    terminer()
                    paragraphe.append('* ' + texte[2:])
                else:
                    if (precedent is not None and ligne['top'] - precedent > taille * .9
                        and not (paragraphe and paragraphe[0].startswith('* ') and not re.search(r'[.!?;]$', paragraphe[-1]))):
                        terminer()
                    paragraphe.append(texte)
                precedent = ligne['bottom']
            terminer()
    return '\n\n'.join(morceaux)


def presentation_resultat(job, infos):
    """Conserve le texte et répare l'habillage des commandes anciennes à leur lecture."""
    from voie_pro.rendu import contenu_rapport_html, rapport_html
    from utils.pdf_utils import html_to_pdf
    from utils.s3_utils import upload_file_and_presign, _s3, _S3_BUCKET
    # The caller has already checked order ownership (or the gift ownership).
    job = AnalysisJob.query.filter_by(id=job.id).populate_existing().with_for_update().one()
    resultat = dict(job.result or {})
    version_attendue = 3 if job.product == 'voie_pro' else 2
    if resultat.get('presentation_version') == version_attendue and resultat.get('contenu_html'):
        db.session.commit()
        return resultat
    profil = _profil(job.product, infos)
    titre = 'Ma Voie Pro' if job.product == 'voie_pro' else 'Mon Profil Amoureux'
    texte = resultat.get('texte_rapport')
    if not texte:
        archive = Path(current_app.instance_path) / 'nouvelles_offres_payees' / job.order_id / job.product / '0/rapport.md'
        if archive.is_file():
            texte = archive.read_text(encoding='utf-8')
    if not texte:
        from services.cadeaux_commandes import cle_s3_du_rapport
        cle = cle_s3_du_rapport(resultat['pdf_url'])
        objet = _s3.get_object(Bucket=_S3_BUCKET, Key=cle)
        flux = objet['Body']
        try:
            contenu = flux.read(15 * 1024 * 1024 + 1)
        finally:
            flux.close()
        if len(contenu) > 15 * 1024 * 1024:
            raise ValueError('Le PDF dépasse la taille maximale de récupération.')
        texte = _extraire_texte_pdf(contenu, titre, profil)
    if not str(texte).strip():
        raise ValueError('Aucun texte conservé pour ce résultat.')
    racine = Path(current_app.instance_path) / 'nouvelles_offres_presentation' / job.order_id / job.product / uuid4().hex
    racine.mkdir(parents=True, exist_ok=False)
    html = rapport_html(texte, titre, profil.get('nom', ''), infos=profil)
    (racine / 'rapport.md').write_text(texte, encoding='utf-8')
    (racine / 'rapport.html').write_text(html, encoding='utf-8')
    pdf = racine / 'rapport.pdf'
    if not html_to_pdf(html, str(pdf), page_header=titre):
        raise RuntimeError('Conversion PDF interrompue ; texte et résultat précédent conservés.')
    depot = upload_file_and_presign(str(pdf), key_prefix=job.product, download_filename=job.product + '.pdf')
    nouveau = {**resultat, 'texte_rapport': texte, 'contenu_html': contenu_rapport_html(texte, professionnel=job.product == 'voie_pro', nom=profil.get('nom', '')),
        'infos_rapport': profil, 'presentation_version': version_attendue,
        'pdf_url_original': resultat.get('pdf_url_original') or resultat.get('pdf_url'),
        'pdf_url': depot['presigned_url'], 'pdf_path': str(pdf)}
    # Gift downloads use the durable key as well as the signed URL.
    if resultat.get('cadeau_s3_key'):
        nouveau['cadeau_s3_key_original'] = resultat.get('cadeau_s3_key_original') or resultat['cadeau_s3_key']
        nouveau['cadeau_s3_key'] = depot['key']
    job.result = nouveau
    db.session.commit()
    return nouveau


def afficher_resultat(job, infos):
    from utils.nouvelles_offres_affichage import afficher_rapport
    try:
        resultat = presentation_resultat(job, infos)
    except Exception:
        db.session.rollback()
        current_app.logger.error('Présentation du résultat à vérifier pour la commande %s, produit %s ; aucune relance IA', job.order_id, job.product)
        resultat = dict(job.result or {})
    profil = resultat.get('infos_rapport') or _profil(job.product, infos)
    response = current_app.make_response(afficher_rapport(profil, resultat.get('contenu_html', ''), resultat.get('pdf_url'), job.product))
    response.headers['Cache-Control'] = 'private, no-store'
    response.headers['X-Robots-Tag'] = 'noindex, nofollow'
    return response
