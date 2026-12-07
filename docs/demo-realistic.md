# Démonstration OSM Casablanca–Mohammédia

Ce lot prépare uniquement les données et les scripts. Les pharmacies viendront
d'OSM ; **leurs gardes seront simulées, jamais vérifiées comme réelles**.
L'API et le mobile ne sont pas modifiés. La provenance et le bandeau visible
« Données de démonstration : gardes simulées » restent à valider et implémenter
en équipe. Ne pas présenter les résultats actuels comme un service de garde fiable.

## Isolation et initialisation

Prérequis : Docker/Compose, Python et les dépendances existantes de requirements.txt.
Depuis la racine du dépôt, les exemples Windows utilisent le Python du venv ;
sous Linux, remplacer `.\.venv\Scripts\python.exe` par `.venv/bin/python`.

```powershell
.\.venv\Scripts\python.exe -B demo/realistic.py start
.\.venv\Scripts\python.exe -B demo/realistic.py status
```

Le projet réservé `night-pharmacy-demo-casablanca` crée son PostGIS, son Kafka,
son réseau et ses volumes `pgdata`/`kafka_data`, tous préfixés par ce projet et
étiquetés. Pas de noms fixes de conteneurs ni de volumes externes, pas de montage
du dépôt. Les volumes implicites de l'image Kafka sont couverts par des tmpfs
explicitement vérifiés ; aucun volume anonyme n'est attendu.

Ports par défaut, uniquement sur la boucle locale : PostgreSQL **55432**, Kafka
**59092**. Un conflit provoque un refus, sans arrêter le processus occupant le
port. Pour choisir d'autres ports :

```powershell
.\.venv\Scripts\python.exe -B demo/realistic.py --db-port 55433 --kafka-port 59093 start
```

L'adresse annoncée par Kafka suit son port. `env`, `consumer`, `refresh`, `status`
et `remove` retrouvent les ports des conteneurs vérifiés. Pour relancer `start`
avec des ports personnalisés, fournir les mêmes valeurs.

Le pilote ignore les variables héritées DATABASE_URL, KAFKA_BOOTSTRAP, GROUP_ID,
PG*, COMPOSE_* et reconstruit une connexion vers le seul conteneur possédé.
Les identifiants génériques `demo/demo` sont réservés à cette instance locale,
pas des identifiants de production. Aucun réglage de pare-feu n'est effectué.
Le conteneur concerné doit être actif et publier réellement son port : une
ancienne configuration d'un Kafka arrêté ne suffit pas pour autoriser un envoi.

Sur une base **vide seulement**, appliquer explicitement **01 → 03 → 05 → 06**.
Ces fichiers sont lus sans modification. **02, 04 et 07 ne sont pas exécutés** :
les trois tables doivent être vides après initialisation. Une seconde commande
start conserve les données et ne rejoue pas les SQL. Un schéma partiel est refusé
plutôt que réinitialisé. Ne jamais utiliser le seed complet pour cette démo.

Les 20 pharmacies fictives et les anciennes gardes restent dans l'installation
habituelle, intacte ; elles ne sont ni copiées ni supprimées ici. Des pharmacies
OSM pourront recevoir les identifiants numériques 1 à 20 : cela ne les transforme
pas en fixtures. Le contrôle porte sur l'absence de seed et la présence d'osm_id.

## Un téléchargement explicite, puis travail hors ligne

**Ne lancer cette section qu'après accord pour le téléchargement réel.** Aucun
téléchargement n'est déclenché par start, review, import, refresh ou les tests.

```powershell
.\.venv\Scripts\python.exe -B demo/realistic.py download
# Recopier le chemin daté affiché ; ne pas versionner le JSON.
$osmFile = '.local-demo/osm/casablanca-mohammedia-<HORODATAGE_UTC>.json'
.\.venv\Scripts\python.exe -B demo/realistic.py review --file $osmFile
```

Une seule requête POST Overpass, User-Agent identifiant NightPharmacyFinder,
sans redirection ni retry automatique. Elle demande les pharmacies et les
géométries des relations administratives candidates dans le même appel. Une
réponse partielle signalée par Overpass est refusée. Le JSON daté est conservé
dans `.local-demo/osm/`, ignoré par Git, avec des métadonnées de téléchargement
distinctes des faits OSM. Un nouvel appel download réutilise le fichier ; il
refuse un périmètre différent plutôt que relancer silencieusement une requête.

Périmètres à décider avec l'équipe :

- **Agglomération, proposition par défaut** : rectangle d'étude
  `(sud=33.42, ouest=-7.82, nord=33.82, est=-7.25)`, couvrant Casablanca–Mohammédia
  et des périphéries. Ce n'est pas une frontière administrative ; il inclut aussi
  de la mer. `--bbox S W N E` le rend paramétrable. Pour un périmètre plus large,
  il faudra un nouvel extrait explicitement autorisé ; un fichier existant ne
  permet pas de compter les pharmacies jamais téléchargées.
- **Commune seule** : review affiche les relations candidates, leur admin_level
  et le nombre accepté dans chaque géométrie disponible. L'équipe doit confirmer
  laquelle représente la commune, sans confondre préfecture ou autre niveau.
  Puis utiliser `--scope commune --commune-id <ID_RELATION_VERIFIE>`.
  Pas d'identifiant ni de niveau administratif deviné. Géométrie absente,
  incomplète, imbriquée non supportée ou ambiguë : nombre « NOT MEASURED » et
  import commune refusé. La position retenue des bâtiments est le centre fourni
  par Overpass, pas une entrée relevée sur le terrain.

Les deux décomptes réels sont **non mesurés tant que le téléchargement n'est pas
autorisé**. Le test fictif donne 5 pharmacies dans son rectangle et 4 dans sa
commune fictive ; ces chiffres ne décrivent pas Casablanca.

## Qualité et import explicite

review affiche le bilan avant toute insertion : noms absents exclus, coordonnées
invalides/hors zone, doublons OSM, doublons physiques possibles exclus, adresses
et téléphones manquants. Ordre des noms : **name, name:fr, name:ar, name:en**,
après suppression des espaces seuls. Si tous sont vides, exclusion. Les champs
d'adresse sont uniquement ceux d'OSM ; sans adresse, stocker `""` car address
est NOT NULL. Le futur affichage sera « Adresse non disponible », sans modifier
le SQL. Le téléphone vient de phone ou contact:phone, sinon NULL.

La recherche de doublons physiques est conservative : même nom et position
arrondie à quatre décimales. Ce n'est pas une déduplication complète ; les cas
exclus sont à examiner, sans fusion ni adresse reconstruite arbitrairement.
Deux versions contradictoires du même osm_id font refuser l'import.

**Ne lancer l'import réel qu'après accord sur le périmètre et le bilan.**

```powershell
.\.venv\Scripts\python.exe -B demo/realistic.py import --file $osmFile --scope agglo
# Alternative, après validation de la relation communale :
# .\.venv\Scripts\python.exe -B demo/realistic.py import --file $osmFile --scope commune --commune-id <ID_VERIFIE>
```

Le pilote utilise le mode strict de load/import_osm.py et sa connexion protégée.
Il importe un snapshot immuable dans cette base vide. Importer exactement le
même résultat une seconde fois est sans effet. Changer le périmètre ou les
données d'une population déjà importée est refusé : retirer/recréer cette seule
démo plutôt que mélanger les calendriers ou écraser des lignes existantes.
Les anciennes commandes de load/import_osm.py conservent leur comportement.
Un bilan strict supplémentaire, sans écriture ni réseau, est disponible avec
`load/import_osm.py --demo-preview --file <JSON_LOCAL> --bbox S W N E`.

**Les téléphones OSM sont de vrais numéros potentiels : ne jamais lancer d'appel
pendant les tests et ne pas utiliser le bouton Appeler sur ces données.** Aucun
appel téléphonique n'est effectué par ces scripts. Les tests utilisent seulement
un JSON fictif et le numéro fictif 0000000000 ou NULL.

Attribution à conserver : **© contributeurs OpenStreetMap**, données sous ODbL,
avec [lien copyright/licence](https://www.openstreetmap.org/copyright).
Les données sont communautaires : elles peuvent être incomplètes ou périmées.

## Consommateur et renouvellement des gardes simulées

Terminal 1 : le pilote vérifie les conteneurs puis lance le consommateur existant.

```powershell
.\.venv\Scripts\python.exe -B demo/realistic.py consumer
```

Équivalent manuel, avec les ports par défaut :

```powershell
$env:DATABASE_URL='postgresql://demo:demo@127.0.0.1:55432/pharmacy_demo'
$env:KAFKA_BOOTSTRAP='127.0.0.1:59092'
$env:GROUP_ID='night-pharmacy-demo-casablanca-consumer'
.\.venv\Scripts\python.exe -B load/consumer.py
```

Pour afficher les valeurs vérifiées, notamment après changement de ports :
`demo/realistic.py env --shell powershell` (ou `--shell sh`). La commande ne
modifie pas automatiquement l'environnement du terminal.

Terminal 2, avant une démonstration et au moins une fois par jour si elle dure :

```powershell
.\.venv\Scripts\python.exe -B demo/realistic.py refresh
.\.venv\Scripts\python.exe -B demo/realistic.py status
```

8 % est la part de pharmacies de garde **à chaque instant couvert, de jour comme
de nuit**, pas une fréquence nocturne ni la part totale sur plusieurs jours.
Arrondi au nombre entier le plus proche ; environ un quart de ces gardes dure
24 h, le reste 12 h. Le bilan donne les effectifs et le pourcentage réellement
représentable, particulièrement important avec une petite population.

Graine fixe 240024 + date UTC + osm_id : sélection reproductible, différente
d'une date à l'autre. Les 24 h vont de minuit UTC à minuit ; les 12 h de minuit à
midi ou de midi à minuit. Les deux groupes de 12 h d'une journée sont disjoints
et exclus du groupe 24 h. Aucun doublon actif d'une pharmacie n'est créé.

refresh prépare le jour UTC courant et les deux suivants (au moins 48 h de
couverture restante), y compris des gardes futures. Les fenêtres restent de
durée exacte ; elles ne sont jamais prolongées en déformant leur durée. À la
fin de l'horizon, sans renouvellement, les gardes expirent : aucun service en
arrière-plan ne garantit une couverture infinie.

Les fonctions duty_message/send du simulateur existant produisent sur duty-rota,
clé pharmacy_id, source=simulator, dates UTC avec Z. Le consommateur existant
écrit en base. Aucun changement de son code ni confirmation inventée. Le pilote
attend les lignes réellement reçues avant d'annoncer la réussite. Consommateur
absent ou en retard : code d'erreur, puis relancer après avoir démarré celui-ci.

Une seconde exécution immédiate dans le même créneau n'envoie rien et ne change
ni les lignes ni les offsets de fin du topic. Après interruption, les mêmes
clés (pharmacy_id, starts_at) rendent un rejeu idempotent. Import/refresh utilisent
un verrou PostgreSQL pour empêcher deux commandes concurrentes. Un état de
garde actif/futur inattendu fait refuser le renouvellement.

## API et application c1–c3 sans fusion temporaire

Le main d'origine ne contient pas encore c1–c3 au moment de préparer ce lot.
Les scripts et la base peuvent tourner depuis cette branche, tandis que l'API
et le mobile tournent depuis **un autre worktree détaché**, sans modifier les
branches existantes ni créer une fusion à pousser :

```powershell
git fetch origin
git worktree add --detach ../demo-app-review origin/feature/slice-c-route
cd ../demo-app-review
```

Dans ce worktree, suivre les prérequis Python/Node/Expo de son README, utiliser
son venv et `npm ci` dans mobile (verrouillage conservé). Pour lancer son API :

```powershell
$env:DATABASE_URL='postgresql://demo:demo@127.0.0.1:55432/pharmacy_demo'
# Adapter le port à la valeur affichée par le pilote env.
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8001 --no-access-log
```

Pour le téléphone seulement, sur réseau privé, remplacer l'hôte API par
0.0.0.0 ; mobile/.env.local de ce worktree contient
`EXPO_PUBLIC_API_URL=http://<IP_LAN_DU_PC>:8001`. Rien de personnel dans Git.
Redémarrer Expo après changement de cette variable ; aucun pare-feu n'est modifié.
L'API reçoit seule DATABASE_URL ; le mobile reçoit seulement l'adresse HTTP de
l'API, jamais PostgreSQL/Kafka. HTTP local n'est pas chiffré.

Ce protocole n'ajoute pas encore de provenance visible ni le repli d'adresse
dans l'interface c3. Leur validation reste séparée. Ne pas conclure qu'une garde
est réelle à partir du résultat ; aucune utilisation comme annuaire de garde
vérifié. Les essais Android et OSRM réels ne font pas partie des tests de ce lot.

## Retrait, mémoire et tests

Arrêter d'abord les processus consommateur/API de cette démo dans leurs propres
terminaux, puis :

```powershell
.\.venv\Scripts\python.exe -B demo/realistic.py remove
```

Le retrait détruit **tout le contenu de ce projet dédié** et ses volumes Kafka
et PostgreSQL. Aucun manifeste, jeton ou retrait ligne par ligne. Le JSON OSM
local est conservé pour réutilisation. Une seconde commande remove est sans
effet. Projet, labels, images, volumes locaux, montages et attachements réseau
sont vérifiés avant la suppression. Une ressource étrangère ou une collision
fait refuser l'opération. Aucun prune, down global ou suppression de l'installation
habituelle. Un nom arbitraire via --project est refusé.

Budget **approximatif**, en plus des conteneurs habituels : prévoir environ
0,5 à 1 Go au repos/usage léger, variable selon la machine et les données.
Plafonds configurés : PostGIS 512 MiB + Kafka 768 MiB = **1,25 GiB**, avec un
init Kafka de 256 MiB temporaire (jusqu'à 1,5 GiB de plafonds cumulés au démarrage).
Ce ne sont pas des mesures ni des réservations. Ajouter la surcharge Docker/WSL,
le Python consommateur et, séparément, l'API/Metro. status affiche un échantillon
réel via docker stats ; sa mémoire peut inclure des caches et varier.

Échantillon réellement observé le 2 décembre 2026, après le flux de test sur
100 pharmacies **fictives** : Kafka 285,9 MiB et PostGIS 44,77 MiB, soit environ
331 MiB pour les deux conteneurs. Hors VM, consommateur Python, API et Metro.
Cette observation ne mesure pas encore le futur import OSM réel.

```powershell
.\.venv\Scripts\python.exe -B tests/test_realistic_demo.py
.\.venv\Scripts\python.exe -B tests/test_realistic_demo.py --integration
```

L'intégration exige un nouveau projet night-pharmacy-demo-test-<12 hex>, des
ports libres, un JSON fictif et un Kafka propre. HTTP réel est interdit dans le
runner. Vérifications : absence des seeds, qualité, import répété, durées/rotations,
clé Kafka, flux consommateur, renouvellement sans changement, relance des topics,
retrait répété et conservation des ressources Docker préexistantes. Les tests
nearest, Step 0 et benchmark gardent leurs propres environnements ; aucun n'est
branché sur cette base. Le problème read_only historique n'est pas contourné.

## Provenance à décider avec l'équipe

- **Réglage serveur de démo recommandé pour cette base entièrement dédiée** :
  pas de migration, mais future métadonnée API et bandeau mobile obligatoires.
  Il dépend d'une bonne configuration et ne prouve pas la provenance de chaque
  garde dans une base mixte. Prévoir des tests des modes normal/démo et des
  métadonnées manquantes, puis documenter le contrat HTTP.
- **Nouvelle migration exposant la provenance** : future vue avec indicateur
  « au moins une garde active simulée » ou liste des sources actives, à préciser
  en équipe. Gérer plusieurs gardes sans multiplier les pharmacies. Modifier
  le contrat de données, le contrat HTTP et leurs tests, avec nouveau SQL numéroté.
  Plus robuste pour une base mixte, plus large que ce lot. Aucun SQL historique
  ne sera modifié et aucune migration n'est créée maintenant.

Décisions restantes : périmètre exact et relation communale, bilan OSM réel,
accord de A sur ce calendrier simulé, provenance API et affichage après fusion
de c1–c3. Aucun réglage serveur de provenance n'est implémenté dans ce lot.

Références : [Overpass, géométries](https://dev.overpass-api.de/overpass-doc/en/full_data/osm_types.html),
[attribution OSM](https://osmfoundation.org/wiki/Attribution_Guidelines),
[Compose, limites mémoire](https://docs.docker.com/reference/compose-file/services/).
