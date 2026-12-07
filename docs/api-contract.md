# Contrat HTTP — recherche nearest et trajet voiture

Une API commune. Le mobile ne se connecte ni à PostgreSQL ni à Kafka.
L'API écoute sur `127.0.0.1` par défaut avec Uvicorn ; `0.0.0.0` est un choix
explicite pour un test mobile sur réseau privé. Aucun réglage du pare-feu.

## GET /health

HTTP 200 : `{"status":"ok"}`. Vérifie seulement que l'API répond, sans ouvrir
de connexion PostgreSQL/Kafka, même si `DATABASE_URL` est absent.

## GET /api/pharmacies/nearest

| Paramètre | Règle |
|---|---|
| `lat` | requis, nombre fini de -90 à 90 inclus |
| `lon` | requis, nombre fini de -180 à 180 inclus |
| `filter` | `open` (défaut) ou `24h` uniquement |

Exemple : `/api/pharmacies/nearest?lat=33.59&lon=-7.62&filter=open`.
La limite serveur est toujours **3**, non configurable par le client. Les
paramètres inconnus sont ignorés : `limit=100` ne permet pas de dépasser 3.

HTTP 200 : une liste de zéro à trois objets, triée par distance croissante.

| Champ JSON | Type | Sens |
|---|---|---|
| `id` | entier | identifiant de la pharmacie |
| `name` | texte | nom |
| `address` | texte | adresse |
| `phone` | texte ou null | téléphone, sans valeur inventée |
| `latitude` | nombre | latitude WGS84 |
| `longitude` | nombre | longitude WGS84 |
| `distance_m` | nombre | mètres à vol d'oiseau sur la sphère |
| `has_active_24h_duty` | booléen | information fournie par `v_open_now` |
| `last_status` | `open` ou null en pratique | dernière confirmation retenue par la vue |
| `last_confirmed_at` | date UTC ISO 8601 finissant par `Z`, ou null | date de cette confirmation |
| `minutes_ago` | entier ≥ 0 ou null | âge de cette confirmation en minutes entières, calculé par l'horloge de la base ; null sans confirmation récente |
| `closed_reports` | entier ≥ 0 | nombre de personnes différentes qui ont signalé la pharmacie « fermée » récemment, sans atteindre le quorum : la pharmacie reste listée, l'app affiche un avertissement |

Une pharmacie n'est exclue que lorsque le **quorum** de signalements `closed`
de personnes différentes est atteint (2 par défaut). La définition détaillée
reste exclusivement dans [data-contract.md](data-contract.md) et `v_open_now`.

La distance retournée **et** le classement utilisent le même opérateur PostGIS
`geography <-> geography`. Ce n'est ni une distance routière ni un temps de trajet.
En cas de distances exactement égales, l'ordre entre ex aequo n'est pas garanti.
Le filtre `24h` ajoute seulement `WHERE has_active_24h_duty` sur cette vue.

La requête partagée est dans `queries/nearest.sql`. Le CLI conserve sa distance
ellipsoïdale historique et son tri sphérique ; sa limite par défaut reste 10.
Les fragments SQL sont des constantes du code ; les valeurs sont paramétrées.
Aucune migration ou modification de schéma n'est nécessaire à cet endpoint.

## Erreurs et configuration

- Aucune pharmacie : `[]`, **HTTP 200**.
- Paramètre manquant, invalide, hors bornes, NaN ou infini : **HTTP 422**.
- Base non configurée, inaccessible ou erreur PostgreSQL : **HTTP 503**,
  `{"detail":"Service de recherche indisponible."}`. Aucun DSN, mot de passe,
  nom d'hôte, requête ou message interne dans la réponse ni les logs d'erreur.

`DATABASE_URL` est fourni par l'environnement du serveur ; aucune adresse ni
information secrète par défaut. Chaque recherche ouvre une connexion en lecture
seule et UTC (connexion : 3 secondes, requête : 5 secondes), puis la ferme.
Le délai total peut aussi dépendre de la résolution DNS et du réseau.

Valider une évolution de ce contrat en équipe, et mettre à jour ce document
dans la même pull request que les endpoints/types concernés.

## Slice B — confirmations et couverture

Ces endpoints sont montés sur l'API commune et utilisent `v_open_now` pour
conserver la définition partagée de « ouverte maintenant ».

| Méthode et chemin | Règle |
|---|---|
| `POST /confirmations` | JSON `{ "pharmacy_id": 1, "status": "open" }` (+ champs optionnels ci-dessous), `pharmacy_id` entier positif et statut `open` ou `closed`. Vérifie l'existence de la pharmacie (et la distance, voir plus bas) et publie le message à Kafka. |
| `GET /open-now` | Liste les pharmacies de `v_open_now`, avec `last_status`, `last_confirmed_at` et `minutes_ago`. |
| `GET /confirmations/recent?limit=8` | Signalements les plus récents, `limit` entre 1 et 50, défaut 10. |
| `GET /coverage?radius_km=3` | Zones GeoJSON et pourcentages, rayon entre 0,5 et 10 km, défaut 3 km. |
| `GET /coverage/districts?radius_km=3` | Couverture de chaque arrondissement, du moins couvert au plus couvert. |
| `GET /coverage/reinforcements?radius_km=3&count=3` | Pharmacies à mettre de garde en priorité pour couvrir le plus de zones non couvertes (`count` de 1 à 5). |

`POST /confirmations` répond **202 Accepted** avec `event_id` et `status` après
acceptation par Kafka. L'écriture PostgreSQL est asynchrone ; une réponse 202 ne
garantit pas que le consommateur a déjà traité le message. Une pharmacie inconnue
retourne 404, une entrée invalide 422 et un service indisponible 503. Les détails
internes de PostgreSQL/Kafka ne sont pas renvoyés au client.

### Champs optionnels de `POST /confirmations`

| Champ | Règle |
|---|---|
| `reporter_id` | texte `[A-Za-z0-9_-]{8,64}`. Identifiant **anonyme** tiré au hasard par l'app à chaque lancement ; sert uniquement à compter des personnes différentes pour le quorum. Sans lui, tous les signalements comptent comme une seule personne « anonymous ». |
| `verify_location` | booléen strict, défaut `false`. Demande la vérification de distance (interrupteur de démo). |
| `latitude`, `longitude` | nombres finis (-90..90, -180..180), obligatoires quand la vérification s'applique. |

La **vérification de distance** s'applique si `verify_location` vaut `true`, **ou
toujours** quand le serveur tourne avec `DEMO_MODE=0` (le client ne peut alors pas
la désactiver). `DEMO_MODE=1` est la valeur par défaut. Le rayon autorisé est
`CONFIRM_GEOFENCE_M` (300 m par défaut). La distance est calculée par PostGIS
(`ST_Distance` sur `geography`). La position n'est ni journalisée, ni stockée, ni
envoyée dans Kafka.

| Réponse | Quand |
|---|---|
| 202 `{ event_id, status }` | accepté, vérification non appliquée |
| 202 `{ event_id, status, verified: true, distance_m }` | accepté, vérification réussie |
| 403 `{ detail: { code: "too_far", distance_m, radius_m, message } }` | trop loin ; rien n'est publié |
| 422 `{ detail: { code: "location_required", message } }` | vérification demandée sans position |

### `GET /coverage/districts` et `GET /coverage/reinforcements`

```json
{ "radius_m": 3000, "approximate": true,
  "districts": [ { "id": 7, "name": "Aïn Chock", "area_km2": 31.2, "covered_pct": 12.5,
                   "open_pharmacies": 1, "total_pharmacies": 3 } ] }
```

```json
{ "radius_m": 3000, "current_covered_pct": 51.4, "final_covered_pct": 94.0,
  "recommendations": [ { "rank": 1, "id": 4, "name": "…", "address": "…", "district": "Aïn Sebaâ",
                         "lat": 33.6, "lon": -7.53, "gain_pct": 13.5, "covered_pct_after": 64.9 } ] }
```

`approximate: true` signale que les arrondissements sont les zones de démonstration
(diagramme de Voronoï) et non les limites officielles : voir `zones/import_districts.py`.
Les recommandations sont calculées de façon gloutonne (voir `zones/reinforce.py`) ;
`gain_pct` est la part de la zone d'étude couverte en plus par cette garde.

`/open-now` et `/coverage` lisent PostgreSQL directement et ne passent pas par
Kafka. Les signalements fermés récents sont exclus par `v_open_now`, selon les
règles de [data-contract.md](data-contract.md). Les écrans mobile `status` et
`coverage` utilisent ces endpoints ; le résultat nearest peut publier un
signalement pour sa pharmacie affichée.

## POST /api/routes/driving — c3

Endpoint indépendant : aucun accès PostgreSQL/Kafka, aucun appel OSRM depuis
`nearest` ou `/health`. Le résultat nearest reste disponible avant le trajet.
Le GET nearest historique conserve latitude/longitude dans ses paramètres,
selon la décision de compatibilité de l'équipe ; il n'est pas modifié par c3.
Le nouvel endpoint trajet ne reçoit **aucune coordonnée dans son URL**.

En-tête `Content-Type: application/json`, corps de 4096 octets maximum :

```json
{
  "origin": {"latitude": 33.59, "longitude": -7.62},
  "destination": {"latitude": 33.6, "longitude": -7.62}
}
```

Ces coordonnées sont fictives pour la démo. Les deux positions doivent être
des nombres finis (pas de texte, booléen, NaN ou infini), dans le rectangle
technique inclusif **20 ≤ latitude ≤ 37, −18 ≤ longitude ≤ 0**. Ce rectangle
large est une limite de service, pas une délimitation administrative. La
séparation origine/destination doit être **≤ 100 000 m à vol d'oiseau**, calculée
sur une sphère de rayon 6 371 008,8 m avant tout appel OSRM. La longueur de route
peut dépasser cette séparation. Champs supplémentaires, corps invalide et
paramètres de requête sont refusés avec le même 422 générique, sans écho d'entrée.

HTTP 200 en succès :

| Champ | Type / unité |
|---|---|
| `status` | `ok` |
| `profile` | `driving`, voiture |
| `distance_m` | nombre fini ≥ 0, mètres par la route, fourni par OSRM |
| `duration_s` | nombre fini ≥ 0, secondes estimées fournies par OSRM, sans trafic temps réel |
| `geometry` | GeoJSON `{type: "LineString", coordinates: [[longitude, latitude], ...]}` |

La géométrie simplifiée doit contenir entre 2 et 20 000 points WGS84 valides.
La réponse OSRM lue est limitée à 1 000 000 octets. Une réponse invalide ne donne
pas de métriques partielles. OSRM peut recaler les points sur la voirie : le
tracé peut commencer/finir à proximité des positions exactes.

`NoRoute` ou `NoSegment` d'OSRM donne HTTP 200 :

```json
{"status":"no_route","profile":"driving","distance_m":null,"duration_s":null,"geometry":null}
```

| HTTP | `detail.code` | Situation |
|---|---|---|
| 422 | `invalid_request` | Corps, coordonnées, zone ou séparation invalides |
| 429 | `rate_limited` | Limiteur local ou refus OSRM ; en-tête `Retry-After` en secondes |
| 502 | `invalid_response` | JSON, géométrie, métriques ou taille de réponse invalides |
| 503 | `unavailable` | Configuration, réseau, service OSRM ou redirection refusée |
| 504 | `timeout` | Délai total OSRM de 3 secondes dépassé |

Toutes ces erreurs ont la forme générique
`{"detail":{"code":"…","message":"Trajet indisponible."}}` : aucune entrée,
URL externe, réponse OSRM brute ou exception interne n'est renvoyée.

### Configuration, débit et confidentialité du trajet

- `OSRM_BASE_URL` : défaut `https://router.project-osrm.org` pour le développement.
  Une autre base HTTP/HTTPS peut inclure un préfixe de chemin ; le serveur ciblé
  doit utiliser un profil voiture. Valeur vide, identifiants, query ou fragment
  dans la configuration : 503, sans repli silencieux vers le service public.
- L'API appelle `route/v1/driving/<longitude,latitude>;<longitude,latitude>` avec
  `geometries=geojson`, `overview=simplified`, `steps=false`, `alternatives=false`
  et `generate_hints=false`. Les redirections et proxys implicites d'environnement
  ne sont pas utilisés. User-Agent : `NightPharmacyFinder/0.1 (university demo)`.
- Limiteur partagé par tous les clients du **même processus** : un départ par
  seconde maximum, une demande en cours, aucune file ni nouvelle tentative
  automatique. Un 429 OSRM prolonge le blocage selon `Retry-After` (secondes/date
  HTTP, défaut une seconde si invalide). Le limiteur ne garde que des temps,
  aucune position. Mode public : une API commune, **un seul worker**. Plusieurs
  processus/PC ne partagent pas ce limiteur ; coordonner l'équipe ou héberger OSRM.
- Le mobile lance une demande pour la première pharmacie affichée, puis seulement
  sur le bouton explicite Réessayer le trajet, visible uniquement si le temps
  est indisponible (absent pendant le calcul et après un succès). Décompter `Retry-After` ne déclenche
  jamais de requête. Délai mobile : 5 secondes. Nouvelle recherche/fermeture :
  AbortController et rejet des réponses tardives, positions et tracés effacés.
- Aucun stockage persistant ou cache de trajets dans l'application/API, ni
  journalisation de coordonnées/corps/URL OSRM. Les logs HTTP de `httpx2`/`httpcore2`
  sont filtrés dans le contexte OSRM, y compris à DEBUG. Conserver `--no-access-log`
  et ne pas activer de capture des corps dans un proxy ou outil d'observation.
- **Origine et destination sont envoyées au tiers public, qui conserve ses propres
  logs**. HTTPS chiffre le transport, pas le contenu reçu par cet opérateur.
  Cette conservation externe ne peut pas être supprimée par notre code.
  Localement, seules la demande en cours et la session mobile courante sont en mémoire.
- Attribution lisible dans l'app : données © contributeurs OpenStreetMap,
  calcul OSRM, liens licence/OSRM et « Corriger la carte », sans coordonnées.

Politiques consultées : [OSRM Demo server](https://github.com/Project-OSRM/osrm-backend/wiki/Demo-server),
[opérateur FOSSGIS : usage et logs](https://routing.openstreetmap.de/about.html),
[API OSRM](https://project-osrm.org/docs/v26.6.1/http.html).
Usage public raisonnable, non commercial, maximum 1 requête/s, sans garantie
de disponibilité, latence ou fraîcheur des données. Aucun compte, clé ou paiement
n'est créé par le projet. La page détaillée FOSSGIS en allemand était protégée
contre l'accès automatisé ; son résumé officiel et le wiki OSRM sont accessibles.
## Démonstration OSM : provenance encore à décider

Le lot de données décrit dans [demo-realistic.md](demo-realistic.md) ne modifie
aucun endpoint ni champ HTTP existant. Ses gardes sont simulées ; l'API actuelle
ne les identifie pas encore dans sa réponse. Ne pas les présenter comme des
gardes vérifiées. Le futur choix oppose un réglage serveur de démo globale
(recommandé pour cette base dédiée) à une provenance dérivée en base par une
nouvelle migration. Le format HTTP, les tests et l'indication mobile seront
validés ensemble dans une étape ultérieure ; aucun champ anticipé ici.
