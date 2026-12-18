"""Adaptation des moteurs locaux aux jobs de commandes payées."""
from datetime import datetime
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo
from flask import abort, current_app


def valider_duo(profils):
    if not isinstance(profils, list) or len(profils) != 2:
        abort(400, 'Deux profils de naissance sont nécessaires pour le Duo.')
    propres = []
    try:
        for profil in profils:
            if not isinstance(profil, dict):
                raise ValueError()
            propre = {}
            for cle in ('nom', 'date_naissance', 'heure_naissance', 'lieu_naissance', 'gender', 'lat', 'lon', 'tzid'):
                valeur = profil.get(cle)
                if valeur is None or not str(valeur).strip() or len(str(valeur)) > 240:
                    raise ValueError()
                propre[cle] = str(valeur).strip()
            if len(propre['nom']) > 120 or propre['gender'] not in {'femme', 'homme', 'female', 'male'}:
                raise ValueError()
            datetime.strptime(propre['date_naissance'] + ' ' + propre['heure_naissance'], '%Y-%m-%d %H:%M')
            lat, lon = float(propre['lat']), float(propre['lon'])
            if not math.isfinite(lat) or not math.isfinite(lon) or not -90 <= lat <= 90 or not -180 <= lon <= 180:
                raise ValueError()
            ZoneInfo(propre['tzid'])
            propre['gender'] = {'female': 'femme', 'male': 'homme'}.get(propre['gender'], propre['gender'])
            propres.append(propre)
    except (ValueError, TypeError, KeyError):
        abort(400, 'Vérifie les informations des deux personnes et sélectionne chaque ville dans les suggestions.')
    return propres


def generer_pdf_commande(produit, infos, commande_id):
    """Appelé uniquement à l'intérieur du verrou persistant run_job."""
    from utils.s3_utils import upload_file_and_presign
    champs = ('nom', 'date_naissance', 'heure_naissance', 'lieu_naissance', 'gender', 'lat', 'lon', 'tzid')
    if produit == 'voie_pro':
        profil = {cle: infos[cle] for cle in champs if cle in infos}
        offre, titre = 'voie_pro', 'Ma Voie Pro'
    else:
        index = {'duo_amoureux_1': 0, 'duo_amoureux_2': 1}[produit]
        profil = valider_duo(infos.get('duo_profils'))[index]
        offre, titre = 'profil_amoureux_duo', 'Profil amoureux'
    racine = Path(current_app.instance_path) / 'nouvelles_offres_payees' / commande_id / produit
    # Exclusive directory: a stale/running job never triggers another paid call.
    racine.mkdir(parents=True, exist_ok=False)
    (racine / 'demande.json').write_text(json.dumps({'offre': offre, 'profils': [profil]}, ensure_ascii=False), encoding='utf-8')
    environnement = dict(os.environ)
    environnement['VOIE_PRO_ARCHIVE_ROOT'] = str(racine / 'archives')
    with (racine / 'processus.log').open('w', encoding='utf-8') as journal:
        processus = subprocess.Popen(
            [sys.executable, '-m', 'services.nouvelles_offres_worker', str(racine)],
            cwd=Path(__file__).resolve().parents[1], env=environnement,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
        )
        # Stream logs into both Railway and the private execution archive.
        for ligne in processus.stdout:
            journal.write(ligne)
            journal.flush()
            print(ligne, end='', flush=True)
        retour = processus.wait()
    statut = json.loads((racine / 'statut.json').read_text(encoding='utf-8'))
    if retour or statut.get('etat') != 'terminee':
        raise RuntimeError(f'Génération {produit} interrompue ; archives conservées, aucune relance automatique.')
    pdf = racine / '0/rapport.pdf'
    depot = upload_file_and_presign(str(pdf), key_prefix=produit, download_filename=produit + '.pdf')
    label = titre if produit == 'voie_pro' else f"{titre} : {profil['nom']}"
    from voie_pro.rendu import contenu_rapport_html
    texte = (racine / '0/rapport.md').read_text(encoding='utf-8')
    return {'product_id': produit, 'label': label, 'pdf_url': depot['presigned_url'],
            'pdf_path': str(pdf), 's3_ready': True, 'presentation_version': 3 if produit == 'voie_pro' else 2,
            'texte_rapport': texte, 'contenu_html': contenu_rapport_html(texte, professionnel=produit == 'voie_pro', nom=profil.get('nom', '')),
            'infos_rapport': profil}
