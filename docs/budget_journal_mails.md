# Budget du journal dans les mails d’événements

Correction préparée dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST`.
Cécile a validé le report Git et le déploiement de cette correction, ainsi que
la relance unique du mail de Pleine Lune de Mélanie bloqué avant tout appel IA.
Le déploiement et la remise au transport sont vérifiés séparément.

## Limites conservées

- Prompt complet : maximum **36 000 caractères**, comme avant.
- Journal : maximum **6 000 caractères**, JSON et métadonnées compris, à
  l’intérieur du plafond global. Ce sous-budget baisse si nécessaire selon la
  place réellement disponible après les consignes et le reste du dossier.
- Le modèle, le plafond de sortie de 6 500 tokens et le nombre d’appels ne
  changent pas. Aucun résumé IA ni relance supplémentaire.
- Un plafond de caractères protège le volume ; il ne représente pas un montant
  exact en euros ni un comptage exact des tokens facturés.

## Réduction locale

Les données sont déjà sélectionnées par le moteur : 30 jours de journal, avec
les champs limités à 700 caractères en amont. Le nouveau module
`utils/budget_journal_mails.py` travaille seulement sur une copie de ce dossier.
Il ne lit ni n’écrit la base et n’importe aucun client IA.

Si le prompt et le journal tiennent déjà dans les budgets, le contenu est gardé
tel quel. Sinon, toutes les notes restent représentées, dans le même ordre et
avec les mêmes dates, périodes, niveaux d’énergie et champs. Un budget commun
par note est recherché ; il est partagé entre ses champs, les champs courts
laissant leur reliquat aux plus longs. Seuls les débuts de textes sont conservés,
avec une ellipse et la liste des champs abrégés. Ce ne sont pas des résumés ;
les extraits peuvent omettre des nuances présentes dans les notes complètes.

Le natal, les cartes RS/RL, la lunaison validée, les autres données et les
consignes rédactionnelles ne sont pas raccourcis. Le moteur de rapport RS n’est
pas modifié. Les originaux du journal restent intacts dans leur stockage.

Le calcul vérifie la longueur du JSON réellement sérialisé, y compris les
caractères échappés. Si un minimum de 80 caractères de déclaration par note
(ou son texte complet s’il est plus court) et les métadonnées ne tiennent pas,
le blocage reste explicite avant tout appel : aucune note n’est supprimée
silencieusement et aucun plafond n’est relevé.

## Appel et traces

`preparer_prompt_evenement` prépare le prompt et son dossier exact ; l’ancienne
interface `construire_prompt_evenement` reste disponible pour les contrôles
d’actualité. L’automatisation et les aperçus explicites enregistrent le dossier
adapté et les compteurs avant/après dans `controle_entree.json`, à côté du prompt
et des paramètres déjà conservés. Boussole reste sans journal et son prompt
reste inchangé. Les météos quotidiennes et les bilans du journal ne changent pas.

La correction ne remet pas en attente les mails en échec. Un rattrapage doit
être demandé explicitement ; aucun appel ni envoi n’est déclenché ici.

## Vérification gratuite à lancer par Cécile

Depuis `WEBSITE_FDA_LAST` :

```sh
env/bin/python -m unittest discover -s tests -p test_budget_journal_mails.py -v
```

Ces contrôles utilisent uniquement des données fictives et la bibliothèque
standard : budgets global et journal, dates et notes conservées, absence de
mutation des originaux/cartes, caractères échappés, idempotence et blocage
explicite sans suppression si le budget minimal ne tient pas. Aucun appel IA,
accès base de données, génération ou envoi. L’agent ne les a pas exécutés.

## Relance explicite après un blocage de budget

`reparer_mails_evenements.py --relancer-budget --email ADRESSE --mail IDENTIFIANT
--autoriser-envoi` est réservé à la maintenance de production. Le fichier est
sous `script/` en local et `scripts/` dans le dépôt de production.

La commande utilise l’application minimale (sans serveur ni worker lancé) et
le verrou PostgreSQL du programme automatique. Elle exige le mail exact du
compte, son état `generation_echouee`, l’erreur de plafond avant envoi et
l’absence de prompt, paramètres, réponse, usage, génération ou remise au
transport. Un envoi déjà enregistré est ignoré ; une tentative existante ou un
doublon engagé bloque la commande.

Le créneau normal, les droits et la cohérence du profil sont contrôlés. Les
horaires, l’abonnement et le calendrier restent inchangés. L’autorisation et
l’ancienne erreur sont archivées avant la remise en attente de ce seul mail.
Le moteur normal exécute ensuite au plus un appel et un envoi. Un échec ne
provoque aucune seconde tentative automatique.
