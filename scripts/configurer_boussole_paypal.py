"""Prépare un produit, plan mensuel et webhook PayPal réels, sans abonné ni paiement."""
import argparse
from decimal import Decimal
import requests
from configurer_boussole_stripe import variables, regler, BASE
from utils.offres_mensuelles_espace import TARIF_BOUSSOLE, prix_affiche

URL = BASE + "/mon-espace/boussole/paypal/webhook"
NOM_PRODUIT = "Boussole lunaire"
NOM = f"{NOM_PRODUIT} — {prix_affiche(TARIF_BOUSSOLE)} EUR/mois — FDA v1"
PRIX = Decimal(TARIF_BOUSSOLE) / 100
EVENEMENTS = {"BILLING.SUBSCRIPTION.CREATED", "BILLING.SUBSCRIPTION.ACTIVATED", "BILLING.SUBSCRIPTION.UPDATED",
    "BILLING.SUBSCRIPTION.CANCELLED", "BILLING.SUBSCRIPTION.SUSPENDED", "BILLING.SUBSCRIPTION.EXPIRED",
    "BILLING.SUBSCRIPTION.PAYMENT.FAILED", "PAYMENT.SALE.COMPLETED", "PAYMENT.SALE.REFUNDED", "PAYMENT.SALE.REVERSED"}


def main():
    p = argparse.ArgumentParser(description=__doc__);p.add_argument("--apply", action="store_true");args = p.parse_args()
    v = variables()
    r = requests.post("https://api-m.paypal.com/v1/oauth2/token",
        auth=(v.get("PAYPAL_CLIENT_ID_LIVE", ""), v.get("PAYPAL_CLIENT_SECRET_LIVE", "")),
        data={"grant_type": "client_credentials"}, timeout=20)
    if not r.ok or not r.json().get("access_token"):
        raise ValueError("Connexion PayPal réelle non confirmée. Aucun secret affiché.")
    jeton = r.json()["access_token"]
    def api(methode, chemin, donnees=None, cle=None):
        headers = {"Authorization": "Bearer " + jeton, "Prefer": "return=representation"}
        if cle:headers["PayPal-Request-Id"] = cle
        rep = requests.request(methode, "https://api-m.paypal.com"+chemin, headers=headers, json=donnees, timeout=25)
        if not rep.ok:raise ValueError(f"Configuration PayPal non confirmée (HTTP {rep.status_code}). Aucun secret affiché.")
        return rep.json() if rep.content else {}
    def liste(chemin, champ):
        resultats=[]
        for page in range(1,101):
            data=api("GET", chemin+f"?page_size=20&page={page}&total_required=true")
            lignes=data.get(champ,[]);resultats.extend(lignes)
            if not any(x.get('rel')=='next' for x in data.get('links',[])):return resultats
        raise ValueError("Inventaire PayPal incomplet.")
    plans=[x for x in liste('/v1/billing/plans','plans') if x.get('name')==NOM]
    if len(plans)>1:raise ValueError("Plusieurs plans Boussole : vérification nécessaire.")
    plan=api('GET','/v1/billing/plans/'+plans[0]['id']) if plans else None
    hooks=[x for x in api('GET','/v1/notifications/webhooks').get('webhooks',[]) if x.get('url')==URL]
    if len(hooks)>1:raise ValueError("Plusieurs webhooks Boussole : vérification nécessaire.")
    hook=hooks[0] if hooks else None
    print('PayPal réel connecté ; plan / webhook : '+ ' / '.join('présent' if x else 'à créer' for x in (plan,hook)),flush=True)
    if args.apply:
        if plan is None:
            produits=[x for x in liste('/v1/catalogs/products','products') if x.get('name')==NOM_PRODUIT]
            if len(produits)>1:raise ValueError('Plusieurs produits Boussole : vérification nécessaire.')
            produit=produits[0] if produits else api('POST','/v1/catalogs/products',
                {'name':NOM_PRODUIT,'description':'Boussole lunaire mensuelle FDA v1','type':'SERVICE','category':'SOFTWARE'},'fda-boussole-produit-mensuel-v2')
            plan=api('POST','/v1/billing/plans',{'product_id':produit['id'],'name':NOM,'status':'ACTIVE',
                'description':f'Boussole lunaire : {prix_affiche(TARIF_BOUSSOLE)} EUR chaque mois, jusqu’à résiliation.',
                'billing_cycles':[{'frequency':{'interval_unit':'MONTH','interval_count':1},'tenure_type':'REGULAR',
                    'sequence':1,'total_cycles':0,'pricing_scheme':{'fixed_price':{'value':f'{PRIX:.2f}','currency_code':'EUR'}}}],
                'payment_preferences':{'auto_bill_outstanding':False,'payment_failure_threshold':1},
                'quantity_supported':False},f'fda-boussole-plan-{TARIF_BOUSSOLE}-v1')
            plan=api('GET','/v1/billing/plans/'+plan['id'])
        if hook is None:
            hook=api('POST','/v1/notifications/webhooks',{'url':URL,'event_types':[{'name':x} for x in sorted(EVENEMENTS)]})
    if plan:
        cycles=plan.get('billing_cycles',[])
        assert plan.get('status')=='ACTIVE' and len(cycles)==1 and cycles[0].get('total_cycles')==0
        assert cycles[0].get('tenure_type')=='REGULAR' and cycles[0].get('frequency')=={'interval_unit':'MONTH','interval_count':1}
        argent=cycles[0]['pricing_scheme']['fixed_price']
        assert argent['currency_code']=='EUR' and Decimal(argent['value'])==PRIX
        assert not plan.get('quantity_supported') and not (plan.get('payment_preferences') or {}).get('auto_bill_outstanding')
        assert Decimal(str((plan.get('payment_preferences') or {}).get('setup_fee',{}).get('value','0')))==0
        assert Decimal(str((plan.get('taxes') or {}).get('percentage','0')))==0
    if hook:assert EVENEMENTS.issubset(x['name'] for x in hook.get('event_types',[]))
    if args.apply:
        for nom, valeur in {f'PAYPAL_PLAN_BOUSSOLE_{TARIF_BOUSSOLE}': plan['id'],
                            'PAYPAL_WEBHOOK_ID_BOUSSOLE': hook['id'], 'PAYPAL_BOUSSOLE_OUVERTE': '1'}.items():
            if v.get(nom) != valeur:
                regler(nom, valeur)
        print(f'Plan PayPal {prix_affiche(TARIF_BOUSSOLE)} EUR/mois et webhook préparés pour le déploiement.')
    else:print('Inspection terminée, sans création ni modification.')


if __name__=='__main__':
    try:main()
    except ValueError as exc:raise SystemExit(str(exc))
    except Exception:raise SystemExit('Configuration PayPal interrompue ; aucun secret affiché. Relire l’état avant de reprendre.')
