"""Bloc proposé après la livraison d'un rapport. Aucun envoi d'email."""
from html import escape
from config.approfondissement_rapport import APPROFONDISSEMENT_RAPPORT


def bloc_suivi_rapport(*, pluriel=False):
    offre = APPROFONDISSEMENT_RAPPORT
    minutes = str(offre['visio_minutes'])
    prix = str(offre['visio_prix'])
    contact = str(offre['contact'])
    question = ('Tes rapports soulèvent des questions ou tu aimerais faire le lien avec ce que tu vis actuellement ?'
                if pluriel else 'Ton rapport soulève des questions ou tu aimerais faire le lien avec ce que tu vis actuellement ?')
    sujet = 'tes analyses' if pluriel else 'ton analyse'
    suivi = (f'Je propose un échange de {minutes} minutes à {prix} € autour de {sujet} : '
             'on reprend les passages qui te parlent, ceux qui t’interrogent, et on les éclaire à partir de ton vécu.')
    autres = ('Tu peux aussi choisir une consultation de thème natal pour explorer plus largement ton fonctionnement, '
              'ou un accompagnement dans la durée pour avancer avec des échanges réguliers.')
    aide = (f'Tu hésites ? Tu peux m’écrire à {contact}, '
            'je t’aiderai à choisir ce qui correspond à ton besoin. 🙂')
    url = 'https://lesfousdastro.fr/prestations'
    texte = ('Envie d’en parler ensemble ? ☕️\n\n' + question + '\n\n' + suivi + '\n\n' + autres
             + '\n\nDécouvrir les consultations et accompagnements : ' + url + '\n\n' + aide)
    html = (
        '<div style="margin:28px 0;padding:20px 24px;background:#f2f8fa;border-left:4px solid #1f628e;border-radius:8px;line-height:1.6;">'
        '<p style="margin:0 0 14px;font-size:19px;color:#1f628e;"><strong>Envie d’en parler ensemble ? ☕️</strong></p>'
        f'<p>{escape(question)}</p>'
        f'<p>Je propose <strong>un échange de {escape(minutes)} minutes à {escape(prix)} € autour de {escape(sujet)}</strong> : '
        'on reprend les passages qui te parlent, ceux qui t’interrogent, et on les éclaire à partir de ton vécu.</p>'
        '<p>Tu peux aussi choisir <strong>une consultation de thème natal</strong> pour explorer plus largement ton fonctionnement, '
        'ou <strong>un accompagnement dans la durée</strong> pour avancer avec des échanges réguliers.</p>'
        f'<p><a href="{url}" target="_blank" rel="noopener" style="color:#1f628e;font-weight:bold;">Découvrir les consultations et accompagnements</a></p>'
        f'<p style="margin-bottom:0;">Tu hésites ? Tu peux m’écrire à <a href="mailto:{escape(contact, quote=True)}" style="color:#1f628e;">{escape(contact)}</a>, '
        'je t’aiderai à choisir ce qui correspond à ton besoin. 🙂</p></div>'
    )
    return texte, html
