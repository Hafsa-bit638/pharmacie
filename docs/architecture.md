# Architecture commune

Référence pour les trois membres de l'équipe, à lire avant de contribuer.
Une seule API FastAPI et une seule application React Native avec Expo Router et
TypeScript servent les slices A, B et C. PostgreSQL/PostGIS et Kafka restent
gérés par le Compose existant.

## Arborescence cible

**E** : existant conservé. **Socle** : présent dans le socle commun.
**Présent** : implémenté depuis le socle, dans les étapes a, b1, b2, c1, c2 et c3 de la Slice C.
**Prévu** : à créer seulement avec une fonctionnalité réelle ; ces fichiers et
dossiers ne sont pas créés à l'avance. Les responsabilités désignent des slices,
pas des personnes. « Commun, préparé par C » reste un module partagé.

```text
Pharmacy-Garden/
├── .gitignore                           E · Commun — exclusions
├── README.md                            E · Commun — installation et lancement
├── requirements.txt                     E · Commun — dépendances Python
├── docker-compose.yml                   E · Commun — PostGIS, Kafka, topics, seed
├── docs/
│   ├── saydaliya.md                      E · Commun — brief et fonctionnalités
│   ├── data-contract.md                  E · Commun — tables, vue et messages
│   ├── architecture.md                   Socle · Commun — cette référence
│   ├── api-contract.md                   Présent · Commun — endpoints et JSON convenus
│   └── demo-realistic.md                 Présent · A avec C — procédures de démo et décisions restantes
├── sql/01_... à 07_...                   E · Commun — SQL historiques, inchangés
│   └── prochains SQL numérotés           Prévu · Slice concernée — évolutions annoncées
├── demo/
│   ├── add_24h.sql, remove_24h.sql       E · Commun — démonstration contrôlée
│   ├── realistic.py                     Présent · A avec C — pilote de démo isolée, OSM et calendrier simulé
│   └── compose.realistic.yml            Présent · A avec C — PostGIS/Kafka dédiés, sans seed
├── queries/nearest.sql                   Présent · Commun, préparé par C — requête API/CLI
├── load/
│   ├── import_osm.py                     E · A — import des pharmacies OSM
│   ├── simulator.py                      E · A — producteur/simulateur duty-rota
│   ├── consumer.py                       E · A — consommateur duty-rota
│   ├── filters.py                        E · A — filtres CLI, commandes conservées
├── confirm/
│   ├── consumer.py                       Présent · B — confirmations vers la base
│   ├── simulator.py                      Présent · B — signalements fictifs
│   └── freshness.py                      Présent · B — données de fraîcheur et CLI
├── zones/
│   └── coverage_map.py                   Présent · B — calcul GeoJSON PostGIS
├── backend/
│   ├── __init__.py                       Socle · Commun — paquet Python
│   ├── main.py                           Socle · Commun — application unique, /health
│   ├── config.py                        Présent · Commun — configuration serveur
│   ├── db.py                            Présent · Commun — connexions PostgreSQL
│   └── features/
│       ├── __init__.py                   Présent · Commun — paquet des fonctionnalités
│       ├── pharmacies.py                 Prévu · A — liste et filtres
│       ├── confirmations.py              Présent · B — API de signalements et fraîcheur
│       ├── confirmation_producer.py      Présent · B — producteur Kafka
│       ├── coverage.py                   Présent · B — API de couverture
│       ├── nearest.py                    Présent · C — recherche des trois plus proches
│       └── routes.py                     Présent · C — proxy OSRM, validation de zone et limiteur
├── mobile/
│   ├── .env.example                      Socle · Commun — configuration publique d'exemple
│   ├── package.json, package-lock.json   Socle · Commun — dépendances et verrouillage
│   ├── app.config.ts, tsconfig.json      Socle · Commun — Expo et TypeScript
│   ├── .env.local                       Local, ignoré — adresse API de chaque poste
│   └── src/
│       ├── app/
│       │   ├── _layout.tsx               Socle · Commun — navigation et providers
│       │   ├── index.tsx                 Présent · Commun — accueil, position réelle ou démo explicite
│       │   ├── result.tsx                Présent · C — première fiche et signalement Slice B
│       │   ├── status.tsx                Présent · B — état et signalements
│       │   └── coverage.tsx              Présent · B — écran couverture
│       ├── api/
│       │   ├── client.ts                 Socle · Commun — HTTP, EXPO_PUBLIC_API_URL
│       │   └── types.ts                  Présent · Commun, préparé par C — types des réponses API
│       ├── components/
│       │   ├── PharmacyMap.tsx           Présent · Commun, préparé par C pour A/C — aperçu de deux positions
│       │   ├── mapGeometry.ts            Présent · Commun — cadrage et cycle de chargement de carte
│       │   └── mapGeometry.test.cjs      Présent · Commun — coordonnées, cadrage, délai et nouvel essai
│       ├── hooks/
│       │   ├── useLocation.ts            Présent · Commun, préparé par C — position et erreurs
│       │   └── useLocation.test.cjs      Présent · Commun, préparé par C — permission/GPS/réglages simulés
│       ├── features/
│       │   ├── duty/DutyFilters.tsx      Prévu · A — Open now / 24h
│       │   ├── confirmations/
│       │   │   ├── ConfirmationPanel.tsx Présent · B — signalement ouvert/fermé
│       │   │   ├── FreshnessLabel.tsx    Présent · B — âge du signalement
│       │   │   ├── StatusScreen.tsx      Présent · B — liste et rapports récents
│       │   │   └── confirmations.test.cjs Présent · B — appels HTTP simulés
│       │   ├── coverage/
│       │   │   ├── CoverageScreen.tsx    Présent · B — carte des zones
│       │   │   └── geojson.ts            Présent · B — adaptation GeoJSON
│       │   └── nearest/
│       │       ├── SearchProvider.tsx    Présent · C — session, acquisition et démo explicite unique
│       │       ├── useNearest.ts         Présent · C — accès à la session de recherche
│       │       ├── PharmacyCard.tsx      Présent · C — présentation du premier résultat
│       │       ├── LocationSummary.tsx   Présent · C — source et qualité de la position
│       │       ├── nearest.test.cjs      Présent · C — tests Node du client et de la session
│       │       ├── RouteDetails.tsx      Présent · C — état trajet, réessai explicite, attributions
│       │       ├── routeFormatting.ts   Présent · C — distances et minutes, sans calcul de vitesse
│       │       ├── route.test.cjs        Présent · C — appels trajet entièrement simulés
│       │       ├── externalActions.ts   Présent · C — composeur et itinéraire externe ; partage prévu
│       │       └── externalActions.test.cjs Présent · C — URL et ouvertures simulées, aucun appel réel
│       ├── i18n.ts                       Prévu · Commun, préparé par C — langue et RTL
│       ├── locales/fr.json, ar.json      Prévu · Commun, préparé par C — traductions
│       ├── theme.ts                      Présent · Commun — tokens d'interface
│       └── theme.test.cjs                Présent · Commun — contrastes et disposition
├── benchmarks/
│   ├── nearest.py                       Présent · C — benchmark de la requête partagée, PostGIS jetable
│   └── RESULTS.md                       Présent · C — mesures réelles, méthode et plans EXPLAIN
└── tests/
    ├── test_step0.py, test_demo_24h.py    E · Commun — tests isolés existants
    ├── fixtures/osm-small.json           E · A — import OSM fictif
    ├── test_api.py                       Socle · Commun — API sans infrastructure
    ├── test_pharmacies.py                Prévu · A — filtres HTTP
    ├── test_slice_b_api.py               Présent · B — routes et contrats HTTP
    ├── test_coverage.py                  Présent · B — lignes tuple/dict et géométries
    ├── test_nearest.py                   Présent · C — recherche, comparaison CLI et démo
    ├── test_routes.py                    Présent · C — OSRM simulé, vrai transport interdit
    ├── test_benchmark.py                 Présent · C — garde-fous et comparaison avec/sans GiST
    ├── test_realistic_demo.py            Présent · A avec C — données fictives et ressources de démo isolées
    ├── fixtures/realistic-osm-small.json Présent · A avec C — JSON OSM entièrement fictif
    └── nearest_environment.py            Présent · C — PostGIS jetable et garde-fous dédiés
```

Les tests mobiles sont placés près du code testé, hors de `src/app/`.
Les ressources graphiques ne sont ajoutées que lorsqu'elles sont utilisées.
Les dépendances, caches et exports générés restent ignorés par Git.

## Où ajouter un fichier

- **A** : le composant des filtres va dans
  `mobile/src/features/duty/DutyFilters.tsx`, son endpoint dans
  `backend/features/pharmacies.py`. Le simulateur et l'import restent dans `load/`.
- **B** : les composants vont dans `mobile/src/features/confirmations/`, les routes
  dans `backend/features/confirmations.py` et `backend/features/coverage.py`, le
  consommateur autonome dans `confirm/consumer.py`.
- **C** : la fiche va dans `mobile/src/features/nearest/PharmacyCard.tsx`, la
  recherche HTTP dans `backend/features/nearest.py`, la mesure dans `benchmarks/`.

Un écran assemble ces composants dans `mobile/src/app/`. Un élément réellement
partagé va dans `api/`, `components/`, `hooks/` ou les modules communs documentés
ci-dessus. Commencer par un module simple par fonctionnalité ; ne pas créer de
couches ou de dossiers vides pour anticiper la suite.

## Dépendances et données

- Le mobile appelle seulement l'API pour les données métier. Il ne contient
  aucun accès direct ni identifiant PostgreSQL ou Kafka.
- `backend/main.py` assemble les routeurs ; les fonctionnalités utilisent les
  modules communs de connexion et de configuration lorsqu'ils deviennent utiles.
- `load/` reste indépendant de FastAPI et exécutable avec ses commandes actuelles.
- La logique **open now reste exclusivement dans `v_open_now`**, définie par le
  contrat. Recherche, filtres et couverture utilisent cette vue. Le filtre 24h
  utilise `has_active_24h_duty`. Night est reporté ; All reste à décider en équipe.
- La requête de lecture est dans `queries/nearest.sql`, partagée par l'API et le
  CLI. `build_query()` et les commandes CLI sont conservés ; la comparaison
  avant/après se fait dans le nouveau test, sans modifier les anciens tests.
  L'API utilise la distance sphérique du tri ; le CLI conserve son affichage
  ellipsoïdal historique. Paramétrer les valeurs utilisateur ;
  choisir les clauses optionnelles uniquement parmi les filtres autorisés.
  Ce fichier n'est pas une migration et ne va pas dans `sql/`.
- Les écrans assemblent les fonctionnalités. `nearest/` et `confirmations/`
  **ne s'importent pas mutuellement**. L'écran transmet l'identifiant et relie
  les événements par callbacks ou les actions passées aux composants.
- `src/app/` contient **seulement les écrans et layouts**. Les modules communs
  n'importent pas les écrans ni les fonctionnalités.

Pour la V1, `result.tsx` lit la session de recherche mémorisée par
`SearchProvider` : au plus trois résultats, la source et la qualité de localisation,
et depuis c2 `origin`, la position de la recherche réussie, uniquement en mémoire.
b2 affiche seulement le premier résultat ; la position actuelle est obtenue au
clic avec le hook commun `useLocation`, sans position ancienne de secours. La
position de démo, définie une seule fois dans le provider, exige un choix explicite.
Le hook ne dépend ni des écrans ni de `nearest/`. Il demande uniquement une
permission pendant l'utilisation et limite l'acquisition à quinze secondes après
la réponse à cette permission. Une réponse tardive est ignorée ; Réessayer relit
permission et services, y compris après un retour des réglages. L'échec de leur
ouverture est affiché. La précision inconnue ou approximative est signalée.
`origin` reste nul pendant l'acquisition et l'appel API, après un résultat vide
ou un échec, puis est effacé à chaque nouvelle recherche et à la fermeture de
session. Aucun stockage persistant, historique, log ou paramètre de route Expo
ne reçoit les coordonnées réelles. Le GET nearest les transporte dans l'URL : HTTP local
n'est pas chiffré ; lancer l'API avec `--no-access-log` et contrôler les éventuels
logs externes avant un test réel. Voir le protocole du README.
L'index et le passage à la pharmacie suivante sont prévus pour la
suite, sans être implémentés maintenant. Sans session, revenir à l'accueil ;
liste vide, proposer une nouvelle recherche sans la présenter comme une erreur.
Toute nouvelle recherche efface l'ancien résultat ; un échec le laisse effacé.
La session bloque les requêtes simultanées ; l'accueil bloque aussi les doubles
ouvertures de route et utilise `navigate`. Ne pas transporter
les objets complets dans l'URL. Un signalement accepté par l'API peut encore être
en attente de traitement Kafka : le composant distingue l'envoi accepté de l'état lu
après rafraîchissement. Les écrans `status.tsx` et `coverage.tsx` donnent accès à la
liste des pharmacies, aux rapports récents et à la carte ; ils utilisent le client
HTTP commun et rafraîchissent les données toutes les cinq secondes.

La distance PostGIS est géographique, pas une distance routière. c3 demande
séparément distance, durée et géométrie à OSRM, sans calcul de temps depuis une
vitesse supposée. Les valeurs nearest et son classement ne changent pas.
L'étape c1 délègue l'itinéraire à l'URL HTTPS universelle Google Maps, sans clé
ni origine transmise. `externalActions.ts` construit les liens (destination
latitude,longitude encodée), ouvre le composeur avec `tel:` et gère les échecs.
`PharmacyCard.tsx` présente les boutons et le numéro/lien sélectionnable en cas
d'erreur. L'état est propre à chaque résultat ; après retour de l'application
externe, il libère l'ouverture en attente. Une nouvelle action ignore les réponses
tardives des ouvertures précédentes. Aucune
permission d'appel direct ou nouvelle dépendance n'est requise.

`result.tsx` assemble la fiche et le composant partagé `PharmacyMap.tsx`.
La carte reçoit des positions/libellés par props, sans importer `nearest/` ou
demander une localisation. A peut la réutiliser avec une pharmacie sélectionnée.
Repères et légende distinguent réel et démo. Sans prop `routeCoordinates`, la
liaison à vol d'oiseau et les props c2 restent compatibles avec A. c3 fournit
facultativement les points d'un tracé routier validé ; le cadrage inclut tous
ces points, avec conversion GeoJSON longitude/latitude vers latitude/longitude.
L'aperçu non interactif laisse défiler la fiche. La géométrie valide les données
et cadre les deux points ; valeurs absentes/invalides, points identiques ou
limites polaires affichent un repli. Son cycle de chargement est indépendant :
délai, erreur et Réessayer ne relancent ni recherche ni GPS. Les événements d'un
ancien essai sont ignorés. Le README explique la limite du signal de chargement
Apple Maps. Le bouton Naviguer ne transmet toujours que la destination pharmacie.

Le mobile appelle notre POST `/api/routes/driving`, jamais le service OSRM
directement. Le backend ne relit pas la base pour le trajet et ne le calcule
jamais dans nearest : la fiche reste indépendante. `SearchProvider` déclenche
une seule demande automatique pour la première pharmacie, puis seulement au
clic Réessayer le trajet. Le verrou de demande empêche les réessais simultanés ;
le bouton est proposé uniquement si le trajet est indisponible, remplacé par un
indicateur pendant la demande et absent après un succès. Annulation et version
de demande écartent les réponses tardives ; résultat et géométrie sont effacés à la nouvelle recherche
ou fermeture de session. Réessayer la carte ne redemande pas le trajet.

Le backend utilise `httpx2` déjà présent, avec délai total 3 s, User-Agent du
projet, validation du rectangle technique 20..37 / −18..0 et séparation ≤100 km
à vol d'oiseau. Les champs, erreurs et limites sont dans `api-contract.md`.
Le limiteur est partagé **par processus** : mode public limité à une API commune
et un worker, 1 départ/s, une demande en cours, pas de file ni relance automatique.
Un déploiement multi-instance nécessite une coordination différente, à décider
en équipe. `OSRM_BASE_URL` est une variable backend ; aucune clé n'est nécessaire.
Le mobile attend au plus 5 s et respecte `Retry-After` sans appel automatique.

Le POST trajet ne met aucune position dans son URL, ses erreurs ou nos logs,
et renvoie `Cache-Control: no-store`. Les données sont uniquement en mémoire,
sans cache persistant. Le GET nearest historique reste inchangé par décision
explicite. **Le serveur public OSRM reçoit les positions et garde ses logs** :
cette conservation tierce est documentée et annoncée dans l'app. Attributions
OpenStreetMap/OSRM et lien Corriger la carte restent lisibles et sans positions.
Les nouveaux tests utilisent un transport OSRM simulé, avec interdiction réseau,
et les anciens tests mobiles simulent aussi le nouveau calcul automatique.

Le benchmark `benchmarks/nearest.py` réutilise `tests/nearest_environment.py`
sans le modifier. Il crée un projet PostGIS tmpfs possédé, ignore la configuration
personnelle de connexion et vérifie le conteneur, son port et la connexion avant
chaque opération d'écriture. Il lit `queries/nearest.sql` avec les mêmes fragments
que l'API, sans modifier cette requête ni `v_open_now`. Les gardes fictives gardent
une marge de plusieurs heures ; chaque comparaison est limitée à dix minutes.
Seul `pharmacies_geom_idx` est supprimé puis recréé dans cette base jetable, avec
ANALYZE après chargement et changement d'index. Les autres index restent intacts.
Le rapport distingue temps client et exécution serveur, cache chaud et utilisation
réelle de l'index. Sa génération attend la réussite des contrôles et du nettoyage.

## Style mobile commun

`mobile/src/theme.ts` contient uniquement des constantes de couleurs,
d'espacements, d'arrondis et de typographie, avec les polices système. Aucun état,
mode sombre, langue ou dépendance. Les styles de disposition restent locaux aux
écrans et composants. A et B peuvent utiliser les mêmes constantes sans importer
`nearest/`. Coordonner les changements du thème, de l'accueil, du layout et de la
carte avec les autres slices et demander une relecture.

La présentation conserve tous les textes, états, callbacks, délais et réessais.
La position occupe un bloc plus compact ; le nom et la distance restent dominants.
Les contrôles ont une hauteur minimale de 52 dp (56 pour la recherche d'accueil),
les liens OSM/OSRM une cible minimale de 48 × 48 dp avec retour à la ligne.
Les cartes et boutons n'ont pas de hauteur de texte fixe ni de limite de lignes.
Le code ne désactive pas le grossissement de police. Les boutons Appeler/Naviguer
peuvent passer sur deux lignes de disposition si l'écran est étroit.

`PharmacyMap.tsx` garde ses props, sa hauteur de carte de 240 dp, son cadrage et
son comportement non interactif pour A. Le tracé reçoit un contour blanc ; son
cycle de chargement et ses réessais sont inchangés. Dans `mapGeometry.ts`, seules
les références aux couleurs des repères sont centralisées, avec les mêmes valeurs.

### Contrastes calculés

Ratios calculés par luminance relative sRGB dans `mobile/src/theme.test.cjs`,
pour les aplats opaques suivants. Ils ne certifient pas toute l'interface native.

| Usage (premier plan / fond) | Couleurs | Rapport |
|---|---|---:|
| Texte principal / blanc | #173b35 / #ffffff | 12,256:1 |
| Texte secondaire / blanc | #4c625e / #ffffff | 6,530:1 |
| Texte secondaire / écran | #4c625e / #f4f7f6 | 6,058:1 |
| Liens, distance, texte secondaire de bouton / blanc | #176b58 / #ffffff | 6,402:1 |
| Texte blanc / bouton principal | #ffffff / #176b58 | 6,402:1 |
| Texte blanc / bouton principal appuyé | #ffffff / #115243 | 9,084:1 |
| Texte vert / bouton secondaire appuyé | #176b58 / #e9f3ee | 5,645:1 |
| Texte désactivé / fond désactivé | #52655e / #e2e9e6 | 5,036:1 |
| Erreur / fond erreur | #9c2f26 / #fff2f0 | 6,745:1 |
| Erreur / blanc | #9c2f26 / #ffffff | 7,373:1 |
| Erreur / écran | #9c2f26 / #f4f7f6 | 6,840:1 |
| Légende position réelle / blanc | #2563eb / #ffffff | 5,169:1 |
| Légende position démo / blanc | #b45309 / #ffffff | 5,022:1 |
| Texte / fond d'attente de carte | #4c625e / #edf2f0 | 5,771:1 |
| Repère réel / fond d'attente | #2563eb / #edf2f0 | 4,568:1 |
| Repère démo / fond d'attente | #b45309 / #edf2f0 | 4,438:1 |
| Pharmacie / fond d'attente | #176b58 / #edf2f0 | 5,658:1 |
| Tracé / contour blanc | #176b58 / #ffffff | 6,402:1 |

Les couleurs des repères réel/pharmacie et démo/pharmacie ont respectivement
des rapports de **1,239:1** et **1,275:1** : la couleur seule ne suffit pas à
garantir leur distinction. Les libellés existants sont conservés. Les couleurs
des tuiles et les repères natifs varient selon le fournisseur et le téléphone :
ces tableaux ne prouvent pas leur contraste sur toutes les cartes. Le contour
blanc du tracé apporte un contraste local fixe, sans changer son chemin.

Depuis `mobile/`, `node --test src/theme.test.cjs` recalcule ces rapports et
vérifie les contraintes de disposition. Les tests existants restent inchangés.
La vérification de structure à 320 dp (retour des boutons à la ligne, absence de
troncature forcée, hauteurs extensibles) n'est pas une mesure de rendu natif.
À vérifier sur téléphone dans Expo Go : petite largeur, police système à 200 %
et au maximum disponible, noms/adresses/liens longs, tous les états, défilement
complet, cibles tactiles, TalkBack/VoiceOver et repères sur fonds de carte variés.
Utiliser les données fictives de la démo isolée et ne lancer aucun appel réel.
Le mode sombre et l'arabe/RTL restent dans l'étape e, sans activation ici.

## Fichiers partagés et pull requests

Prévenir l'équipe avant de modifier `main.py`, l'accueil, le layout, les types
API, les dépendances et leur verrouillage, les modules communs, Compose ou les
documents de référence. Faire de petites pull requests et demander une relecture.
Coordonner les mises à jour de versions pour limiter les conflits Git.

Les chemins racine `confirm/` et `zones/` regroupent les consommateurs et calculs
de Slice B ; les commandes correspondantes sont documentées dans
`docs/slice-b.md`. Ne pas déplacer les scripts `load/`, les SQL ou les démos sans
accord : leurs chemins sont utilisés par les commandes, les tests et leurs garde-fous.
La configuration personnelle reste dans les fichiers ignorés. Les variables
`EXPO_PUBLIC_*` sont visibles dans l'application : aucun secret dedans.

## Évolutions SQL

La démo OSM est décrite dans [demo-realistic.md](demo-realistic.md). Son pilote
utilise uniquement 01/03/05/06/08/09 sur une base vide dédiée ; jamais 02/04/07 ni le
Compose habituel. L'import strict reste dans load/import_osm.py ; le pilote
réutilise duty_message/send du simulateur sans changer le consommateur.
Les téléchargements datés restent dans .local-demo/, ignoré, sans donnée OSM
réelle dans Git. Les tests utilisent leur propre projet réservé et un JSON fictif.
Le calendrier est reproductible par date UTC, couvre trois jours et nécessite
un renouvellement. Aucun changement de schéma, API ou mobile dans ce lot ;
provenance et affichage restent à décider avant présentation comme service réel.

1. Annoncer le changement à l'équipe avant de le réaliser.
2. Convenir du prochain numéro et créer un **nouveau fichier numéroté** dans `sql/`.
3. Ne jamais modifier, déplacer ou renommer les anciens SQL.
4. Mettre à jour `docs/data-contract.md` dans la même pull request.

Le seed complet est destructif. Une migration d'une installation existante se
fait séparément, avec conservation des données ; suivre le README.

## Changer cette architecture

Discuter le changement avec l'équipe et mettre à jour ce document dans la même
pull request. L'API commune regroupe `/health`, nearest, le trajet OSRM, les
confirmations, l'état des pharmacies et la couverture. L'application Expo Router
contient l'accueil, le résultat, l'état des pharmacies et la carte de couverture.
Les confirmations sont disponibles depuis la fiche nearest et l'écran de statut.
Le thème, le client HTTP, les dépendances et la navigation restent partagés.
Les fichiers communs concernés par b2 sont le hook `useLocation` et son test,
l'accueil, la configuration Expo, les dépendances/verrouillage et la documentation.
La dépendance ajoutée pour b2 est `expo-location`, installée avec Expo ;
l'override transitive `react-dom` aligne son peer avec la version React du SDK.
Le mode démo de `tests/test_nearest.py` accepte un hôte/port explicite pour
l'essai téléphone sur base jetable et désactive les logs d'accès ; les cas de test
et leurs garde-fous sont conservés. La configuration native du projet ne demande
aucune localisation en arrière-plan Android/iOS ; Expo Go garde sa configuration
native propre, à vérifier sur appareil.
Les documents communs README et architecture sont actualisés pour c1.
L'option `--demo-phone` de `tests/test_nearest.py` est réservée au mode démo :
elle place un numéro explicitement fictif sur le premier résultat de la base
jetable, avec vérification de propriété avant écriture. Sans cette option,
comportement et cas de test existants sont conservés.
Les fichiers communs concernés par c2 sont le composant de carte et sa logique,
le verrouillage et les dépendances mobiles, ainsi que README et architecture.
La seule nouvelle dépendance directe de c2 est `react-native-maps`, installée
avec Expo. Le test de confidentialité est adapté explicitement à `origin`
temporaire ; les interdictions de stockage/log/navigation avec la position
utilisateur restent vérifiées. La clé et la configuration d'un futur build
Android sont uniquement documentées, sans modification d'`app.config.ts`.
Les fichiers partagés concernés par c3 sont `main.py`, `config.py`, le client et
les types API, la carte et sa géométrie, les documents et le commentaire de
`requirements.txt`. Aucun paquet/version supplémentaire, SQL ou Docker modifié.
