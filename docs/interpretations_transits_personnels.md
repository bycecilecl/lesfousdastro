# Interprétations dans les transits personnels

La page `/mon-espace/energies-du-moment` propose « Comprendre ce transit » sous chaque aspect couvert par `data/transits_personnels/aspects.csv`. Le texte complet est repris tel qu’enregistré (hors espaces de début et fin), avec ses retours à la ligne. Aucun résumé, enrichissement IA ou rapport n’est généré.

La correspondance suit strictement les trois colonnes `PLANETE_TRANSIT`, `ASPECT`, `PLANETE_NATALE`. La casse, les accents et les espaces/tirets bas sont normalisés ; MC et FC correspondent aux noms développés. Les deux planètes ne sont jamais échangées et aucune interprétation n’est empruntée à l’angle opposé. En cas de doublon de clé, la dernière entrée non vide est retenue, comme dans la lecture existante du calendrier.

Le texte est chargé depuis un chemin absolu du projet. Un petit cache de fichier est renouvelé quand sa date de modification ou sa taille change. Une combinaison absente est signalée comme non renseignée, sans texte inventé. Une base illisible ou aux colonnes incomplètes est signalée comme momentanément indisponible ; les transits restent visibles.

Les données personnelles sont présentées séparément : position et maîtrises de la planète natale touchée, mise en évidence de l’Ascendant ou de son maître lorsqu’il est effectivement la cible. L’affichage ne reprend plus la maison natale ni les maîtrises de la planète transitante comme domaines supplémentaires de ce contact. Le lieu actuel de son passage reste indiqué. Le texte général de la base n’est pas présenté comme une synthèse personnalisée de ces domaines.

Le panneau distingue désormais deux parties : « Interprétation générale » (texte complet du CSV, inchangé) et « Interprétation liée à ton thème ». La seconde utilise un vocabulaire préécrit par planète transitante et les maisons réellement renseignées pour la cible natale. Elle ne contient aucun appel IA. Exemple de formulation pour Neptune : « Neptune peut apporter du flou, accentuer une idéalisation ou ouvrir un espace d’inspiration dans les domaines gouvernés par Saturne ». Les domaines de la IV et de la V ne sont listés que si Saturne gouverne effectivement ces maisons dans les données du thème.

La maison occupée par la cible natale est ensuite mentionnée si elle est connue ; son domaine n’est pas répété s’il figure déjà dans les maîtrises. Pour un angle directement touché, le domaine symbolique de cet angle est utilisé. Aucun domaine n’est ajouté à partir des maîtrises ou de la position natale de la planète transitante. Si les informations de la cible manquent, cette limite est indiquée. Une lecture des domaines peut être proposée même si la combinaison n’a pas encore de texte général dans le CSV ; l’absence de ce texte reste visible.

Un lien ouvre le journal à la date des transits affichés, sans créer ni préremplir une note. Le contenu de la base reste du texte échappé : aucun HTML fourni par le CSV n’est exécuté.

Le raccord est limité à la route et à la page des transits personnels. Il utilise des copies des groupes d’affichage : aucune photo, note ou analyse enregistrée n’est modifiée. Les calculs, orbes, filtres, droits d’accès, moteurs de rapports, Révolution Solaire et lectures du calendrier restent inchangés. Aucune migration n’est nécessaire.

Préparation locale dans `/Users/cecilecl/Documents/WEBSITE_FDA_LAST` : contrôles statiques Python et Jinja uniquement. Aucun lancement du site, calcul de transit, essai de rapport ni appel IA par l’agent. La consultation de la page pour vérification appartient à Cécile.

Le déploiement utilise une copie dédiée des 534 textes de la base locale, afin de conserver la base de rapports de production existante. Pour mettre à jour les lectures affichées dans cet espace, actualiser `data/transits_personnels/aspects.csv`. Le CSV historique `data/transits/transits_aspects.csv` et les moteurs qui le lisent ne sont pas modifiés.
