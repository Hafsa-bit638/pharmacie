# Night Pharmacy Finder

Une API FastAPI et une application mobile React Native, Expo et TypeScript pour
les trois slices. L'API propose `GET /health`, la recherche nearest et les trajets
de la Slice C, ainsi que les confirmations et la couverture de la Slice B. Le
mobile recherche depuis la position actuelle, demandée au clic,
ou depuis une position de démo choisie explicitement. Il affiche la première
pharmacie et conserve jusqu'à trois résultats en mémoire. c1 ajoute l'ouverture
du composeur et d'un itinéraire externe Google Maps ; c2 ajoute une carte d'aperçu
avec la liaison à vol d'oiseau entre la position de recherche et la pharmacie.
c3 calcule séparément un trajet voiture OSRM et garde cette liaison en repli.
Le contrôle `/health` ne vérifie ni PostgreSQL ni Kafka et ne nécessite pas Docker.

**Avant de contribuer, lire [l'architecture commune](docs/architecture.md)**,
le [brief](docs/saydaliya.md) et le [contrat de données](docs/data-contract.md).
Les fichiers prévus dans l'architecture ne doivent pas être créés à l'avance.

## Prérequis

- Python 3.12 ou plus récent ; socle vérifié avec Python 3.14.
- Node.js 22 à partir de 22.13, ou Node.js 24 à partir de 24.3, et npm.
  Node 20 ne convient pas au SDK Expo 58 retenu.
- Pour le mobile : téléphone avec Expo Go compatible SDK 58, ou émulateur Android.
- Docker Desktop/Compose seulement pour les scripts de données et les tests Step 0.

Versions mobiles : Expo SDK 58, React 19.3 et React Native 0.88.
Installation et contrôles effectués avec Node 22.23.5 et Python 3.14.
`mobile/package-lock.json` verrouille les versions installées : utiliser `npm ci`
après un clone. Les dépendances FastAPI, Uvicorn et HTTPX2 sont fixées dans
`requirements.txt` ; les deux dépendances historiques gardent leurs règles actuelles.
`expo-location` 58.0.23 a été ajouté avec `npx expo install expo-location`.
L'override `react-dom: 19.3.0` aligne cette dépendance transitive d'Expo Router
avec React 19.3.0 : npm proposait 19.3.1, dont le peer React était incompatible.
Il n'ajoute pas de fonctionnalité web.

## Lancer le socle après un clone

Commandes PowerShell depuis la racine du dépôt. Choisir un port libre si 8000
ou le port Metro 8081 sont déjà occupés ; ne pas arrêter un service existant.

Terminal 1, environnement local et API :

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

`GET http://localhost:8000/health` doit répondre `{"status":"ok"}` avec HTTP 200.
La recherche est décrite ci-dessous. Les endpoints `/docs` et `/openapi.json`
restent désactivés.
Arrêter ce processus avec Ctrl+C.

La Slice B est intégrée à cette même API : `POST /confirmations`,
`GET /open-now`, `GET /confirmations/recent` et `GET /coverage`. Son écran
**État des pharmacies** et sa carte **Couverture de garde** sont accessibles
depuis l'accueil mobile. La documentation détaillée est dans
[docs/slice-b.md](docs/slice-b.md).

Terminal 2, mobile :

```powershell
cd mobile
npm ci
Copy-Item .env.example .env.local
# Adapter EXPO_PUBLIC_API_URL dans .env.local avant de continuer.
npm start
```

Copier le fichier seulement lors de la première installation ; ne pas écraser
une configuration locale existante. Aucun secret dans `EXPO_PUBLIC_*` : ces
valeurs sont visibles dans l'application. `.env.local` est ignoré par Git ;
`.env.example` est partagé.

### Adresse API et Android

| Appareil | Valeur de `EXPO_PUBLIC_API_URL` |
|---|---|
| Téléphone Android | `http://<IP_LAN_DU_PC>:8000` sur le même réseau privé |
| Émulateur Android Studio standard | `http://10.0.2.2:8000` |
| Client exécuté sur le PC | `http://localhost:8000` |

`localhost` sur un téléphone désigne le téléphone. Aucune IP personnelle ne doit
être enregistrée dans Git. Si le port API change, modifier aussi `.env.local`.
Le tunnel Expo de Metro ne rend pas automatiquement l'API accessible.

L'API écoute en boucle locale par défaut. Pour un essai mobile sur réseau privé,
relancer explicitement son propre processus avec `--host 0.0.0.0` à la place de
`--host 127.0.0.1`. Aucun réglage automatique du pare-feu n'est effectué.

Sur téléphone : installer Expo Go compatible, lancer `npm start`, scanner le QR
code et appuyer sur **Trouver la pharmacie la plus proche**. Sur émulateur : installer Android Studio,
configurer le SDK et démarrer un appareil virtuel, puis lancer `npm run android`.
Attendu : une fiche indique nom, adresse, téléphone ou « non disponible », et
distance à vol d'oiseau. API arrêtée ou adresse incorrecte : un message dédié
apparaît. Le délai de la requête est limité à huit secondes.
Après changement de `EXPO_PUBLIC_API_URL` dans `.env.local`, un **rechargement
complet** d'Expo Go est requis, pas seulement Fast Refresh. Redémarrer Metro
n'est normalement pas nécessaire ; en cas de doute, Ctrl+C puis
`npm start -- --clear`, et recharger l'application. Ces valeurs sont intégrées
au bundle ; modifier la variable ne change pas un bundle déjà exporté.

Une connexion LAN peut nécessiter que le pare-feu autorise Python et Metro sur
le réseau privé ; vérifier cela manuellement avec l'équipe, sans désactiver le
pare-feu. **Le HTTP local n'est pas chiffré** : les coordonnées sont dans l'URL
GET et sont visibles sur le réseau et dans les outils d'inspection réseau.
Les commandes Uvicorn utilisent `--no-access-log` pour ne pas journaliser ces URL.
Un serveur déjà lancé doit être relancé avec cette option avant un essai GPS ;
l'application ne peut pas désactiver les journaux d'un serveur ou proxy externe.
Les messages d'erreur applicatifs ne reprennent ni URL ni erreurs natives brutes.
HTTP est réservé au développement sur réseau privé. Une future version installable doit
être configurée et testée pour sa politique HTTP/HTTPS ; ce socle ne génère aucun
projet natif ni build installable. Si Expo Go ne prend pas en charge le SDK,
utiliser un client compatible ou convenir d'un development build avec l'équipe.

Pour iOS, un téléphone peut utiliser un Expo Go compatible. Le simulateur exige
macOS et Xcode ; un build installable demande une configuration de signature Apple
et un environnement de build adapté. Aucun lancement Android/iOS n'est garanti
par le seul démarrage de Metro : il faut vérifier sur un appareil.

## Lancer toute l'application : un seul `docker compose up`

```powershell
docker compose up --build
```

Cette commande démarre **tout le serveur** :

| Service | Rôle | Port |
|---|---|---|
| `db` | PostgreSQL + PostGIS | 5432 |
| `kafka` + `kafka-init` | Kafka et ses topics `duty-rota`, `confirmations` | 9092 |
| `db-init` | crée le schéma et les données de démonstration **la première fois** ; ensuite il applique seulement les migrations 08/09 et ne supprime jamais rien | — |
| `api` | l'API FastAPI | 8001 |
| `confirm-consumer` | écrit les signalements « ouverte / fermée » de Kafka dans la base | — |
| `duty-consumer` | écrit les gardes (topic `duty-rota`) dans la base | — |

Le premier démarrage construit l'image Python et télécharge PostGIS et Kafka : quelques
minutes. Attendez que `docker compose ps` montre `api` en `healthy`, puis
`http://localhost:8001/health` doit répondre `{"status":"ok"}`.

L'application mobile reste sur votre machine (Expo, il lui faut le réseau local) :
`python scripts/dev.py mobile` (sous Windows : `py -3.13 scripts/dev.py mobile`).

- **Voir les signalements arriver** : `docker compose logs -f confirm-consumer` affiche
  `stored ... reported open` à chaque clic.
- **Arrêter** : `docker compose down` (les données sont conservées).
- **Repartir de zéro** : `docker compose down -v` puis `docker compose up --build`
  (`-v` supprime aussi le volume de la base).
- **Variables** (PowerShell : `$env:DEMO_MODE='0'; docker compose up --build -d`) :
  `DEMO_MODE` (1 par défaut ; 0 = la vérification de position est toujours exigée),
  `CONFIRM_GEOFENCE_M` (300), `API_PORT`, `POSTGRES_PORT`, `KAFKA_PORT`.
- **Mode « plusieurs terminaux »** (API et consumer lancés depuis Python sur votre
  machine, pratique pour déboguer) : voir [run_all.txt](run_all.txt). Ne lancez pas les
  deux modes ensemble : ils utilisent les mêmes ports.

## Fonctionnalités de cette version

**Quorum anti-abus.** Un seul signalement « fermée » ne retire plus une pharmacie : il en
faut **2 de personnes différentes** (réglage `closed_quorum` de la table `app_settings`).
Chaque personne a une voix, son dernier signalement des 60 dernières minutes ; l'app envoie
un identifiant anonyme `reporter_id` (aléatoire, sans donnée personnelle). Tant que le
quorum n'est pas atteint, la fiche affiche « Une personne a signalé cette pharmacie fermée
récemment ». Démo seul : `docker compose exec db psql -U pharma -d pharmacy -c "UPDATE app_settings SET value = 1 WHERE key = 'closed_quorum'"`
(le quorum de 1 est exactement l'ancienne règle). Règle complète :
[data-contract.md](docs/data-contract.md).

**Confirmation géolocalisée, avec interrupteur de démo.** Sur l'écran résultat, l'interrupteur
« Vérification de position (démo) » demande au serveur de vérifier, avec PostGIS
(`ST_Distance`), que vous êtes à moins de `CONFIRM_GEOFENCE_M` mètres de la pharmacie.
Désactivé (par défaut), le signalement passe sans contrôle : la démo marche n'importe où.
Un pop-up annonce « Signalement vérifié » (avec la distance), « Signalement refusé » (« Vous
êtes à 4,81 km de la pharmacie… ») ou « Position nécessaire ». **L'interrupteur n'existe que
pour la démonstration** : avec `DEMO_MODE=0` le serveur impose toujours la vérification, quoi
que dise le téléphone. La position sert uniquement au calcul de la distance (jamais stockée,
journalisée ni envoyée dans Kafka).

**Couverture par arrondissement.** L'écran carte liste, du moins couvert au plus couvert,
le pourcentage de chaque arrondissement à moins de 3 km d'une pharmacie ouverte
(`GET /coverage/districts`, `python zones/districts.py`). **Attention : les 16 zones fournies
sont approximatives** (diagramme de Voronoï autour d'un centre par arrondissement,
`sql/09_districts.sql`), pas les limites officielles. Pour charger les vraies limites :
`python zones/import_districts.py arrondissements.geojson --name-field name`.

**Zones à renforcer.** Les pharmacies à mettre de garde en priorité pour couvrir le plus de
zones non couvertes (`GET /coverage/reinforcements`, `python zones/reinforce.py`) : choix glouton
du « maximum de couverture », calculé par PostGIS. Elles apparaissent en bleu sur la carte, avec le gain de
couverture de chacune.

**Partage WhatsApp.** Le bouton « Partager sur WhatsApp » de la fiche ouvre
`https://wa.me/?text=…` avec le nom, la distance, l'adresse et un lien d'itinéraire Google Maps.

### Scénario de démonstration (5 minutes)

1. `docker compose up --build`, puis `python scripts/dev.py mobile` et Expo Go.
2. Accueil → « Utiliser la position de démo » : la pharmacie la plus proche s'affiche
   (la pharmacie 4 est déjà masquée par deux signalements « fermée » du jeu de données ; si vous avez
   déjà fait des essais, la pharmacie affichée peut différer : adaptez le numéro de l'étape 3).
3. **Quorum** : avec la position de démo et les données de départ, la pharmacie affichée est la n°8 (Pharmacie Centre Ville).
   Appuyez sur « Elle est fermée » → la fiche montre l'avertissement (1 personne). Deuxième
   personne, depuis le PC :
   `.\.venv\Scripts\python.exe confirm/simulator.py send --pharmacy 8 --status closed --reporter demo-user-2`
   → après quelques secondes et un nouveau rafraîchissement, la pharmacie disparaît.
4. **Géorepérage refusé** : activez l'interrupteur, appuyez sur « Elle est ouverte » → pop-up
   « Signalement refusé » (vous êtes loin de la pharmacie).
5. **Géorepérage accepté, sans bouger** (PowerShell, coordonnées exactes de la pharmacie 1) :
   ```powershell
   $body = @{ pharmacy_id = 1; status = 'open'; reporter_id = 'demo-user-3'; verify_location = $true; latitude = 33.589; longitude = -7.635 } | ConvertTo-Json
   Invoke-RestMethod -Method Post -Uri http://localhost:8001/confirmations -ContentType 'application/json' -Body $body
   ```
   La réponse contient `verified = True` et `distance_m`. Avec `latitude = 33.634` (5 km plus loin) : erreur 403 `too_far`.
6. **Couverture** : « Afficher la carte de couverture » → arrondissements et zones à renforcer.
   En ligne de commande : `docker compose exec api python zones/reinforce.py --count 3`.
7. **WhatsApp** : « Partager sur WhatsApp » sur la fiche.

### Tests de cette version

- Python sans base : `python -B -m unittest tests.test_geofence_api tests.test_reporter_id tests.test_zones_districts tests.test_slice_b_api tests.test_routes tests.test_api tests.test_coverage`
- Python sur une vraie base PostGIS (transaction annulée, rien n'est modifié) :
  `PHARMACY_TEST_DATABASE_URL=postgresql://pharma:pharma@localhost:5432/pharmacy python -B -m unittest tests.test_quorum tests.test_zones_districts -v`
- Mobile : `cd mobile && npm test` puis `npm run typecheck`.

## Contrôles du socle

Depuis la racine :

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_api.py -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_routes.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_slice_b_api.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_coverage.py -v
.\.venv\Scripts\python.exe -m pip check
```

Depuis `mobile/` :

```powershell
npm run typecheck
npm run check:expo
npx expo-doctor
node --test src/features/confirmations/confirmations.test.cjs src/features/nearest/nearest.test.cjs src/hooks/useLocation.test.cjs src/features/nearest/externalActions.test.cjs src/components/mapGeometry.test.cjs src/features/nearest/route.test.cjs
npx expo export --platform android --output-dir .expo/c3-android --max-workers 2
```

`npm run check:expo` vérifie les versions attendues par le SDK, sans les corriger.
Pour ajouter une bibliothèque native Expo, utiliser `npx expo install <paquet>`
et inclure le fichier de verrouillage dans la pull request. Un contrôle de
compatibilité réussi ne remplace pas un essai Android/iOS.

## Mobile b2 — position actuelle et premier résultat

La seule position de démonstration du code mobile est définie dans
`mobile/src/features/nearest/SearchProvider.tsx` : latitude **33.59**, longitude
**-7.62**. Elle est utilisée uniquement avec le bouton **Utiliser la position de
démo** et indiquée sur le résultat. Le bouton principal demande la position
actuelle avec `expo-location`, seulement pendant l'utilisation. Aucun accès en
arrière-plan, aucune dernière position connue utilisée comme secours silencieux.
La recherche appelle exclusivement
`GET /api/pharmacies/nearest` avec `filter=open`, via le client HTTP commun.

Le hook commun `mobile/src/hooks/useLocation.ts` relit permission et services
à chaque tentative. Il distingue permission refusée, permission bloquée,
localisation désactivée, position indisponible et délai dépassé. Les **15 secondes
commencent après la réponse à la permission**, pendant le contrôle des services
et l'acquisition ; l'appel API a ensuite son propre délai de huit secondes.
Une réponse GPS tardive est ignorée et Réessayer reste possible. Les réglages
sont proposés si la permission est bloquée ; leur ouverture peut échouer et
affiche alors une instruction manuelle. Après leur retour, appuyer sur Réessayer,
sans redémarrer l'application. Aucun passage automatique à la démo.

L'écran précise la source et la qualité : permission approximative Android/iOS
ou précision supérieure à 100 m = avertissement ; précision absente ou invalide
= « Précision inconnue ». La position réelle n'est ni persistée ni écrite dans
les logs applicatifs. Depuis c2, la session garde aussi les coordonnées utilisées
par la **recherche réussie**, uniquement en mémoire pour la carte (`origin`).
Elles sont absentes pendant l'acquisition et l'appel API, après un échec ou une
liste vide, puis effacées à la nouvelle recherche ou à la fermeture de session.
Aucun historique, stockage persistant ou paramètre de route Expo contenant cette
position. Le bouton Naviguer transmet toujours seulement la destination pharmacie.

Le provider conserve la session en mémoire et empêche les acquisitions/requêtes simultanées.
Chaque nouvelle recherche efface immédiatement les anciens résultats, dès la
demande de localisation. Un échec
ne conserve aucune ancienne fiche. Une liste vide est un état normal, pas une
erreur. Le bouton Réessayer réutilise la même page et la même session. La route
`result` ouverte sans recherche en mémoire propose un retour à l'accueil.
L'accueil utilise un verrou immédiat et `router.navigate`, pas des `push` répétés.
Recharger complètement l'application efface cette session.

Le mobile distingue : URL absente, URL invalide, serveur injoignable, délai
dépassé et HTTP 503. Les tests Node exercent le client HTTP et cette session,
dont un vrai délai HTTP de huit secondes et un vrai délai GPS de quinze secondes
avec fournisseur simulé. Permissions, réglages, services, précision, résultats
tardifs et démo sont simulés ; ces tests n'exécutent pas
les gestes, la navigation native ni le rendu sur téléphone.

La configuration native obtenue avec `npx expo config --type introspect --json`
est contrôlée sans créer de dossiers `android/` ou `ios/`. Android ne reçoit que
les permissions de localisation coarse/fine ; background, foreground service et
activité physique sont bloqués. iOS ne déclare que l'usage « pendant
l'utilisation », sans clés Always ni mode background/location. Expo Go utilise
ses propres permissions natives : cette vérification du projet ne remplace pas
un essai du client Go ou d'une future application installable.

### Essai sur téléphone avec quatre pharmacies jetables

Ce protocole n'insère rien dans la base personnelle. Il réutilise le projet
protégé des tests nearest, avec PostGIS en tmpfs et quatre pharmacies fictives.
Ne pas lancer le seed du projet ni les scripts `demo/` pour cet essai.

1. Démarrer Docker Desktop. Depuis la racine, dans un terminal dédié :

   ```powershell
   .\.venv\Scripts\python.exe -B tests/test_nearest.py --demo --duration 600 --api-host 0.0.0.0 --api-port 8000
   ```

   Le lanceur démarre Uvicorn sur `0.0.0.0:8000` avec `--no-access-log` et définit `DATABASE_URL`
   **uniquement dans ce processus API**, vers sa base isolée. Le mot de passe
   temporaire est généré à l'exécution ; aucun identifiant personnel dans Git.
   Si 8000 est occupé, le lanceur refuse : il n'arrête aucun processus existant.
   Choisir par exemple 8001 et adapter également l'URL mobile, ou arrêter
   soi-même son ancien processus API. Les options réseau n'affectent pas les tests
   normaux et leur API demeure en boucle locale par défaut.

2. Téléphone et PC sur le même réseau privé. Depuis le navigateur du téléphone,
   ouvrir `http://<IP_LAN_DU_PC>:8000/health` : attendu `{"status":"ok"}`.
   Le pare-feu n'est pas modifié par le projet. En cas de blocage, faire vérifier
   les autorisations de Python/Metro sur le réseau privé ; ne pas le désactiver.

3. Dans `mobile/.env.local`, conserver uniquement l'adresse adaptée au poste :

   ```dotenv
   EXPO_PUBLIC_API_URL=http://<IP_LAN_DU_PC>:8000
   ```

   `DATABASE_URL` reste côté serveur, jamais dans le mobile. L'IP personnelle
   reste dans le fichier ignoré. Pour une API démarrée manuellement sur une base
   déjà prête, le terminal serveur doit définir lui-même `DATABASE_URL` comme
   indiqué dans la section API ; cela ne crée pas de données de démonstration.

4. Dans un autre terminal :

   ```powershell
   cd mobile
   npm ci
   npm start -- --clear
   ```

   Scanner le QR code dans Expo Go compatible SDK 58. Au démarrage, aucune demande
   de localisation. Appuyer sur le bouton principal, autoriser la localisation
   pendant l'utilisation et vérifier la source et la précision affichées.
   Deux appuis rapides ne doivent ouvrir qu'une page et une recherche.

5. Choisir explicitement **Utiliser la position de démo**. Attendu :
   **NEAREST DEMO 1**, adresse fictive, téléphone « non disponible »,
   environ **1,11 km à vol d'oiseau**. Les trois IDs conservés sont `[1,2,3]` ;
   seule la première fiche est affichée. Revenir à l'accueil et refaire une
   recherche ; vérifier qu'aucune ancienne fiche ne reste visible pendant l'attente.
   Pour le cas sans session, ouvrir à froid le lien Expo Go
   `exp://<IP_LAN_DU_PC>:8081/--/result` (adapter le port Metro indiqué par Expo).
   Le chemin `/--/result` ouvre directement la route ; le retour à l'accueil
   doit être proposé. Le schéma personnalisé de l'app ne remplace pas `exp://`
   dans Expo Go. Le démarrage à froid et ce lien restent à vérifier sur appareil.

   Avec la position réelle, les distances et le premier résultat dépendent du
   lieu du téléphone : les quatre pharmacies fictives restent à Casablanca.

   Vérifier aussi sur le téléphone (non validé par les tests Node) :
   - Refuser la permission : message dédié, aucune démo automatique. Si elle
     est bloquée, ouvrir les réglages de l'application/Expo Go, autoriser,
     revenir puis Réessayer sans redémarrer. Si l'ouverture échoue, suivre
     l'instruction d'ouverture manuelle.
   - Désactiver la localisation du téléphone : message dédié ; la réactiver
     puis Réessayer. Choisir une autorisation approximative si proposée et
     vérifier l'avertissement ; une précision inconnue ne doit pas être dite précise.
   - Attendre avant de répondre à la permission : cela ne consomme pas les
     quinze secondes. Une acquisition lente doit permettre Réessayer après le
     délai, sans ancien résultat. Le délai, l'indisponibilité et les réponses
     tardives sont simulés automatiquement ; leur reproduction naturelle sur
     un téléphone n'est pas garantie, ne pas les déclarer validés sans observation.
   - Tester le bouton de démo même après un refus, puis « Utiliser ma position ».

6. À la fin des dix minutes ou avec Ctrl+C, le lanceur arrête uniquement son API
   et retire uniquement son projet de données jetable. Pour tester « API
   inaccessible », réessayer dans l'app après l'arrêt. La liste vide, le 503,
   l'URL absente et le délai sont aussi couverts par les tests automatisés ;
   leur rendu et les gestes restent à vérifier sur téléphone.

**HTTP et Expo Go :** l'application utilise `fetch` et accepte HTTP/HTTPS pour
son URL configurée. Le manifeste Android d'Expo Go consulté autorise le trafic
HTTP ; aucun plugin ni dépendance native n'est ajouté pour cela. `app.config.ts`
ne remplace pas le manifeste de l'application Expo Go installée. Le Wi-Fi, les
permissions locales et le comportement du téléphone doivent encore être testés
avec ce protocole ; un test Node ou un bundle Android ne les valide pas.
Une future version installable aura sa propre politique HTTP/HTTPS à vérifier.

Références : [variables Expo et rechargement](https://docs.expo.dev/guides/environment-variables/),
[navigation Expo Router](https://docs.expo.dev/router/basics/navigation/),
[localisation Expo](https://docs.expo.dev/versions/latest/sdk/location/),
[manifeste officiel Expo Go](https://github.com/expo/expo/blob/main/template-files/android/AndroidManifest.xml).

## Mobile c1 — Appeler et Naviguer

La fiche propose deux actions, définies dans
`mobile/src/features/nearest/externalActions.ts`. Aucune nouvelle dépendance ni
permission d'appel direct n'est ajoutée.

- **Appeler** ouvre `tel:<numéro>` dans le composeur ; l'application ne lance
  aucun appel automatiquement. Numéro absent, vide ou composé d'espaces : bouton
  désactivé. Les séparateurs usuels sont retirés du lien ; une valeur contenant
  un autre schéma, une commande USSD ou des paramètres est refusée.
- **Naviguer** ouvre
  `https://www.google.com/maps/dir/?api=1&destination=<latitude>%2C<longitude>`.
  L'ordre est **latitude,longitude** ; la virgule est encodée avec
  `URLSearchParams`. Seules les coordonnées de la pharmacie sont transmises,
  sans origine, clé API, temps de trajet ou mode de déplacement imposé. Le lien
  ouvre Google Maps ou son site dans le navigateur selon l'appareil. L'application
  affiche seulement la distance à vol d'oiseau, sans calcul routier intégré.
- Une ouverture refusée affiche un message fixe, puis le numéro ou le lien
  complet dans un texte sélectionnable. Appuyer longuement pour copier. Un nouvel
  essai efface ce message ; un nouveau résultat a son propre état d'actions.
  Les doubles appuis sont bloqués pendant l'ouverture. Les boutons sont libérés
  au succès, à l'échec ou au retour dans l'application ; une réponse tardive de
  l'ancienne ouverture ne bloque pas la suivante.

### Essai c1 sur téléphone, sans écrire dans sa base

Après avoir démarré Docker Desktop, depuis la racine :

```powershell
# Option explicite : numéro fictif seulement sur la première pharmacie de démo.
.\.venv\Scripts\python.exe -B tests/test_nearest.py --demo --demo-phone --duration 600 --api-host 0.0.0.0 --api-port 8001
```

`--demo-phone` ne fonctionne qu'avec `--demo`. Le lanceur vérifie son projet
protégé et l'identité de sa base jetable avant toute écriture : **NEAREST DEMO 1**
reçoit `0000000000`, les trois autres sont sans téléphone. Les gardes et les
coordonnées ne changent pas. Depuis la position de démo, cette pharmacie reste
le premier résultat, à environ 1,11 km. Sans l'option, le comportement historique
est conservé : première pharmacie sans téléphone, numéros fictifs sur 2 et 4.
Les cas de test existants et les données personnelles ne sont pas modifiés.

1. Garder le terminal ouvert. Si 8001 est occupé, choisir un port libre ; aucun
   processus existant ne sera arrêté. Dans `mobile/.env.local`, définir
   `EXPO_PUBLIC_API_URL=http://<IP_LAN_DU_PC>:8001`, puis ouvrir `/health` depuis
   le navigateur du téléphone sur le même réseau privé. HTTP local non chiffré ;
   le lanceur garde les logs d'accès désactivés.
2. Depuis `mobile/`, lancer `npm start -- --clear` (arrêter son ancien Metro avec
   Ctrl+C si nécessaire), recharger Expo Go compatible SDK 58, puis choisir
   **Utiliser la position de démo**, pas le bouton de position actuelle.
3. Attendu : **NEAREST DEMO 1**, `0000000000` signalé comme fictif, Appeler actif.
   Appuyer sur Appeler, vérifier seulement l'ouverture du composeur, puis revenir
   à l'application. **Ne jamais appuyer sur le bouton qui lance l'appel.**
   Répéter pour vérifier que l'action reste disponible après le retour.
4. Appuyer sur Naviguer : vérifier la destination **33.6,-7.62**. Selon le système,
   Maps ou le navigateur affiche l'itinéraire. Revenir et réessayer. En absence de
   Maps, le lien HTTPS peut utiliser le navigateur ; si aucun gestionnaire ne
   l'ouvre, le lien doit rester sélectionnable dans la fiche.
5. Pour le téléphone absent : arrêter uniquement ce lanceur avec Ctrl+C, attendre
   son nettoyage, puis relancer **la même commande sans `--demo-phone`**. Refaire
   une recherche de démo : téléphone « non disponible », Appeler désactivé,
   Naviguer actif. Une ancienne erreur ne doit pas rester sur la nouvelle fiche.
6. Les erreurs d'ouverture et réponses tardives sont couvertes par un ouvreur
   simulé dans les tests Node, sans ouverture native ni appel réel. Leur rendu,
   la sélection du texte et les retours Android/iOS restent à observer sur le
   téléphone ; il n'est pas garanti de provoquer un échec naturel sur tout appareil.

La démo expire après dix minutes et retire uniquement ses propres ressources.
Les fichiers SQL, le Compose et la base habituelle ne participent pas à cet essai.
Un bundle Android n'est pas un APK et ne valide pas les applications externes.

Références : [Linking React Native](https://reactnative.dev/docs/linking),
[URL Google Maps universelle, sans clé API](https://developers.google.com/maps/documentation/urls/get-started).

## Mobile c2 — carte du résultat

`mobile/src/components/PharmacyMap.tsx` est partagé et reçoit des positions et
libellés en props, sans importer `nearest/` ni appeler l'API ou le GPS. A peut
le réutiliser pour une pharmacie sélectionnée. Aucun écran carte d'accueil ou
filtre mobile n'est ajouté. La seule nouvelle dépendance directe est
`react-native-maps` **1.29.11**, installée avec `npx expo install react-native-maps`.
Son type GeoJSON est une dépendance transitive conservée dans le verrouillage.

L'aperçu affiche la pharmacie en vert, la **position de démo en orange** ou la
**position de la recherche réelle en bleu**, avec des libellés distincts. Cette
dernière est un instantané, pas un suivi en direct. La ligne relie les deux points
à vol d'oiseau (géodésique), sans itinéraire routier ni temps de trajet.
Le cadrage prend des marges, limite le zoom pour les points proches et utilise
le petit arc autour de ±180° pour les longitudes. Les dimensions réelles du cadre
participent au calcul. Position absente/invalide, positions identiques ou limites
de projection aux pôles : message de repli sans tentative de rendu natif.

La carte est un aperçu **non interactif** : gestes de déplacement, rotation et
zoom désactivés, touches laissées au défilement de la fiche. Elle ne déclenche
pas de permission ni de nouvelle localisation (`showsUserLocation=false`).
Elle utilise les fonds Google sur Android et Apple Maps sur iOS : Internet et
les services du fournisseur restent nécessaires. Le SDK peut recevoir la zone
affichée et gérer son cache de tuiles ; l'application ne persiste pas les coordonnées.

Un import/rendu JavaScript en échec ou un chargement dépassant **15 secondes**
affiche un repli. **Réessayer la carte** remonte seulement la carte avec la même
position et le même résultat, sans nouvelle recherche API/GPS. La fiche et ses
boutons restent indépendants. Android attend `onMapLoaded` (tuiles rendues).
Apple Maps ne fournit pas cet événement dans cette version : `onMapReady` sert
de signal disponible, sans garantir le chargement de toutes les tuiles. Le bouton
reste donc visible même après ce signal, pour un fond resté vide. Une erreur
native fatale ne peut pas être récupérée par une frontière d'erreur React.

### Confidentialité et test modifié

Le test qui exigeait l'absence de coordonnées dans tout le snapshot de session
autorise désormais `origin` **uniquement pour le résultat courant en mémoire**,
car la carte doit montrer la position utilisée pour ce résultat. Il vérifie
son effacement et les réponses GPS tardives restent ignorées. Les contrôles
ajoutés interdisent les écritures de stockage et logs dans le flux applicatif,
testent l'absence d'origine utilisateur dans l'URL Google Maps et l'absence de
paramètres de position dans les routes Expo. Voir le diff exact :

```powershell
git diff -- mobile/src/hooks/useLocation.test.cjs
```

### Essai c2 sur téléphone — à effectuer, pas validé par un bundle

1. Démarrer Docker Desktop, puis depuis la racine :

   ```powershell
   .\.venv\Scripts\python.exe -B tests/test_nearest.py --demo --demo-phone --duration 600 --api-host 0.0.0.0 --api-port 8001
   ```

   Cette démo reste jetable. Si 8001 est occupé, choisir un port libre. Dans
   `mobile/.env.local`, mettre `EXPO_PUBLIC_API_URL=http://<IP_LAN_DU_PC>:8001`,
   et vérifier `/health` depuis le téléphone sur le même réseau privé.
2. Depuis `mobile/`, lancer `npm ci` pour installer la nouvelle bibliothèque,
   puis `npm start -- --clear`. Recharger Expo Go compatible SDK 58.
3. Choisir **Utiliser la position de démo** : premier résultat NEAREST DEMO 1,
   environ 1,11 km, repère orange à **33.59,-7.62**, pharmacie verte à
   **33.6,-7.62**, ligne et mention « à vol d'oiseau ». Les deux points doivent
   être visibles. Glisser verticalement sur la carte doit défiler la fiche.
4. Choisir **Utiliser ma position**, accorder la permission si nécessaire :
   repère bleu et libellé réel. La carte utilise cette recherche ; aucune
   ancienne position ne doit rester après un nouvel essai en échec. Le cadrage
   et la distance dépendent du lieu réel du téléphone, les pharmacies restent
   à Casablanca. Vérifier aussi Appeler/Naviguer et le retour dans l'application.
5. Appuyer sur **Réessayer la carte** : la fiche et sa distance restent les mêmes,
   aucun nouvel appel nearest ne doit être lancé. Si Internet est indisponible,
   un cache peut masquer la panne ; attendre un nouveau chargement ne garantit
   donc pas de provoquer un échec sur chaque appareil. En cas de repli observé,
   rétablir Internet puis réessayer seulement la carte. Les délais, points
   identiques/invalides et événements tardifs sont simulés par les tests Node ;
   les gestes et les tuiles réelles restent à vérifier sur Android/iOS.

### Future version Android installable — documentation seulement

Expo Go n'exige aucune clé propre au projet pour ce test. Pour une future APK/AAB,
l'équipe devra choisir `android.package`, son environnement de signature et :

- disposer d'un projet Google Cloud avec **Maps SDK for Android** activé et
  facturation configurée ; vérifier ensemble tarifs/quotas, sans supposer un coût ;
- fournir une clé restreinte à ce SDK et aux **package + SHA-1** des signatures
  utilisées (développement et/ou Google Play) ;
- injecter `GOOGLE_MAPS_ANDROID_API_KEY` depuis l'environnement de build privé,
  jamais une valeur réelle dans Git. Dans le futur `app.config.ts`, conserver
  les plugins existants et ajouter cette entrée au tableau `plugins` :

  ```typescript
  ['react-native-maps', {
    androidGoogleMapsApiKey: process.env.GOOGLE_MAPS_ANDROID_API_KEY,
  }]
  ```

- reconstruire l'application et tester sa carte, ses permissions et sa politique
  réseau HTTP/HTTPS. La clé sera embarquée côté client : les restrictions Google
  sont essentielles, une variable de build n'en fait pas un secret serveur.

Ce changement ne crée ni compte, ni facturation, ni clé, ni dossier natif,
ni configuration de build installable. `app.config.ts` reste inchangé.
Références : [Expo et react-native-maps](https://docs.expo.dev/versions/latest/sdk/map-view/),
[configuration Android officielle Google](https://developers.google.com/maps/documentation/android-sdk/get-api-key).

## Mobile c3 — trajet voiture OSRM

Après nearest, le mobile appelle uniquement notre **POST `/api/routes/driving`**
pour la pharmacie affichée. La fiche apparaît immédiatement et reste utilisable
pendant ce calcul indépendant. Le classement des pharmacies et le champ nearest
`distance_m` restent à vol d'oiseau ; c3 ne cherche pas le plus rapide des trois.

En succès, la fiche distingue distance **par la route**, durée estimée arrondie
en minutes **hors trafic temps réel**, et distance **à vol d'oiseau**. Pour moins
de 60 secondes positives, elle affiche « moins d'une minute ». OSRM fournit les
mètres, secondes et le tracé GeoJSON : aucune vitesse/durée n'est déduite de la
distance aérienne. La carte cadre tous les points du trajet, pas seulement ses
extrémités. Les points OSRM peuvent être recalés sur la voirie.

En cas d'absence de trajet, zone refusée, erreur ou délai dépassé : **Temps
indisponible**, ligne droite c2 et fiche conservée. **Réessayer le trajet** apparaît
uniquement dans cet état, jamais après un succès ; pendant le calcul, un indicateur
de chargement le remplace. Il fait une nouvelle demande seulement au clic ; **Réessayer la carte** ne refait aucun
appel OSRM. Sur 429, `Retry-After` bloque le réessai jusqu'à l'échéance ; le compte
à rebours ne lance aucune requête. Une nouvelle recherche annule l'ancienne via
AbortController, efface son tracé et ignore sa réponse tardive.

### Serveur et limites

`OSRM_BASE_URL`, variable du **backend uniquement**, vaut en développement
`https://router.project-osrm.org`. On peut la remplacer par une instance voiture
hébergée sans changer le code. Une valeur vide ou invalide désactive le calcul
avec un 503, sans contacter silencieusement le serveur public. Aucun compte,
clé, paiement ou autre dépendance n'est ajouté.

Le paquet exact est **`httpx2==2.16.2`**, déjà déclaré dans `requirements.txt` et
installé pour les tests FastAPI/Starlette. Il est désormais aussi utilisé côté
API pour OSRM. Les métadonnées locales FastAPI/Starlette le mentionnent dans
leurs extras standard/full ; ce n'est pas une dépendance automatique du FastAPI
minimal. Sa version reste inchangée. GeoJSON évite un décodeur polyline externe.

Le trajet accepte seulement des nombres finis dans le rectangle technique
**latitude 20 à 37 / longitude −18 à 0**, bornes incluses, et une séparation
**≤ 100 km à vol d'oiseau**. Ces limites sont vérifiées avant OSRM ; ce rectangle
n'est pas une délimitation administrative. Le reste du contrat nearest conserve
ses bornes WGS84 habituelles. La route calculée peut être plus longue que 100 km.

L'API adresse OSRM en **longitude,latitude**, profil voiture `driving`, avec
géométrie simplifiée, sans alternatives ni instructions pas à pas. Délai total
serveur : **3 s**, mobile : **5 s**. User-Agent identifiant le projet. Limiteur
commun à tous les clients du processus : **un départ/s**, une requête en cours,
pas de file ou relance automatique. Le 429 OSRM prolonge ce blocage.

Pour la démo publique : **une API partagée, un seul worker**, sans `--workers 2`
ni instances simultanées indépendantes. Le limiteur mémoire n'est pas distribué
entre plusieurs PC/processus. L'équipe doit se coordonner ou utiliser une
instance OSRM maîtrisée pour un autre déploiement. Le service public est réservé
à un usage raisonnable, non commercial, sans garantie de disponibilité.

### Confidentialité

Le POST trajet reçoit les positions dans son corps, jamais dans son URL. Ses
erreurs sont génériques et sans écho des entrées ; ses réponses ont
`Cache-Control: no-store`. Aucun stockage persistant/cache de trajets applicatif,
corps ou URL OSRM dans nos logs. Les logs HTTP du client sont filtrés pendant la
demande OSRM, même à DEBUG. Ne pas activer de journalisation des corps sur le
serveur/proxy/APM ; conserver les lancements Uvicorn avec `--no-access-log`.
La session mobile garde le résultat et la géométrie en mémoire seulement.

**Le tiers public reçoit l'origine et la destination dans l'URL de son API OSRM
et conserve des logs.** Notre code ne peut pas supprimer cette conservation
externe. L'application le signale et affiche les attributions OSM/OSRM et le lien
« Corriger la carte », sans coordonnées dans ces liens. Le GET nearest historique
transmet toujours latitude/longitude dans son URL, explicitement conservé par
l'équipe ; la nouvelle règle sans coordonnées dans l'URL s'applique au trajet.

### Tests automatiques et essai réel séparé

Les nouveaux tests `test_routes.py` remplacent OSRM par `httpx2.MockTransport`
et bloquent le vrai transport réseau. Les tests mobiles de trajet remplacent
`fetch` et les ouvertures natives. Les anciens tests nearest/localisation injectent
un résultat OSRM simulé. **Aucun test automatique ne contacte OSRM public.** Les
anciens tests HTTP/PostGIS continuent à utiliser seulement leurs services locaux
isolés ; ils ne prennent aucune position réelle sur un appareil.

L'essai suivant est **manuel**, volontairement séparé et non exécuté par l'agent.
Il envoie uniquement les coordonnées fictives de la démo au service public.
Après démarrage de Docker Desktop, depuis la racine :

```powershell
$env:OSRM_BASE_URL = 'https://router.project-osrm.org'
.\.venv\Scripts\python.exe -B tests/test_nearest.py --demo --demo-phone --duration 600 --api-host 0.0.0.0 --api-port 8001
```

Le lanceur configure `DATABASE_URL` pour sa base jetable, conserve les données
personnelles et refuse un port occupé. Aucun seed habituel n'est nécessaire.
Téléphone et PC sur réseau privé ; configurer `mobile/.env.local` avec
`EXPO_PUBLIC_API_URL=http://<IP_LAN_DU_PC>:8001`, vérifier `/health`, puis depuis
`mobile/` lancer `npm start -- --clear` et recharger Expo Go compatible SDK 58.

1. Choisir **Utiliser la position de démo**, pour NEAREST DEMO 1, plutôt qu'envoyer
   sa position réelle. Attendu : fiche immédiate, puis métriques/tracé routier
   si le service répond, ou « Temps indisponible » et ligne à vol d'oiseau sinon.
   Aucune distance ou durée chiffrée de route n'est promise à l'avance.
2. Vérifier la distinction des distances, l'arrondi en minutes, « hors trafic »
   et les attributions. Réessayer la carte doit garder le même trajet sans OSRM.
3. Si le temps est indisponible, utiliser **Réessayer le trajet** : un seul nouvel
   appel. Le bouton disparaît pendant la demande et après un succès, puis revient
   avec « Temps indisponible » si le nouvel essai échoue. Si 429, il reste bloqué pendant `Retry-After`, sans relance à
   l'expiration. Pour les scénarios de panne non reproductibles naturellement,
   se référer aux simulations, sans les déclarer testés sur téléphone.
4. Refaire une recherche pendant un calcul : aucun tracé tardif de l'ancienne
   recherche ne doit se superposer. Appeler/Naviguer et le défilement restent
   utilisables. Le numéro `0000000000` est fictif : ne pas lancer d'appel réel.

Pour un contrôle manuel de l'API depuis un autre terminal, sans coordonnées dans
l'URL, attendre au moins une seconde après une précédente demande :

```powershell
$routeBody = '{"origin":{"latitude":33.59,"longitude":-7.62},"destination":{"latitude":33.6,"longitude":-7.62}}'
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8001/api/routes/driving' -ContentType 'application/json' -Body $routeBody | Select-Object status,distance_m,duration_s
```

Cet appel réel est à lancer seulement par l'utilisateur. Ne pas le mettre dans
une boucle ou une suite de tests. Finir avec Ctrl+C dans le lanceur, qui retire
uniquement ses ressources ; la démo expire après dix minutes. Un essai avec la
position réelle est un choix distinct : il transmet ces données au tiers public.

Références : [contrat API détaillé](docs/api-contract.md),
[politique de démo OSRM](https://github.com/Project-OSRM/osrm-backend/wiki/Demo-server),
[opérateur : usage et conservation des logs](https://routing.openstreetmap.de/about.html),
[API et ordre des coordonnées](https://project-osrm.org/docs/v26.6.1/http.html).

## API nearest — Slice C, étape a

Contrat et champs JSON : [docs/api-contract.md](docs/api-contract.md).
Requête : `GET /api/pharmacies/nearest?lat=33.59&lon=-7.62&filter=open`.
Le filtre est `open` par défaut ; `24h` est également accepté. Trois résultats
au maximum, distance sphérique en mètres à vol d'oiseau, aucun temps de trajet.
L'API ne lit que `v_open_now`. Une liste vide donne HTTP 200 ; les entrées
invalides donnent 422 ; une base inaccessible ou non configurée donne 503.

Pour une base déjà prête, définir soi-même `DATABASE_URL` dans le terminal API
avant le lancement. Exemple avec les identifiants publics du développement local :

```powershell
$env:DATABASE_URL = 'postgresql://pharma:pharma@localhost:5432/pharmacy'
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Cette commande ne crée et ne réinitialise aucune donnée. L'API ouvre ses
connexions en lecture seule, avec fuseau UTC, délai de connexion de 3 secondes
et délai SQL de 5 secondes. Aucun `DATABASE_URL` par défaut dans le backend ;
`/health` continue de répondre même sans cette variable. Un fichier `.env` du
mobile ne configure pas le serveur Python.

### Compatibilité du CLI

`queries/nearest.sql` est un modèle partagé par l'API et `load/filters.py`.
Seules des expressions SQL constantes et autorisées sont insérées ; coordonnées
et limite sont liées comme paramètres psycopg.

L'API retourne la distance calculée par `geom <-> point` et utilise exactement
ce même opérateur sphérique pour le tri. Le CLI conserve son affichage historique
`ST_Distance(geom, point)` sur l'ellipsoïde, son tri `<->`, ses options et sa
limite par défaut de 10. Il peut donc afficher une distance légèrement différente
de celle de l'API pour la même pharmacie ; son propre comportement ne change pas.
Ces deux mesures ne sont pas des distances routières. Aucune règle open now
n'est recopiée dans Python ou dans le modèle de requête.

### Tests nearest et démonstration d'une minute

Docker Desktop doit être démarré. Le nouveau test crée son propre projet
`pharmacy-nearest-test-<12 caractères hex>`, sans utiliser le Compose racine.
PostGIS utilise uniquement un tmpfs, un port aléatoire sur 127.0.0.1 et un réseau
privé au projet. Aucun volume persistant, montage du dépôt ou Kafka.
Le `DATABASE_URL` hérité est ignoré ; seuls les accès à la base créée par le test
sont utilisés. Noms, labels et propriété des ressources sont vérifiés avant
l'initialisation et le nettoyage. Une collision provoque un refus.

```powershell
.\.venv\Scripts\python.exe -B tests/test_nearest.py
# Seulement les contrôles sans Docker (ne valide pas PostGIS ni la comparaison CLI) :
.\.venv\Scripts\python.exe -B tests/test_nearest.py --unit-only
```

La comparaison CLI utilise le fichier historique du socle `9e85672` et le fichier
courant, sur la même base isolée : sorties, sept colonnes, filtres, limites,
coordonnées, aide et plan EXPLAIN hors temps de mesure. Elle ne modifie pas les
anciens tests et ne contourne pas leur garde-fou `read_only`.

Démo, sans écrire dans sa base personnelle :

```powershell
.\.venv\Scripts\python.exe -B tests/test_nearest.py --demo --duration 60
```

Après l'initialisation, la démo fournit une API sur un port local libre et affiche
son adresse de base et les IDs attendus/obtenus des deux filtres. Les logs d'accès
sont désactivés et les URL contenant les coordonnées ne sont pas imprimées.
Ses quatre pharmacies sont uniquement dans sa base jetable :

| ID | Garde active | Téléphone | Attendu |
|---|---|---|---|
| 1 | 24 h | absent | premier résultat Open now et 24h |
| 2 | 12 h | fictif | deuxième résultat Open now |
| 3 | 12 h | absent | troisième résultat Open now |
| 4 | 24 h | fictif | hors des trois premiers Open now, deuxième en 24h |

Depuis `lat=33.59&lon=-7.62`, Open now retourne **[1, 2, 3]**, 24h **[1, 4]**.
Aucune autre garde ni confirmation n'est ajoutée dans cette démo. Depuis l'adresse
de base affichée, interroger `/api/pharmacies/nearest?lat=33.59&lon=-7.62&filter=open`
puis `filter=24h` pendant la minute ; vérifier les distances et les champs nullables. À la fin
ou avec Ctrl+C, seuls l'API temporaire et les ressources de ce test sont retirés.
On peut relancer la commande : elle crée un nouveau projet, pas des doublons.

## Données et Step 0 existants

Ces commandes sont indépendantes du socle API/mobile. L'import, le simulateur,
le consommateur duty-rota et les filtres CLI restent à leur emplacement actuel.

### Nouvelle installation de données

À utiliser seulement pour un nouveau projet de développement, sans données à
conserver. Le nom du projet Compose et ses volumes déterminent les données utilisées.

```powershell
docker compose up -d --wait --wait-timeout 180 db kafka
docker compose run --rm kafka-init
# DESTRUCTIF : efface les tables et leurs données, puis réinitialise la base.
docker compose --profile tools run --rm seed
```

Kafka-init crée `duty-rota` et `confirmations` si absents, avec trois partitions
et une réplication de un. Le seed exécute seulement les fichiers `sql/*.sql`
dans l'ordre alphabétique, de 01 à 07 actuellement, avec arrêt sur erreur SQL.
Il n'exécute ni `demo/`, ni les futures requêtes de `queries/`.

### Installation existante : migration 06 sans seed

Avant toute opération, identifier le projet Compose existant, les conteneurs et
les volumes PostgreSQL/Kafka, puis sauvegarder les données. Conserver le même nom
de projet et les volumes associés. Si l'installation n'est pas celle reconnue
par le Compose courant, ne pas démarrer un nouveau projet en supposant retrouver
ses données ; convenir de la migration avec l'équipe.

Pour une base initialisée par 01 à 05, appliquer seulement 06, après validation :

```powershell
Get-Content -Raw sql/06_open_now_without_is_24h.sql | docker compose exec -T db psql -U pharma -d pharmacy -v ON_ERROR_STOP=1
```

Ne pas relancer cette migration si elle est déjà appliquée. Elle remplace la vue
et supprime `is_24h`, sans réinitialiser les lignes. 07 contient des exemples pour
une base neuve/réinitialisée et n'est pas une migration obligatoire de données.
Ne pas lancer le seed ni `docker compose down -v` sur une installation à conserver.
La migration n'a pas besoin de recréer Kafka. Garder ses volumes et son projet.

### Scripts et vérifications

Depuis la racine, avec le Python de l'environnement local :

```powershell
.\.venv\Scripts\python.exe load/import_osm.py --dry-run
.\.venv\Scripts\python.exe load/consumer.py
# Autre terminal, seulement sur une base de développement :
.\.venv\Scripts\python.exe load/simulator.py burst --count 5
.\.venv\Scripts\python.exe load/filters.py open --limit 100
.\.venv\Scripts\python.exe load/filters.py 24h --limit 100
```

`DATABASE_URL` vaut par défaut
`postgresql://pharma:pharma@localhost:5432/pharmacy` et `KAFKA_BOOTSTRAP`
`localhost:9092`. Adapter ces variables si les ports Compose `POSTGRES_PORT` ou
`KAFKA_PORT` changent. `GROUP_ID` distingue les groupes de consommateurs.
L'import réel peut utiliser `--file <json-local>` ; sans `--dry-run`, il écrit en base.

### Démonstration 24h : ajout et retrait explicites

Ces commandes modifient la base visée ; vérifier le projet avant de les lancer :

```powershell
Get-Content -Raw demo/add_24h.sql | docker compose exec -T db psql -U pharma -d pharmacy -v ON_ERROR_STOP=1
.\.venv\Scripts\python.exe load/filters.py open --limit 100
.\.venv\Scripts\python.exe load/filters.py 24h --limit 100
Get-Content -Raw demo/remove_24h.sql | docker compose exec -T db psql -U pharma -d pharmacy -v ON_ERROR_STOP=1
```

Les trois pharmacies `DEMO24H` portent les identifiants -24001, -24002 et -24003.
L'active de 24 h apparaît dans les deux filtres ; celle de 12 h seulement dans
Open now ; l'expirée dans aucun. Le second ajout est refusé sans changement.
Le second retrait est sans effet ; un retrait après confirmation est refusé.

### Tests Docker isolés existants

```powershell
.\.venv\Scripts\python.exe -B tests/test_step0.py
.\.venv\Scripts\python.exe -B tests/test_demo_24h.py
```

Ces scripts exigent un nouveau projet `pharmacy-step0-test-<12 caractères hex>`
et refusent les ressources partagées. **Problème connu :** le montage SQL `:z`
conservé du main n'est pas en lecture seule, alors que leur garde-fou exige
`read_only`. Les deux scripts réutilisent ce contrôle et échouent actuellement
avant la création des services. Ne pas désactiver ou contourner ce contrôle ; un arrêt
à cet endroit ne valide ni le seed, ni les filtres, ni le flux Kafka.

## Benchmark PostGIS — données fictives, base jetable

Depuis la racine, avec Docker disponible et les dépendances Python déjà installées :

```powershell
# Tests unitaires, puis intégration dans son propre PostGIS isolé
.\.venv\Scripts\python.exe -B tests/test_benchmark.py
.\.venv\Scripts\python.exe -B tests/test_benchmark.py --integration
# Mesure complète : 1 000, 10 000 et 100 000 pharmacies, taux actifs 5 % et 50 %
.\.venv\Scripts\python.exe -B benchmarks/nearest.py
# Essai plus court, qui remplace également le rapport par ses propres mesures
.\.venv\Scripts\python.exe -B benchmarks/nearest.py --sizes 1000 --warmup 1 --repeats 3
```

Sous Linux, utiliser `.venv/bin/python` à la place du chemin Windows.
Le script affiche les mesures et écrit [benchmarks/RESULTS.md](benchmarks/RESULTS.md)
**seulement après réussite du nettoyage**. Ce rapport contient la commande exacte,
la date UTC, la machine, les versions PostgreSQL/PostGIS et les plans
`EXPLAIN (ANALYZE, BUFFERS)`. Un essai court remplace le rapport complet : vérifier
son périmètre avant de le partager. Un échec laisse le rapport précédent intact
et se termine avec un code non nul ; ses anciens chiffres ne valident pas l'essai échoué.

Le benchmark crée un projet unique `pharmacy-nearest-test-<12 caractères hex>`
avec l'environnement protégé existant : PostGIS en tmpfs, port dynamique sur
127.0.0.1, aucun montage, volume persistant ou Kafka. Il ignore `DATABASE_URL`,
les variables `PG*` et `COMPOSE_*` héritées, n'accepte aucune URL de connexion,
et ne touche pas à la base ou aux conteneurs de développement. Il vérifie les
étiquettes de propriété, le port du conteneur et l'identité de la connexion avant
les écritures. Le retrait de `pharmacies_geom_idx` est réservé à cette base.
L'index est recréé ; les autres index ne sont jamais supprimés. Le nettoyage
vérifie la conservation des conteneurs, réseaux et volumes préexistants.
Ne pas interrompre brutalement Docker pendant l'essai : un échec de nettoyage
est signalé et peut laisser ses ressources jetables à examiner.

Les positions et les pharmacies sont **entièrement fictives**, avec une graine
fixe configurable (`--seed`, valeur par défaut 240024). À chaque taille, deux
scénarios : 5 % ou 50 % de pharmacies de garde, dont la moitié en garde de 24 h
et l'autre de 12 h ; 20 % supplémentaires ont une garde expirée, les autres
n'ont pas de garde. Aucun signalement ni vrai téléphone. Les gardes actives
restent valides au moins six heures et la comparaison est limitée à dix minutes :
`now()` n'est pas figé et la vue n'est pas modifiée.

La **vraie requête partagée**, avec les mêmes fragments que l'API, est testée
pour trois positions, les filtres `open` et `24h`, limite 3. ANALYZE après
chargement et après chaque changement d'index, échauffement, puis sept
répétitions par cas par défaut. Les données et positions sont identiques avec
et sans GiST ; les résultats sont comparés dans l'ordre, à distance égale près.

Le **temps client** inclut `execute + fetchall`, la planification et les échanges
avec Docker. Le **temps serveur** est `Execution Time` d'un EXPLAIN distinct,
avec son coût d'instrumentation, sans transport ni temps de planification.
Les tableaux donnent médiane, minimum et maximum séparément. Les caches sont
chauds : aucun cache système n'est vidé, aucun service existant n'est redémarré.
L'ordre fixe (avec index, puis sans), le tmpfs et les données uniformes limitent
la portée des chiffres. Un index présent peut ne pas être utilisé : le rapport
le précise, sans forcer le planificateur ni reproduire les chiffres illustratifs du brief.
## Démonstration OSM Casablanca–Mohammédia

Le [guide de la démo réaliste](docs/demo-realistic.md) décrit le projet Docker
séparé, l'initialisation sans seeds, le téléchargement OSM unique et explicite,
le bilan des deux périmètres, l'import, le consommateur et les gardes simulées.
Il contient les commandes de retrait protégé, de connexion de l'API et d'essai
avec c1–c3 dans un worktree détaché, ainsi que le budget mémoire et les tests.
Les fichiers OSM réels restent locaux et ignorés par Git. Les numéros importés
sont potentiellement réels : **ne jamais appeler pendant les tests**.
La provenance visible reste à décider en équipe ; ce lot ne modifie ni l'API,
ni le mobile, ni les SQL historiques. Aucun téléchargement réel n'est automatique.
## Configuration minimale Expo

Le projet suit l'installation manuelle officielle d'Expo Router, sans exemples
ni écrans supplémentaires. `package.json` déclare `expo-router/entry` ;
`app.config.ts` déclare Router, le schéma et la localisation au premier plan seulement ;
`tsconfig.json` active le mode strict. Expo génère au besoin `expo-env.d.ts` et
`.expo/`, ignorés par Git. Aucun `App.tsx`, `index.js`, fichier Babel/Metro
personnalisé ou ressource graphique n'est nécessaire à ce socle.

Références officielles : [installation Expo Router](https://docs.expo.dev/router/installation/),
[variables Expo](https://docs.expo.dev/guides/environment-variables/),
[premiers pas FastAPI](https://fastapi.tiangolo.com/tutorial/first-steps/).
