# Ouverture Boussole mensuelle — 10 décembre 2026

Le paiement récurrent propose Stripe réel par carte ou PayPal réel, au choix,
à 499 centimes EUR par mois. PayPal dispose de son produit, plan mensuel sans
frais de mise en service et webhook dédiés. Aucun client ni paiement n’a été créé
par la configuration. Les deux fournisseurs partagent un verrou de compte et
un seul contrat en préparation : un parcours ouvert doit être repris avant
de changer de moyen de paiement, pour éviter deux contrats concurrents.

La configuration dédiée comprend un tarif fixe, un webhook signé et un portail
pour les cartes, factures et la résiliation en fin de période payée. Les réglages
Railway sont enregistrés sans secret dans Git. Le script de configuration est
idempotent ; sans --apply, il réalise seulement un inventaire.

Les accès proviennent d’une facture Stripe payée et vérifiée ou d’une transaction
PayPal COMPLETED de 4,99 EUR, relue dans l’historique du contrat et rapprochée
de son dernier paiement et de sa prochaine échéance. Le retour navigateur
ne suffit pas. Les notifications relisent l’état Stripe courant, sous verrou.
Le parcours reprend après inscription, définition du mot de passe et connexion.

Boussole comprend une lecture RL avec le natal à chaque nouveau cycle personnel,
le journal et le calendrier collectif. Le lecteur privé « On décortique » utilise
les publications explicitement diffusées par le plugin Bludit, avec contrôle des
droits pour le texte et chaque média. Aucune météo quotidienne,
aucun bilan du journal, aucune extraction ou génération RL manuelle n’est inclus.
La génération programmée passe par le moteur existant, pour les périodes payées.
Les droits bêta existants et le rapport de Révolution Solaire sont conservés.

Une rétractation est enregistrée comme retour administratrice, avec reçu téléchargeable
et accusé e-mail déclenché par la demande de la cliente. Cécile doit traiter chez le prestataire choisi la fin du contrat et le remboursement applicable. La résiliation courante,
elle, est accessible directement depuis le compte ou le portail Stripe.

Vérifications réalisées : inspections statiques et configuration fournisseur.
Aucun paiement, faux compte, appel IA ou e-mail d’essai n’a été exécuté.
Le déploiement et sa vérification sont suivis séparément dans la conversation.

PayPal : le contrat est arrêté immédiatement lors de la résiliation, mais le
site conserve l’accès jusqu’à la fin du mois déjà payé. La cliente retrouve
aussi ses paiements automatiques dans son compte PayPal. Les dates, montants,
plan et référence du contrat sont contrôlés, jamais déduits du retour navigateur.

Décisions du 10 décembre au soir : les nouvelles inscriptions bêta sont terminées.
L'offre supérieure ouvre en janvier 2027 ; son nom et son tarif seront finalisés
plus tard. Les changements de formule dans les deux sens se feront à l'échéance
de la période payée, sans prorata. Ils ne sont pas activés avant la définition
de cette offre. Les forfaits bêta déjà payés et leurs options RS sont conservés.

Raccordement du 11 décembre 2026 : Cécile a installé le plugin Bludit 1.0.2,
diffusé l’article Jupiter et validé sa lecture avec ses images en local.
Le catalogue privé répond HTTP 200 depuis Railway avec cette publication.
Le présent commit ajoute le lecteur, les routes protégées et la dépendance lxml ;
les moteurs de rapports, paiements et données clients ne sont pas modifiés.
