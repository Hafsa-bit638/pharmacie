# Benchmark nearest — données entièrement fictives

Mesuré le 2026-12-03T22:59:30.657925+00:00 (UTC). Durée totale : 54.0 s, démarrage et nettoyage inclus.

## Méthode

Commande : `python -B benchmarks/nearest.py --sizes 1000 10000 100000 --seed 240024 --warmup 2 --repeats 7`.

- Graine Python fixe : **240024**. Points uniformes dans le rectangle fictif latitude 33.39..33.79, longitude -7.92..-7.32 (autour de Casablanca, y compris en mer).
- Deux scénarios : **5 % puis 50 %** des pharmacies en garde ; la moitié de ces gardes durent exactement 24 h, les autres 12 h. En plus, **20 %** ont une garde expirée ; le reste n'a aucune garde. Une seule garde par pharmacie concernée, aucune confirmation, aucun vrai téléphone.
- Gardes actives démarrées 6 h avant le chargement (fin au moins 6 h plus tard) ; gardes expirées depuis au moins 24 h. `now()` reste celui de la vraie vue, en autocommit. Fenêtre plafonnée à 600 s par paire avec/sans index ; aucune vue ni requête modifiée pour figer le temps.
- Trois positions : (('centre', 33.59, -7.62), ('nord-est', 33.72, -7.43), ('sud-ouest', 33.43, -7.84)). Deux filtres : open et 24h ; LIMIT 3, mêmes fragments que l'API.
- Requête partagée inchangée : `queries/nearest.sql`, SHA-256 `f61206cc6e38645856cf74cd9b9bf022eb3a70cb05cbee136ffdb3e96f1263d4`.
- Pour chaque position/filtre/état : 2 échauffements, 7 répétitions. Chaque répétition mesure un SELECT normal côté client, puis un EXPLAIN ANALYZE séparé côté serveur. Préparation automatique désactivée dans les deux cas.
- **Client** : temps monotone `execute + fetchall`, incluant échanges Python/Docker/PostgreSQL et planification, hors connexion, chargement, ANALYZE et affichage. **Serveur** : `Execution Time` d'EXPLAIN, hors `Planning Time`, transport et décodage Python ; instrumentation EXPLAIN incluse. Les deux mesures sont distinctes et ne doivent pas être soustraites pour déduire le coût réseau.
- **Cache chaud** : chargement et ANALYZE préalables, échauffements et répétitions ; pas de purge des caches ni redémarrage. Ordre fixe : index présent puis absent. ANALYZE sur les trois tables après chargement et après chaque DROP/CREATE du seul GiST.
- Schéma installé par l'environnement existant : SQL 01, 03, 05 et 06, sans seed 02/04/07. Données du benchmark chargées exclusivement dans un PostGIS tmpfs possédé et vérifié. Index GiST recréé à la fin de chaque scénario ; tous les autres index conservés.
- Vérifications réussies : mêmes résultats triés à égalité de distance près ; empreintes des trois tables et définitions des autres index inchangées ; nettoyage limité aux ressources possédées, ressources Docker préexistantes préservées.

## Machine et versions

```json
{
  "host": "Linux-6.16.7-200.fc42.x86_64-x86_64-with-glibc2.41",
  "processor": "",
  "logical_cpus": 8,
  "python": "3.13.7",
  "docker": {
    "ServerVersion": "28.5.2",
    "NCPU": 8,
    "MemTotal": 16560369664,
    "Architecture": "x86_64",
    "OSType": "linux"
  },
  "postgresql": "PostgreSQL 16.4 (Debian 16.4-1.pgdg110+2) on x86_64-pc-linux-gnu, compiled by gcc (Debian 10.2.1-6) 10.2.1 20210110, 64-bit",
  "postgis": "POSTGIS=\"3.4.3 e365945\" [EXTENSION] PGSQL=\"160\" GEOS=\"3.9.0-CAPI-1.16.2\" PROJ=\"7.2.1 NETWORK_ENABLED=OFF URL_ENDPOINT=https://cdn.proj.org USER_WRITABLE_DIRECTORY=/var/lib/postgresql/.local/share/proj DATABASE_PATH=/usr/share/proj/proj.db\" LIBXML=\"2.9.10\" LIBJSON=\"0.15\" LIBPROTOBUF=\"1.3.3\" WAGYU=\"0.5.0 (Internal)\" TOPOLOGY",
  "settings": {
    "shared_buffers": "128MB",
    "effective_cache_size": "4GB",
    "work_mem": "4MB",
    "max_parallel_workers_per_gather": "2",
    "jit": "on"
  }
}
```

## Jeux fictifs

| Taille | Garde active | Actives 12 h | Actives 24 h | Expirées | Sans garde | Empreinte reproductible |
|---:|---:|---:|---:|---:|---:|---|
| 1000 | 5 % | 25 | 25 | 200 | 750 | `e4e40ff4266a41149bbc89853ba0fdcbe2557b48a99bdd628526a9bdfd6d0e9a` |
| 1000 | 50 % | 250 | 250 | 200 | 300 | `e1514e33289e80aa3f63f166e6213f898e5751f058092a801e10828061a5889e` |
| 10000 | 5 % | 250 | 250 | 2000 | 7500 | `9100c5f5dadfc8e682389cdbd0fa7b698505c813169509388448ba9e8a31752a` |
| 10000 | 50 % | 2500 | 2500 | 2000 | 3000 | `fb82b325d57b07bf9b0862c10a89519544d5cd0a687346a714594bb1a979b1cf` |
| 100000 | 5 % | 2500 | 2500 | 20000 | 75000 | `26343546fae21cddd7fa72a02366f0a0fd3b21c45257905ce6574c311f7e00dc` |
| 100000 | 50 % | 25000 | 25000 | 20000 | 30000 | `c534e454b69bc22582ecff80dde33886e24a8b802f92e1b0c88cba383a9a5346` |

## Mesures

Médiane / minimum / maximum ; chaque ligne garde sa position de test. « GiST exécuté » compte les EXPLAIN qui exécutent réellement `pharmacies_geom_idx`.

| Taille | Garde active | Filtre | Position fictive | GiST présent | Client méd./min/max ms | Serveur méd./min/max ms | GiST exécuté |
|---:|---:|---|---|---|---|---|---|
| 1000 | 5 % | open | centre | oui | 1.604 / 1.276 / 1.944 | 0.508 / 0.438 / 0.923 | 7/7 |
| 1000 | 5 % | open | nord-est | oui | 1.432 / 1.371 / 1.623 | 0.514 / 0.321 / 0.535 | 7/7 |
| 1000 | 5 % | open | sud-ouest | oui | 1.202 / 1.113 / 1.347 | 0.308 / 0.291 / 0.400 | 7/7 |
| 1000 | 5 % | 24h | centre | oui | 1.533 / 1.305 / 1.728 | 0.527 / 0.506 / 0.609 | 0/7 |
| 1000 | 5 % | 24h | nord-est | oui | 1.518 / 1.460 / 1.548 | 0.518 / 0.499 / 0.545 | 0/7 |
| 1000 | 5 % | 24h | sud-ouest | oui | 1.539 / 1.496 / 1.682 | 0.542 / 0.506 / 0.587 | 0/7 |
| 1000 | 5 % | open | centre | non | 0.886 / 0.843 / 0.975 | 0.375 / 0.372 / 0.394 | 0/7 |
| 1000 | 5 % | open | nord-est | non | 0.925 / 0.861 / 0.989 | 0.376 / 0.374 / 0.447 | 0/7 |
| 1000 | 5 % | open | sud-ouest | non | 0.924 / 0.858 / 1.087 | 0.385 / 0.374 / 0.664 | 0/7 |
| 1000 | 5 % | 24h | centre | non | 0.933 / 0.823 / 1.002 | 0.263 / 0.261 / 0.314 | 0/7 |
| 1000 | 5 % | 24h | nord-est | non | 0.934 / 0.839 / 0.997 | 0.261 / 0.260 / 0.298 | 0/7 |
| 1000 | 5 % | 24h | sud-ouest | non | 0.904 / 0.873 / 0.961 | 0.262 / 0.260 / 0.300 | 0/7 |
| 1000 | 50 % | open | centre | oui | 0.939 / 0.870 / 0.969 | 0.253 / 0.251 / 0.264 | 7/7 |
| 1000 | 50 % | open | nord-est | oui | 0.767 / 0.740 / 0.840 | 0.207 / 0.204 / 0.232 | 7/7 |
| 1000 | 50 % | open | sud-ouest | oui | 0.816 / 0.748 / 0.828 | 0.233 / 0.226 / 0.505 | 7/7 |
| 1000 | 50 % | 24h | centre | oui | 1.075 / 1.018 / 1.144 | 0.382 / 0.379 / 0.431 | 7/7 |
| 1000 | 50 % | 24h | nord-est | oui | 1.031 / 0.991 / 1.069 | 0.374 / 0.355 / 0.387 | 7/7 |
| 1000 | 50 % | 24h | sud-ouest | oui | 1.023 / 0.984 / 1.044 | 0.351 / 0.349 / 0.383 | 7/7 |
| 1000 | 50 % | open | centre | non | 2.164 / 2.030 / 2.286 | 1.743 / 1.712 / 1.788 | 0/7 |
| 1000 | 50 % | open | nord-est | non | 2.033 / 1.992 / 2.073 | 1.719 / 1.703 / 1.793 | 0/7 |
| 1000 | 50 % | open | sud-ouest | non | 2.036 / 2.006 / 2.131 | 1.715 / 1.707 / 1.756 | 0/7 |
| 1000 | 50 % | 24h | centre | non | 2.613 / 2.558 / 2.666 | 2.212 / 2.186 / 2.307 | 0/7 |
| 1000 | 50 % | 24h | nord-est | non | 2.605 / 2.572 / 2.834 | 2.197 / 2.191 / 2.535 | 0/7 |
| 1000 | 50 % | 24h | sud-ouest | non | 2.590 / 2.554 / 2.600 | 2.199 / 2.185 / 2.370 | 0/7 |
| 10000 | 5 % | open | centre | oui | 1.189 / 1.141 / 1.251 | 0.590 / 0.578 / 0.620 | 7/7 |
| 10000 | 5 % | open | nord-est | oui | 1.039 / 0.991 / 2.214 | 0.515 / 0.503 / 0.640 | 7/7 |
| 10000 | 5 % | open | sud-ouest | oui | 1.059 / 1.009 / 1.213 | 0.558 / 0.552 / 0.588 | 7/7 |
| 10000 | 5 % | 24h | centre | oui | 1.974 / 1.626 / 2.916 | 1.411 / 1.080 / 2.417 | 7/7 |
| 10000 | 5 % | 24h | nord-est | oui | 1.596 / 1.558 / 1.647 | 1.012 / 1.001 / 1.267 | 7/7 |
| 10000 | 5 % | 24h | sud-ouest | oui | 1.415 / 1.342 / 1.566 | 0.832 / 0.824 / 0.883 | 7/7 |
| 10000 | 5 % | open | centre | non | 3.505 / 3.440 / 4.013 | 3.610 / 3.415 / 5.231 | 0/7 |
| 10000 | 5 % | open | nord-est | non | 3.520 / 3.472 / 3.615 | 3.472 / 3.462 / 4.409 | 0/7 |
| 10000 | 5 % | open | sud-ouest | non | 3.564 / 3.430 / 5.337 | 3.589 / 3.426 / 3.717 | 0/7 |
| 10000 | 5 % | 24h | centre | non | 3.123 / 3.074 / 3.331 | 2.584 / 2.564 / 2.834 | 0/7 |
| 10000 | 5 % | 24h | nord-est | non | 3.128 / 3.039 / 3.380 | 2.639 / 2.561 / 2.929 | 0/7 |
| 10000 | 5 % | 24h | sud-ouest | non | 3.090 / 3.020 / 3.184 | 2.624 / 2.537 / 2.915 | 0/7 |
| 10000 | 50 % | open | centre | oui | 2.049 / 1.827 / 2.816 | 1.274 / 1.262 / 1.597 | 7/7 |
| 10000 | 50 % | open | nord-est | oui | 1.749 / 1.735 / 3.002 | 1.308 / 1.259 / 1.394 | 7/7 |
| 10000 | 50 % | open | sud-ouest | oui | 1.954 / 1.905 / 2.190 | 1.297 / 1.277 / 2.098 | 7/7 |
| 10000 | 50 % | 24h | centre | oui | 2.937 / 2.857 / 4.291 | 2.433 / 2.382 / 2.532 | 7/7 |
| 10000 | 50 % | 24h | nord-est | oui | 2.891 / 2.809 / 3.167 | 2.395 / 2.379 / 2.482 | 7/7 |
| 10000 | 50 % | 24h | sud-ouest | oui | 2.879 / 2.828 / 2.901 | 2.405 / 2.368 / 2.482 | 7/7 |
| 10000 | 50 % | open | centre | non | 15.563 / 15.347 / 16.213 | 17.459 / 16.870 / 18.353 | 0/7 |
| 10000 | 50 % | open | nord-est | non | 15.764 / 15.366 / 18.132 | 17.111 / 17.035 / 19.772 | 0/7 |
| 10000 | 50 % | open | sud-ouest | non | 17.674 / 16.015 / 28.108 | 19.437 / 17.747 / 28.362 | 0/7 |
| 10000 | 50 % | 24h | centre | non | 26.739 / 25.041 / 29.666 | 27.908 / 26.573 / 34.451 | 0/7 |
| 10000 | 50 % | 24h | nord-est | non | 24.987 / 22.241 / 28.263 | 23.766 / 23.029 / 26.289 | 0/7 |
| 10000 | 50 % | 24h | sud-ouest | non | 23.018 / 21.006 / 23.431 | 22.838 / 22.482 / 24.470 | 0/7 |
| 100000 | 5 % | open | centre | oui | 4.203 / 3.915 / 6.274 | 3.668 / 3.220 / 7.235 | 7/7 |
| 100000 | 5 % | open | nord-est | oui | 4.699 / 4.263 / 7.241 | 3.962 / 3.530 / 6.210 | 7/7 |
| 100000 | 5 % | open | sud-ouest | oui | 4.122 / 3.986 / 7.128 | 3.252 / 3.053 / 5.472 | 7/7 |
| 100000 | 5 % | 24h | centre | oui | 10.747 / 6.515 / 12.114 | 7.788 / 5.807 / 9.931 | 7/7 |
| 100000 | 5 % | 24h | nord-est | oui | 6.560 / 6.499 / 6.712 | 6.221 / 6.051 / 7.682 | 7/7 |
| 100000 | 5 % | 24h | sud-ouest | oui | 6.107 / 5.824 / 9.599 | 5.668 / 5.294 / 6.070 | 7/7 |
| 100000 | 5 % | open | centre | non | 25.795 / 25.292 / 30.990 | 29.851 / 26.840 / 35.920 | 0/7 |
| 100000 | 5 % | open | nord-est | non | 34.697 / 31.004 / 42.607 | 42.678 / 35.228 / 44.999 | 0/7 |
| 100000 | 5 % | open | sud-ouest | non | 30.806 / 26.060 / 32.822 | 37.265 / 26.950 / 48.020 | 0/7 |
| 100000 | 5 % | 24h | centre | non | 28.602 / 28.018 / 28.776 | 29.637 / 29.059 / 32.047 | 0/7 |
| 100000 | 5 % | 24h | nord-est | non | 31.304 / 28.657 / 36.443 | 34.769 / 28.866 / 37.684 | 0/7 |
| 100000 | 5 % | 24h | sud-ouest | non | 28.875 / 28.478 / 34.302 | 30.726 / 28.927 / 31.907 | 0/7 |
| 100000 | 50 % | open | centre | oui | 11.576 / 11.324 / 13.911 | 12.156 / 11.770 / 13.586 | 7/7 |
| 100000 | 50 % | open | nord-est | oui | 11.386 / 11.056 / 13.618 | 12.115 / 11.634 / 12.516 | 7/7 |
| 100000 | 50 % | open | sud-ouest | oui | 12.104 / 12.010 / 12.371 | 12.749 / 12.469 / 12.828 | 7/7 |
| 100000 | 50 % | 24h | centre | oui | 24.212 / 22.310 / 32.049 | 25.407 / 23.346 / 28.160 | 7/7 |
| 100000 | 50 % | 24h | nord-est | oui | 23.084 / 21.981 / 24.000 | 24.556 / 23.176 / 25.141 | 7/7 |
| 100000 | 50 % | 24h | sud-ouest | oui | 23.609 / 21.760 / 30.451 | 25.362 / 22.814 / 28.057 | 7/7 |
| 100000 | 50 % | open | centre | non | 80.461 / 79.173 / 115.477 | 86.361 / 84.032 / 168.280 | 0/7 |
| 100000 | 50 % | open | nord-est | non | 99.579 / 80.248 / 115.658 | 114.705 / 87.006 / 134.402 | 0/7 |
| 100000 | 50 % | open | sud-ouest | non | 81.637 / 78.052 / 105.515 | 101.863 / 85.581 / 109.487 | 0/7 |
| 100000 | 50 % | 24h | centre | non | 302.885 / 289.589 / 466.015 | 345.086 / 303.273 / 515.190 | 0/7 |
| 100000 | 50 % | 24h | nord-est | non | 340.587 / 275.728 / 490.980 | 386.739 / 290.593 / 523.838 | 0/7 |
| 100000 | 50 % | 24h | sud-ouest | non | 314.789 / 279.766 / 475.831 | 344.418 / 281.539 / 419.076 | 0/7 |

## Lecture des résultats et limites

- 1000 pharmacies, 5 % actives, open : médianes client regroupées 1.375 ms avec / 0.915 ms sans ; ratio sans/avec 0.67 ; GiST exécuté 21/21 fois quand présent.
- 1000 pharmacies, 5 % actives, 24h : médianes client regroupées 1.533 ms avec / 0.908 ms sans ; ratio sans/avec 0.59 ; GiST exécuté 0/21 fois quand présent.
- 10000 pharmacies, 5 % actives, open : médianes client regroupées 1.141 ms avec / 3.527 ms sans ; ratio sans/avec 3.09 ; GiST exécuté 21/21 fois quand présent.
- 10000 pharmacies, 5 % actives, 24h : médianes client regroupées 1.596 ms avec / 3.119 ms sans ; ratio sans/avec 1.95 ; GiST exécuté 21/21 fois quand présent.
- 100000 pharmacies, 5 % actives, open : médianes client regroupées 4.627 ms avec / 30.990 ms sans ; ratio sans/avec 6.70 ; GiST exécuté 21/21 fois quand présent.
- 100000 pharmacies, 5 % actives, 24h : médianes client regroupées 6.560 ms avec / 28.776 ms sans ; ratio sans/avec 4.39 ; GiST exécuté 21/21 fois quand présent.
- 1000 pharmacies, 50 % actives, open : médianes client regroupées 0.817 ms avec / 2.039 ms sans ; ratio sans/avec 2.50 ; GiST exécuté 21/21 fois quand présent.
- 1000 pharmacies, 50 % actives, 24h : médianes client regroupées 1.031 ms avec / 2.600 ms sans ; ratio sans/avec 2.52 ; GiST exécuté 21/21 fois quand présent.
- 10000 pharmacies, 50 % actives, open : médianes client regroupées 1.947 ms avec / 16.015 ms sans ; ratio sans/avec 8.23 ; GiST exécuté 21/21 fois quand présent.
- 10000 pharmacies, 50 % actives, 24h : médianes client regroupées 2.889 ms avec / 24.987 ms sans ; ratio sans/avec 8.65 ; GiST exécuté 21/21 fois quand présent.
- 100000 pharmacies, 50 % actives, open : médianes client regroupées 11.952 ms avec / 90.593 ms sans ; ratio sans/avec 7.58 ; GiST exécuté 21/21 fois quand présent.
- 100000 pharmacies, 50 % actives, 24h : médianes client regroupées 23.609 ms avec / 314.789 ms sans ; ratio sans/avec 13.33 ; GiST exécuté 21/21 fois quand présent.

La présence du GiST ne garantit pas son utilisation. `v_open_now` impose aussi les tests de garde et la dernière confirmation. Le planificateur peut sélectionner d'abord les gardes, joindre les pharmacies puis trier les distances ; un parcours KNN GiST devient alors moins utile. Un faible taux de garde peut favoriser cette stratégie ; le scénario à 50 % permet de l'observer.

Même avec un parcours GiST, la projection `has_active_24h_duty` peut ajouter un sous-plan de lecture de duty_rota. Dans les plans contenant `Seq Scan on duty_rota`, ce travail reste à effectuer ; l'index spatial ne l'accélère pas. Examiner les temps de ces sous-plans permet d'expliquer une partie du coût résiduel.

Si le gain est faible ou le GiST absent des plans, piste à discuter en équipe : étudier un index sur duty_rota adapté aux périodes de garde. L'unicité existante (pharmacy_id, starts_at) fournit déjà un index : une nouvelle proposition doit être motivée par ces plans et une mesure séparée. Aucun index supplémentaire ni migration n'est appliqué ici.

Ces données uniformes et sans confirmations ne reproduisent pas une charge réelle. Stockage tmpfs, caches chauds, statistiques échantillonnées par ANALYZE, ordre des essais, ordonnanceur, Docker Desktop et charge de la machine influencent les chiffres. Ce n'est ni un test disque à froid, ni un test de concurrence, ni un temps de réponse mobile/API. Aucun objectif chiffré du brief n'est présenté comme mesure.

## EXPLAIN (ANALYZE, BUFFERS)

Dernier EXPLAIN de chaque ligne ; tous les EXPLAIN contribuent aux statistiques serveur ci-dessus.

<details>
<summary>1000 · 5 % · open · centre · GiST présent</summary>

```text
Limit  (cost=0.30..45.32 rows=3 width=145) (actual time=0.280..0.454 rows=3 loops=1)
  Buffers: shared hit=269
  ->  Nested Loop Left Join  (cost=0.30..750.52 rows=50 width=145) (actual time=0.280..0.453 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=269
        ->  Nested Loop Semi Join  (cost=0.29..326.64 rows=50 width=112) (actual time=0.239..0.402 rows=3 loops=1)
              Buffers: shared hit=266
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.14..133.64 rows=1000 width=112) (actual time=0.099..0.310 rows=119 loops=1)
                    Order By: (geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography)
                    Buffers: shared hit=117
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.15..0.19 rows=1 width=4) (actual time=0.001..0.001 rows=0 loops=119)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=149
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.004..0.004 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..9.25 rows=1 width=4) (actual time=0.004..0.025 rows=25 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 225
                Buffers: shared hit=3
Planning:
  Buffers: shared hit=10
Planning Time: 0.344 ms
Execution Time: 0.486 ms
```

</details>

<details>
<summary>1000 · 5 % · open · nord-est · GiST présent</summary>

```text
Limit  (cost=0.30..45.32 rows=3 width=145) (actual time=0.286..0.492 rows=3 loops=1)
  Buffers: shared hit=162
  ->  Nested Loop Left Join  (cost=0.30..750.52 rows=50 width=145) (actual time=0.285..0.490 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=162
        ->  Nested Loop Semi Join  (cost=0.29..326.64 rows=50 width=112) (actual time=0.218..0.407 rows=3 loops=1)
              Buffers: shared hit=159
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.14..133.64 rows=1000 width=112) (actual time=0.069..0.277 rows=74 loops=1)
                    Order By: (geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography)
                    Buffers: shared hit=70
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.15..0.19 rows=1 width=4) (actual time=0.001..0.001 rows=0 loops=74)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=89
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.005..0.005 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.004..0.004 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..9.25 rows=1 width=4) (actual time=0.006..0.043 rows=25 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 225
                Buffers: shared hit=3
Planning:
  Buffers: shared hit=10
Planning Time: 0.493 ms
Execution Time: 0.535 ms
```

</details>

<details>
<summary>1000 · 5 % · open · sud-ouest · GiST présent</summary>

```text
Limit  (cost=0.30..45.32 rows=3 width=145) (actual time=0.270..0.359 rows=3 loops=1)
  Buffers: shared hit=51
  ->  Nested Loop Left Join  (cost=0.30..750.52 rows=50 width=145) (actual time=0.269..0.357 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=51
        ->  Nested Loop Semi Join  (cost=0.29..326.64 rows=50 width=112) (actual time=0.176..0.245 rows=3 loops=1)
              Buffers: shared hit=48
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.14..133.64 rows=1000 width=112) (actual time=0.136..0.198 rows=19 loops=1)
                    Order By: (geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography)
                    Buffers: shared hit=22
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.15..0.19 rows=1 width=4) (actual time=0.002..0.002 rows=0 loops=19)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=26
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.005..0.005 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.005..0.005 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..9.25 rows=1 width=4) (actual time=0.008..0.068 rows=25 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 225
                Buffers: shared hit=3
Planning:
  Buffers: shared hit=10
Planning Time: 0.461 ms
Execution Time: 0.400 ms
```

</details>

<details>
<summary>1000 · 5 % · 24h · centre · GiST présent</summary>

```text
Limit  (cost=523.27..548.62 rows=3 width=145) (actual time=0.506..0.510 rows=3 loops=1)
  Buffers: shared hit=159
  ->  Result  (cost=523.27..734.52 rows=25 width=145) (actual time=0.505..0.508 rows=3 loops=1)
        Buffers: shared hit=159
        ->  Sort  (cost=523.27..523.33 rows=25 width=144) (actual time=0.432..0.433 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=156
              ->  Nested Loop Left Join  (cost=8.41..522.95 rows=25 width=144) (actual time=0.131..0.417 rows=25 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=156
                    ->  Nested Loop  (cost=8.40..515.45 rows=25 width=112) (actual time=0.118..0.264 rows=25 loops=1)
                          Buffers: shared hit=156
                          ->  HashAggregate  (cost=8.12..8.62 rows=50 width=4) (actual time=0.059..0.074 rows=50 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 24kB
                                Buffers: shared hit=3
                                ->  Seq Scan on duty_rota d  (cost=0.00..8.00 rows=50 width=4) (actual time=0.007..0.043 rows=50 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=3
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.28..10.47 rows=1 width=112) (actual time=0.003..0.003 rows=0 loops=50)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (hashed SubPlan 4)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=153
                                SubPlan 4
                                  ->  Seq Scan on duty_rota d_2  (cost=0.00..9.25 rows=1 width=4) (actual time=0.005..0.043 rows=25 loops=1)
                                        Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 225
                                        Buffers: shared hit=3
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=25)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=25)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=25)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..9.25 rows=1 width=4) (actual time=0.008..0.061 rows=25 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 225
                Buffers: shared hit=3
Planning:
  Buffers: shared hit=10
Planning Time: 0.567 ms
Execution Time: 0.563 ms
```

</details>

<details>
<summary>1000 · 5 % · 24h · nord-est · GiST présent</summary>

```text
Limit  (cost=523.27..548.62 rows=3 width=145) (actual time=0.473..0.477 rows=3 loops=1)
  Buffers: shared hit=159
  ->  Result  (cost=523.27..734.52 rows=25 width=145) (actual time=0.473..0.475 rows=3 loops=1)
        Buffers: shared hit=159
        ->  Sort  (cost=523.27..523.33 rows=25 width=144) (actual time=0.419..0.421 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=156
              ->  Nested Loop Left Join  (cost=8.41..522.95 rows=25 width=144) (actual time=0.144..0.405 rows=25 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=156
                    ->  Nested Loop  (cost=8.40..515.45 rows=25 width=112) (actual time=0.131..0.271 rows=25 loops=1)
                          Buffers: shared hit=156
                          ->  HashAggregate  (cost=8.12..8.62 rows=50 width=4) (actual time=0.060..0.071 rows=50 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 24kB
                                Buffers: shared hit=3
                                ->  Seq Scan on duty_rota d  (cost=0.00..8.00 rows=50 width=4) (actual time=0.008..0.044 rows=50 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=3
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.28..10.47 rows=1 width=112) (actual time=0.004..0.004 rows=0 loops=50)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (hashed SubPlan 4)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=153
                                SubPlan 4
                                  ->  Seq Scan on duty_rota d_2  (cost=0.00..9.25 rows=1 width=4) (actual time=0.005..0.043 rows=25 loops=1)
                                        Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 225
                                        Buffers: shared hit=3
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=25)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=25)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=25)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..9.25 rows=1 width=4) (actual time=0.005..0.042 rows=25 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 225
                Buffers: shared hit=3
Planning:
  Buffers: shared hit=10
Planning Time: 0.565 ms
Execution Time: 0.530 ms
```

</details>

<details>
<summary>1000 · 5 % · 24h · sud-ouest · GiST présent</summary>

```text
Limit  (cost=523.27..548.62 rows=3 width=145) (actual time=0.453..0.456 rows=3 loops=1)
  Buffers: shared hit=159
  ->  Result  (cost=523.27..734.52 rows=25 width=145) (actual time=0.452..0.455 rows=3 loops=1)
        Buffers: shared hit=159
        ->  Sort  (cost=523.27..523.33 rows=25 width=144) (actual time=0.399..0.400 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=156
              ->  Nested Loop Left Join  (cost=8.41..522.95 rows=25 width=144) (actual time=0.130..0.383 rows=25 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=156
                    ->  Nested Loop  (cost=8.40..515.45 rows=25 width=112) (actual time=0.118..0.254 rows=25 loops=1)
                          Buffers: shared hit=156
                          ->  HashAggregate  (cost=8.12..8.62 rows=50 width=4) (actual time=0.058..0.069 rows=50 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 24kB
                                Buffers: shared hit=3
                                ->  Seq Scan on duty_rota d  (cost=0.00..8.00 rows=50 width=4) (actual time=0.007..0.042 rows=50 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=3
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.28..10.47 rows=1 width=112) (actual time=0.003..0.003 rows=0 loops=50)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (hashed SubPlan 4)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=153
                                SubPlan 4
                                  ->  Seq Scan on duty_rota d_2  (cost=0.00..9.25 rows=1 width=4) (actual time=0.005..0.044 rows=25 loops=1)
                                        Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 225
                                        Buffers: shared hit=3
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=25)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=25)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=25)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..9.25 rows=1 width=4) (actual time=0.005..0.043 rows=25 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 225
                Buffers: shared hit=3
Planning:
  Buffers: shared hit=10
Planning Time: 0.560 ms
Execution Time: 0.508 ms
```

</details>

<details>
<summary>1000 · 5 % · open · centre · GiST absent</summary>

```text
Limit  (cost=57.45..82.80 rows=3 width=145) (actual time=0.350..0.353 rows=3 loops=1)
  Buffers: shared hit=26
  ->  Result  (cost=57.45..479.95 rows=50 width=145) (actual time=0.350..0.352 rows=3 loops=1)
        Buffers: shared hit=26
        ->  Sort  (cost=57.45..57.58 rows=50 width=144) (actual time=0.321..0.322 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=23
              ->  Nested Loop Left Join  (cost=8.64..56.81 rows=50 width=144) (actual time=0.042..0.310 rows=50 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=23
                    ->  Hash Semi Join  (cost=8.62..41.81 rows=50 width=112) (actual time=0.035..0.185 rows=50 loops=1)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=23
                          ->  Seq Scan on pharmacies p  (cost=0.00..30.00 rows=1000 width=112) (actual time=0.003..0.097 rows=1000 loops=1)
                                Buffers: shared hit=20
                          ->  Hash  (cost=8.00..8.00 rows=50 width=4) (actual time=0.026..0.026 rows=50 loops=1)
                                Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                Buffers: shared hit=3
                                ->  Seq Scan on duty_rota d  (cost=0.00..8.00 rows=50 width=4) (actual time=0.003..0.021 rows=50 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=3
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=50)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=50)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=50)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..9.25 rows=1 width=4) (actual time=0.003..0.022 rows=25 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 225
                Buffers: shared hit=3
Planning:
  Buffers: shared hit=10
Planning Time: 0.258 ms
Execution Time: 0.375 ms
```

</details>

<details>
<summary>1000 · 5 % · open · nord-est · GiST absent</summary>

```text
Limit  (cost=57.45..82.80 rows=3 width=145) (actual time=0.423..0.426 rows=3 loops=1)
  Buffers: shared hit=26
  ->  Result  (cost=57.45..479.95 rows=50 width=145) (actual time=0.423..0.425 rows=3 loops=1)
        Buffers: shared hit=26
        ->  Sort  (cost=57.45..57.58 rows=50 width=144) (actual time=0.394..0.395 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=23
              ->  Nested Loop Left Join  (cost=8.64..56.81 rows=50 width=144) (actual time=0.041..0.380 rows=50 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=23
                    ->  Hash Semi Join  (cost=8.62..41.81 rows=50 width=112) (actual time=0.034..0.227 rows=50 loops=1)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=23
                          ->  Seq Scan on pharmacies p  (cost=0.00..30.00 rows=1000 width=112) (actual time=0.003..0.127 rows=1000 loops=1)
                                Buffers: shared hit=20
                          ->  Hash  (cost=8.00..8.00 rows=50 width=4) (actual time=0.026..0.026 rows=50 loops=1)
                                Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                Buffers: shared hit=3
                                ->  Seq Scan on duty_rota d  (cost=0.00..8.00 rows=50 width=4) (actual time=0.003..0.021 rows=50 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=3
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=50)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=50)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=50)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..9.25 rows=1 width=4) (actual time=0.003..0.023 rows=25 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 225
                Buffers: shared hit=3
Planning:
  Buffers: shared hit=10
Planning Time: 0.246 ms
Execution Time: 0.447 ms
```

</details>

<details>
<summary>1000 · 5 % · open · sud-ouest · GiST absent</summary>

```text
Limit  (cost=57.45..82.80 rows=3 width=145) (actual time=0.360..0.363 rows=3 loops=1)
  Buffers: shared hit=26
  ->  Result  (cost=57.45..479.95 rows=50 width=145) (actual time=0.360..0.362 rows=3 loops=1)
        Buffers: shared hit=26
        ->  Sort  (cost=57.45..57.58 rows=50 width=144) (actual time=0.331..0.332 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=23
              ->  Nested Loop Left Join  (cost=8.64..56.81 rows=50 width=144) (actual time=0.042..0.319 rows=50 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=23
                    ->  Hash Semi Join  (cost=8.62..41.81 rows=50 width=112) (actual time=0.035..0.194 rows=50 loops=1)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=23
                          ->  Seq Scan on pharmacies p  (cost=0.00..30.00 rows=1000 width=112) (actual time=0.004..0.099 rows=1000 loops=1)
                                Buffers: shared hit=20
                          ->  Hash  (cost=8.00..8.00 rows=50 width=4) (actual time=0.026..0.026 rows=50 loops=1)
                                Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                Buffers: shared hit=3
                                ->  Seq Scan on duty_rota d  (cost=0.00..8.00 rows=50 width=4) (actual time=0.003..0.021 rows=50 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=3
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=50)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=50)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=50)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..9.25 rows=1 width=4) (actual time=0.003..0.022 rows=25 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 225
                Buffers: shared hit=3
Planning:
  Buffers: shared hit=10
Planning Time: 0.255 ms
Execution Time: 0.385 ms
```

</details>

<details>
<summary>1000 · 5 % · 24h · centre · GiST absent</summary>

```text
Limit  (cost=523.27..548.62 rows=3 width=145) (actual time=0.232..0.234 rows=3 loops=1)
  Buffers: shared hit=159
  ->  Result  (cost=523.27..734.52 rows=25 width=145) (actual time=0.231..0.233 rows=3 loops=1)
        Buffers: shared hit=159
        ->  Sort  (cost=523.27..523.33 rows=25 width=144) (actual time=0.204..0.205 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=156
              ->  Nested Loop Left Join  (cost=8.41..522.95 rows=25 width=144) (actual time=0.069..0.197 rows=25 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=156
                    ->  Nested Loop  (cost=8.40..515.45 rows=25 width=112) (actual time=0.062..0.128 rows=25 loops=1)
                          Buffers: shared hit=156
                          ->  HashAggregate  (cost=8.12..8.62 rows=50 width=4) (actual time=0.030..0.036 rows=50 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 24kB
                                Buffers: shared hit=3
                                ->  Seq Scan on duty_rota d  (cost=0.00..8.00 rows=50 width=4) (actual time=0.004..0.022 rows=50 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=3
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.28..10.47 rows=1 width=112) (actual time=0.002..0.002 rows=0 loops=50)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (hashed SubPlan 4)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=153
                                SubPlan 4
                                  ->  Seq Scan on duty_rota d_2  (cost=0.00..9.25 rows=1 width=4) (actual time=0.003..0.022 rows=25 loops=1)
                                        Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 225
                                        Buffers: shared hit=3
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.002 rows=0 loops=25)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=25)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=25)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..9.25 rows=1 width=4) (actual time=0.003..0.022 rows=25 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 225
                Buffers: shared hit=3
Planning:
  Buffers: shared hit=10
Planning Time: 0.317 ms
Execution Time: 0.262 ms
```

</details>

<details>
<summary>1000 · 5 % · 24h · nord-est · GiST absent</summary>

```text
Limit  (cost=523.27..548.62 rows=3 width=145) (actual time=0.230..0.232 rows=3 loops=1)
  Buffers: shared hit=159
  ->  Result  (cost=523.27..734.52 rows=25 width=145) (actual time=0.229..0.231 rows=3 loops=1)
        Buffers: shared hit=159
        ->  Sort  (cost=523.27..523.33 rows=25 width=144) (actual time=0.202..0.203 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=156
              ->  Nested Loop Left Join  (cost=8.41..522.95 rows=25 width=144) (actual time=0.069..0.195 rows=25 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=156
                    ->  Nested Loop  (cost=8.40..515.45 rows=25 width=112) (actual time=0.062..0.128 rows=25 loops=1)
                          Buffers: shared hit=156
                          ->  HashAggregate  (cost=8.12..8.62 rows=50 width=4) (actual time=0.030..0.035 rows=50 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 24kB
                                Buffers: shared hit=3
                                ->  Seq Scan on duty_rota d  (cost=0.00..8.00 rows=50 width=4) (actual time=0.004..0.022 rows=50 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=3
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.28..10.47 rows=1 width=112) (actual time=0.002..0.002 rows=0 loops=50)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (hashed SubPlan 4)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=153
                                SubPlan 4
                                  ->  Seq Scan on duty_rota d_2  (cost=0.00..9.25 rows=1 width=4) (actual time=0.003..0.022 rows=25 loops=1)
                                        Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 225
                                        Buffers: shared hit=3
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=25)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=25)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=25)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..9.25 rows=1 width=4) (actual time=0.003..0.022 rows=25 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 225
                Buffers: shared hit=3
Planning:
  Buffers: shared hit=10
Planning Time: 0.299 ms
Execution Time: 0.261 ms
```

</details>

<details>
<summary>1000 · 5 % · 24h · sud-ouest · GiST absent</summary>

```text
Limit  (cost=523.27..548.62 rows=3 width=145) (actual time=0.229..0.231 rows=3 loops=1)
  Buffers: shared hit=159
  ->  Result  (cost=523.27..734.52 rows=25 width=145) (actual time=0.229..0.230 rows=3 loops=1)
        Buffers: shared hit=159
        ->  Sort  (cost=523.27..523.33 rows=25 width=144) (actual time=0.201..0.202 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=156
              ->  Nested Loop Left Join  (cost=8.41..522.95 rows=25 width=144) (actual time=0.068..0.194 rows=25 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=156
                    ->  Nested Loop  (cost=8.40..515.45 rows=25 width=112) (actual time=0.061..0.127 rows=25 loops=1)
                          Buffers: shared hit=156
                          ->  HashAggregate  (cost=8.12..8.62 rows=50 width=4) (actual time=0.030..0.035 rows=50 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 24kB
                                Buffers: shared hit=3
                                ->  Seq Scan on duty_rota d  (cost=0.00..8.00 rows=50 width=4) (actual time=0.004..0.022 rows=50 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=3
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.28..10.47 rows=1 width=112) (actual time=0.002..0.002 rows=0 loops=50)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (hashed SubPlan 4)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=153
                                SubPlan 4
                                  ->  Seq Scan on duty_rota d_2  (cost=0.00..9.25 rows=1 width=4) (actual time=0.003..0.022 rows=25 loops=1)
                                        Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 225
                                        Buffers: shared hit=3
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=25)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=25)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=25)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..9.25 rows=1 width=4) (actual time=0.003..0.022 rows=25 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 225
                Buffers: shared hit=3
Planning:
  Buffers: shared hit=10
Planning Time: 0.293 ms
Execution Time: 0.260 ms
```

</details>

<details>
<summary>1000 · 50 % · open · centre · GiST présent</summary>

```text
Limit  (cost=0.43..29.20 rows=3 width=145) (actual time=0.214..0.230 rows=3 loops=1)
  Buffers: shared hit=28
  ->  Nested Loop Left Join  (cost=0.43..4775.76 rows=498 width=145) (actual time=0.213..0.230 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=28
        ->  Nested Loop Semi Join  (cost=0.42..489.14 rows=500 width=112) (actual time=0.088..0.096 rows=3 loops=1)
              Buffers: shared hit=21
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.14..133.64 rows=1000 width=112) (actual time=0.081..0.086 rows=4 loops=1)
                    Order By: (geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography)
                    Buffers: shared hit=9
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.28..0.35 rows=1 width=4) (actual time=0.002..0.002 rows=1 loops=4)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=12
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..24.50 rows=3 width=4) (actual time=0.004..0.082 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 450
                Buffers: shared hit=7
Planning:
  Buffers: shared hit=15
Planning Time: 0.262 ms
Execution Time: 0.253 ms
```

</details>

<details>
<summary>1000 · 50 % · open · nord-est · GiST présent</summary>

```text
Limit  (cost=0.43..29.20 rows=3 width=145) (actual time=0.177..0.196 rows=3 loops=1)
  Buffers: shared hit=29
  ->  Nested Loop Left Join  (cost=0.43..4775.76 rows=498 width=145) (actual time=0.177..0.195 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=29
        ->  Nested Loop Semi Join  (cost=0.42..489.14 rows=500 width=112) (actual time=0.040..0.051 rows=3 loops=1)
              Buffers: shared hit=22
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.14..133.64 rows=1000 width=112) (actual time=0.034..0.040 rows=5 loops=1)
                    Order By: (geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography)
                    Buffers: shared hit=8
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.28..0.35 rows=1 width=4) (actual time=0.002..0.002 rows=1 loops=5)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=14
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..24.50 rows=3 width=4) (actual time=0.004..0.092 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 450
                Buffers: shared hit=7
Planning:
  Buffers: shared hit=15
Planning Time: 0.261 ms
Execution Time: 0.218 ms
```

</details>

<details>
<summary>1000 · 50 % · open · sud-ouest · GiST présent</summary>

```text
Limit  (cost=0.43..29.20 rows=3 width=145) (actual time=0.446..0.469 rows=3 loops=1)
  Buffers: shared hit=27
  ->  Nested Loop Left Join  (cost=0.43..4775.76 rows=498 width=145) (actual time=0.446..0.469 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=27
        ->  Nested Loop Semi Join  (cost=0.42..489.14 rows=500 width=112) (actual time=0.133..0.147 rows=3 loops=1)
              Buffers: shared hit=20
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.14..133.64 rows=1000 width=112) (actual time=0.127..0.134 rows=4 loops=1)
                    Order By: (geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography)
                    Buffers: shared hit=8
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.28..0.35 rows=1 width=4) (actual time=0.002..0.002 rows=1 loops=4)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=12
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..24.50 rows=3 width=4) (actual time=0.007..0.237 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 450
                Buffers: shared hit=7
Planning:
  Buffers: shared hit=15
Planning Time: 0.416 ms
Execution Time: 0.505 ms
```

</details>

<details>
<summary>1000 · 50 % · 24h · centre · GiST présent</summary>

```text
Limit  (cost=0.43..130.38 rows=3 width=145) (actual time=0.332..0.353 rows=3 loops=1)
  Buffers: shared hit=36
  ->  Nested Loop Left Join  (cost=0.43..10786.20 rows=249 width=145) (actual time=0.332..0.352 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=36
        ->  Nested Loop Semi Join  (cost=0.42..8642.89 rows=250 width=112) (actual time=0.210..0.222 rows=3 loops=1)
              Buffers: shared hit=29
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.14..8441.14 rows=500 width=112) (actual time=0.206..0.214 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 6
                    Buffers: shared hit=20
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..24.50 rows=3 width=4) (actual time=0.005..0.082 rows=250 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 450
                            Buffers: shared hit=7
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.28..0.40 rows=1 width=4) (actual time=0.002..0.002 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..24.50 rows=3 width=4) (actual time=0.003..0.081 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 450
                Buffers: shared hit=7
Planning:
  Buffers: shared hit=15
Planning Time: 0.329 ms
Execution Time: 0.379 ms
```

</details>

<details>
<summary>1000 · 50 % · 24h · nord-est · GiST présent</summary>

```text
Limit  (cost=0.43..130.38 rows=3 width=145) (actual time=0.336..0.357 rows=3 loops=1)
  Buffers: shared hit=42
  ->  Nested Loop Left Join  (cost=0.43..10786.20 rows=249 width=145) (actual time=0.336..0.356 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=42
        ->  Nested Loop Semi Join  (cost=0.42..8642.89 rows=250 width=112) (actual time=0.195..0.207 rows=3 loops=1)
              Buffers: shared hit=35
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.14..8441.14 rows=500 width=112) (actual time=0.191..0.199 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 13
                    Buffers: shared hit=26
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..24.50 rows=3 width=4) (actual time=0.005..0.084 rows=250 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 450
                            Buffers: shared hit=7
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.28..0.40 rows=1 width=4) (actual time=0.002..0.002 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..24.50 rows=3 width=4) (actual time=0.003..0.097 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 450
                Buffers: shared hit=7
Planning:
  Buffers: shared hit=15
Planning Time: 0.314 ms
Execution Time: 0.383 ms
```

</details>

<details>
<summary>1000 · 50 % · 24h · sud-ouest · GiST présent</summary>

```text
Limit  (cost=0.43..130.38 rows=3 width=145) (actual time=0.307..0.323 rows=3 loops=1)
  Buffers: shared hit=33
  ->  Nested Loop Left Join  (cost=0.43..10786.20 rows=249 width=145) (actual time=0.307..0.323 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=33
        ->  Nested Loop Semi Join  (cost=0.42..8642.89 rows=250 width=112) (actual time=0.186..0.194 rows=3 loops=1)
              Buffers: shared hit=26
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.14..8441.14 rows=500 width=112) (actual time=0.183..0.187 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 3
                    Buffers: shared hit=17
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..24.50 rows=3 width=4) (actual time=0.004..0.082 rows=250 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 450
                            Buffers: shared hit=7
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.28..0.40 rows=1 width=4) (actual time=0.002..0.002 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..24.50 rows=3 width=4) (actual time=0.003..0.079 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 450
                Buffers: shared hit=7
Planning:
  Buffers: shared hit=15
Planning Time: 0.327 ms
Execution Time: 0.349 ms
```

</details>

<details>
<summary>1000 · 50 % · open · centre · GiST absent</summary>

```text
Limit  (cost=221.35..247.09 rows=3 width=145) (actual time=1.687..1.690 rows=3 loops=1)
  Buffers: shared hit=34
  ->  Result  (cost=221.35..4494.19 rows=498 width=145) (actual time=1.687..1.689 rows=3 loops=1)
        Buffers: shared hit=34
        ->  Sort  (cost=221.35..222.60 rows=498 width=144) (actual time=1.570..1.571 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=27
              ->  Nested Loop Left Join  (cost=27.26..214.92 rows=498 width=144) (actual time=0.119..1.473 rows=500 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=27
                    ->  Hash Semi Join  (cost=27.25..65.44 rows=500 width=112) (actual time=0.112..0.347 rows=500 loops=1)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=27
                          ->  Seq Scan on pharmacies p  (cost=0.00..30.00 rows=1000 width=112) (actual time=0.004..0.118 rows=1000 loops=1)
                                Buffers: shared hit=20
                          ->  Hash  (cost=21.00..21.00 rows=500 width=4) (actual time=0.106..0.106 rows=500 loops=1)
                                Buckets: 1024  Batches: 1  Memory Usage: 26kB
                                Buffers: shared hit=7
                                ->  Seq Scan on duty_rota d  (cost=0.00..21.00 rows=500 width=4) (actual time=0.003..0.065 rows=500 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=7
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=500)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=500)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=500)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..24.50 rows=3 width=4) (actual time=0.004..0.080 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 450
                Buffers: shared hit=7
Planning:
  Buffers: shared hit=15
Planning Time: 0.255 ms
Execution Time: 1.712 ms
```

</details>

<details>
<summary>1000 · 50 % · open · nord-est · GiST absent</summary>

```text
Limit  (cost=221.35..247.09 rows=3 width=145) (actual time=1.705..1.707 rows=3 loops=1)
  Buffers: shared hit=34
  ->  Result  (cost=221.35..4494.19 rows=498 width=145) (actual time=1.704..1.706 rows=3 loops=1)
        Buffers: shared hit=34
        ->  Sort  (cost=221.35..222.60 rows=498 width=144) (actual time=1.586..1.587 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=27
              ->  Nested Loop Left Join  (cost=27.26..214.92 rows=498 width=144) (actual time=0.118..1.485 rows=500 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=27
                    ->  Hash Semi Join  (cost=27.25..65.44 rows=500 width=112) (actual time=0.111..0.349 rows=500 loops=1)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=27
                          ->  Seq Scan on pharmacies p  (cost=0.00..30.00 rows=1000 width=112) (actual time=0.003..0.113 rows=1000 loops=1)
                                Buffers: shared hit=20
                          ->  Hash  (cost=21.00..21.00 rows=500 width=4) (actual time=0.106..0.106 rows=500 loops=1)
                                Buckets: 1024  Batches: 1  Memory Usage: 26kB
                                Buffers: shared hit=7
                                ->  Seq Scan on duty_rota d  (cost=0.00..21.00 rows=500 width=4) (actual time=0.003..0.064 rows=500 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=7
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=500)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=500)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=500)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..24.50 rows=3 width=4) (actual time=0.004..0.081 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 450
                Buffers: shared hit=7
Planning:
  Buffers: shared hit=15
Planning Time: 0.253 ms
Execution Time: 1.729 ms
```

</details>

<details>
<summary>1000 · 50 % · open · sud-ouest · GiST absent</summary>

```text
Limit  (cost=221.35..247.09 rows=3 width=145) (actual time=1.689..1.692 rows=3 loops=1)
  Buffers: shared hit=34
  ->  Result  (cost=221.35..4494.19 rows=498 width=145) (actual time=1.689..1.691 rows=3 loops=1)
        Buffers: shared hit=34
        ->  Sort  (cost=221.35..222.60 rows=498 width=144) (actual time=1.572..1.573 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=27
              ->  Nested Loop Left Join  (cost=27.26..214.92 rows=498 width=144) (actual time=0.118..1.475 rows=500 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=27
                    ->  Hash Semi Join  (cost=27.25..65.44 rows=500 width=112) (actual time=0.111..0.348 rows=500 loops=1)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=27
                          ->  Seq Scan on pharmacies p  (cost=0.00..30.00 rows=1000 width=112) (actual time=0.003..0.118 rows=1000 loops=1)
                                Buffers: shared hit=20
                          ->  Hash  (cost=21.00..21.00 rows=500 width=4) (actual time=0.106..0.106 rows=500 loops=1)
                                Buckets: 1024  Batches: 1  Memory Usage: 26kB
                                Buffers: shared hit=7
                                ->  Seq Scan on duty_rota d  (cost=0.00..21.00 rows=500 width=4) (actual time=0.003..0.064 rows=500 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=7
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=500)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=500)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=500)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..24.50 rows=3 width=4) (actual time=0.004..0.080 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 450
                Buffers: shared hit=7
Planning:
  Buffers: shared hit=15
Planning Time: 0.253 ms
Execution Time: 1.713 ms
```

</details>

<details>
<summary>1000 · 50 % · 24h · centre · GiST absent</summary>

```text
Limit  (cost=4507.71..4533.45 rows=3 width=145) (actual time=2.180..2.182 rows=3 loops=1)
  Buffers: shared hit=3014
  ->  Result  (cost=4507.71..6644.13 rows=249 width=145) (actual time=2.179..2.181 rows=3 loops=1)
        Buffers: shared hit=3014
        ->  Sort  (cost=4507.71..4508.33 rows=249 width=144) (actual time=2.058..2.059 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=3007
              ->  Nested Loop Left Join  (cost=22.54..4504.49 rows=249 width=144) (actual time=0.147..2.004 rows=250 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=3007
                    ->  Nested Loop  (cost=22.52..4429.75 rows=250 width=112) (actual time=0.140..1.329 rows=250 loops=1)
                          Buffers: shared hit=3007
                          ->  HashAggregate  (cost=22.25..27.25 rows=500 width=4) (actual time=0.126..0.188 rows=500 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 73kB
                                Buffers: shared hit=7
                                ->  Seq Scan on duty_rota d  (cost=0.00..21.00 rows=500 width=4) (actual time=0.004..0.063 rows=500 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=7
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.28..8.80 rows=1 width=112) (actual time=0.002..0.002 rows=0 loops=500)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=3000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.28..8.31 rows=1 width=0) (actual time=0.001..0.001 rows=0 loops=500)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=1500
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=250)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=250)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=250)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..24.50 rows=3 width=4) (actual time=0.003..0.083 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 450
                Buffers: shared hit=7
Planning:
  Buffers: shared hit=15
Planning Time: 0.307 ms
Execution Time: 2.212 ms
```

</details>

<details>
<summary>1000 · 50 % · 24h · nord-est · GiST absent</summary>

```text
Limit  (cost=4507.71..4533.45 rows=3 width=145) (actual time=2.401..2.404 rows=3 loops=1)
  Buffers: shared hit=3014
  ->  Result  (cost=4507.71..6644.13 rows=249 width=145) (actual time=2.401..2.403 rows=3 loops=1)
        Buffers: shared hit=3014
        ->  Sort  (cost=4507.71..4508.33 rows=249 width=144) (actual time=2.276..2.277 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=3007
              ->  Nested Loop Left Join  (cost=22.54..4504.49 rows=249 width=144) (actual time=0.368..2.221 rows=250 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=3007
                    ->  Nested Loop  (cost=22.52..4429.75 rows=250 width=112) (actual time=0.354..1.561 rows=250 loops=1)
                          Buffers: shared hit=3007
                          ->  HashAggregate  (cost=22.25..27.25 rows=500 width=4) (actual time=0.336..0.399 rows=500 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 73kB
                                Buffers: shared hit=7
                                ->  Seq Scan on duty_rota d  (cost=0.00..21.00 rows=500 width=4) (actual time=0.006..0.192 rows=500 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=7
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.28..8.80 rows=1 width=112) (actual time=0.002..0.002 rows=0 loops=500)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=3000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.28..8.31 rows=1 width=0) (actual time=0.001..0.001 rows=0 loops=500)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=1500
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=250)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=250)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=250)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..24.50 rows=3 width=4) (actual time=0.003..0.086 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 450
                Buffers: shared hit=7
Planning:
  Buffers: shared hit=15
Planning Time: 0.483 ms
Execution Time: 2.448 ms
```

</details>

<details>
<summary>1000 · 50 % · 24h · sud-ouest · GiST absent</summary>

```text
Limit  (cost=4507.71..4533.45 rows=3 width=145) (actual time=2.167..2.169 rows=3 loops=1)
  Buffers: shared hit=3014
  ->  Result  (cost=4507.71..6644.13 rows=249 width=145) (actual time=2.167..2.168 rows=3 loops=1)
        Buffers: shared hit=3014
        ->  Sort  (cost=4507.71..4508.33 rows=249 width=144) (actual time=2.049..2.050 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=3007
              ->  Nested Loop Left Join  (cost=22.54..4504.49 rows=249 width=144) (actual time=0.146..1.995 rows=250 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=3007
                    ->  Nested Loop  (cost=22.52..4429.75 rows=250 width=112) (actual time=0.139..1.339 rows=250 loops=1)
                          Buffers: shared hit=3007
                          ->  HashAggregate  (cost=22.25..27.25 rows=500 width=4) (actual time=0.126..0.184 rows=500 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 73kB
                                Buffers: shared hit=7
                                ->  Seq Scan on duty_rota d  (cost=0.00..21.00 rows=500 width=4) (actual time=0.004..0.063 rows=500 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 200
                                      Buffers: shared hit=7
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.28..8.80 rows=1 width=112) (actual time=0.002..0.002 rows=0 loops=500)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=3000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.28..8.31 rows=1 width=0) (actual time=0.001..0.001 rows=0 loops=500)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=1500
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=250)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=250)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=250)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..24.50 rows=3 width=4) (actual time=0.003..0.080 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 450
                Buffers: shared hit=7
Planning:
  Buffers: shared hit=15
Planning Time: 0.298 ms
Execution Time: 2.198 ms
```

</details>

<details>
<summary>10000 · 5 % · open · centre · GiST présent</summary>

```text
Limit  (cost=0.45..52.23 rows=3 width=146) (actual time=0.395..0.567 rows=3 loops=1)
  Buffers: shared hit=222
  ->  Nested Loop Left Join  (cost=0.45..8596.26 rows=498 width=146) (actual time=0.395..0.566 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=222
        ->  Nested Loop Semi Join  (cost=0.43..4307.15 rows=500 width=113) (actual time=0.141..0.303 rows=3 loops=1)
              Buffers: shared hit=186
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.15..1035.15 rows=10000 width=113) (actual time=0.080..0.245 rows=53 loops=1)
                    Order By: (geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography)
                    Buffers: shared hit=60
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.28..0.33 rows=1 width=4) (actual time=0.001..0.001 rows=0 loops=53)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=126
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..98.50 rows=2 width=4) (actual time=0.003..0.206 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 2250
                Buffers: shared hit=36
Planning:
  Buffers: shared hit=15
Planning Time: 0.265 ms
Execution Time: 0.590 ms
```

</details>

<details>
<summary>10000 · 5 % · open · nord-est · GiST présent</summary>

```text
Limit  (cost=0.45..52.23 rows=3 width=146) (actual time=0.402..0.485 rows=3 loops=1)
  Buffers: shared hit=216
  ->  Nested Loop Left Join  (cost=0.45..8596.26 rows=498 width=146) (actual time=0.402..0.484 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=216
        ->  Nested Loop Semi Join  (cost=0.43..4307.15 rows=500 width=113) (actual time=0.147..0.220 rows=3 loops=1)
              Buffers: shared hit=180
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.15..1035.15 rows=10000 width=113) (actual time=0.047..0.164 rows=54 loops=1)
                    Order By: (geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography)
                    Buffers: shared hit=59
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.28..0.33 rows=1 width=4) (actual time=0.001..0.001 rows=0 loops=54)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=121
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..98.50 rows=2 width=4) (actual time=0.003..0.208 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 2250
                Buffers: shared hit=36
Planning:
  Buffers: shared hit=15
Planning Time: 0.261 ms
Execution Time: 0.509 ms
```

</details>

<details>
<summary>10000 · 5 % · open · sud-ouest · GiST présent</summary>

```text
Limit  (cost=0.45..52.23 rows=3 width=146) (actual time=0.345..0.561 rows=3 loops=1)
  Buffers: shared hit=305
  ->  Nested Loop Left Join  (cost=0.45..8596.26 rows=498 width=146) (actual time=0.345..0.560 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=305
        ->  Nested Loop Semi Join  (cost=0.43..4307.15 rows=500 width=113) (actual time=0.080..0.286 rows=3 loops=1)
              Buffers: shared hit=269
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.15..1035.15 rows=10000 width=113) (actual time=0.046..0.204 rows=81 loops=1)
                    Order By: (geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography)
                    Buffers: shared hit=85
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.28..0.33 rows=1 width=4) (actual time=0.001..0.001 rows=0 loops=81)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=184
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..98.50 rows=2 width=4) (actual time=0.007..0.214 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 2250
                Buffers: shared hit=36
Planning:
  Buffers: shared hit=15
Planning Time: 0.268 ms
Execution Time: 0.584 ms
```

</details>

<details>
<summary>10000 · 5 % · 24h · centre · GiST présent</summary>

```text
Limit  (cost=0.45..1061.12 rows=3 width=146) (actual time=0.772..1.400 rows=3 loops=1)
  Buffers: shared hit=324
  ->  Nested Loop Left Join  (cost=0.45..88036.70 rows=249 width=146) (actual time=0.772..1.399 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=324
        ->  Nested Loop Semi Join  (cost=0.43..85892.15 rows=250 width=113) (actual time=0.505..1.114 rows=3 loops=1)
              Buffers: shared hit=288
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.15..84160.15 rows=5000 width=113) (actual time=0.501..1.100 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 230
                    Buffers: shared hit=279
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..98.50 rows=2 width=4) (actual time=0.005..0.215 rows=250 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 2250
                            Buffers: shared hit=36
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.28..0.35 rows=1 width=4) (actual time=0.004..0.004 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.004..0.004 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.004..0.004 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..98.50 rows=2 width=4) (actual time=0.003..0.217 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 2250
                Buffers: shared hit=36
Planning:
  Buffers: shared hit=15
Planning Time: 0.519 ms
Execution Time: 1.431 ms
```

</details>

<details>
<summary>10000 · 5 % · 24h · nord-est · GiST présent</summary>

```text
Limit  (cost=0.45..1061.12 rows=3 width=146) (actual time=0.674..0.984 rows=3 loops=1)
  Buffers: shared hit=295
  ->  Nested Loop Left Join  (cost=0.45..88036.70 rows=249 width=146) (actual time=0.674..0.983 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=295
        ->  Nested Loop Semi Join  (cost=0.43..85892.15 rows=250 width=113) (actual time=0.420..0.720 rows=3 loops=1)
              Buffers: shared hit=259
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.15..84160.15 rows=5000 width=113) (actual time=0.415..0.710 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 200
                    Buffers: shared hit=250
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..98.50 rows=2 width=4) (actual time=0.004..0.208 rows=250 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 2250
                            Buffers: shared hit=36
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.28..0.35 rows=1 width=4) (actual time=0.002..0.002 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..98.50 rows=2 width=4) (actual time=0.003..0.208 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 2250
                Buffers: shared hit=36
Planning:
  Buffers: shared hit=15
Planning Time: 0.308 ms
Execution Time: 1.010 ms
```

</details>

<details>
<summary>10000 · 5 % · 24h · sud-ouest · GiST présent</summary>

```text
Limit  (cost=0.45..1061.12 rows=3 width=146) (actual time=0.559..0.803 rows=3 loops=1)
  Buffers: shared hit=249
  ->  Nested Loop Left Join  (cost=0.45..88036.70 rows=249 width=146) (actual time=0.559..0.802 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=249
        ->  Nested Loop Semi Join  (cost=0.43..85892.15 rows=250 width=113) (actual time=0.309..0.544 rows=3 loops=1)
              Buffers: shared hit=213
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.15..84160.15 rows=5000 width=113) (actual time=0.305..0.535 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 161
                    Buffers: shared hit=204
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..98.50 rows=2 width=4) (actual time=0.004..0.213 rows=250 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 2250
                            Buffers: shared hit=36
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.28..0.35 rows=1 width=4) (actual time=0.002..0.002 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..98.50 rows=2 width=4) (actual time=0.002..0.204 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 2250
                Buffers: shared hit=36
Planning:
  Buffers: shared hit=15
Planning Time: 0.302 ms
Execution Time: 0.828 ms
```

</details>

<details>
<summary>10000 · 5 % · open · centre · GiST absent</summary>

```text
Limit  (cost=523.98..549.73 rows=3 width=146) (actual time=3.655..3.658 rows=3 loops=1)
  Buffers: shared hit=216
  ->  Result  (cost=523.98..4799.31 rows=498 width=146) (actual time=3.655..3.658 rows=3 loops=1)
        Buffers: shared hit=216
        ->  Sort  (cost=523.98..525.22 rows=498 width=145) (actual time=3.234..3.235 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=180
              ->  Nested Loop Left Join  (cost=92.26..517.54 rows=498 width=145) (actual time=0.249..3.134 rows=500 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=180
                    ->  Hash Semi Join  (cost=92.25..368.06 rows=500 width=113) (actual time=0.242..1.911 rows=500 loops=1)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=180
                          ->  Seq Scan on pharmacies p  (cost=0.00..244.00 rows=10000 width=113) (actual time=0.004..1.007 rows=10000 loops=1)
                                Buffers: shared hit=144
                          ->  Hash  (cost=86.00..86.00 rows=500 width=4) (actual time=0.234..0.234 rows=500 loops=1)
                                Buckets: 1024  Batches: 1  Memory Usage: 26kB
                                Buffers: shared hit=36
                                ->  Seq Scan on duty_rota d  (cost=0.00..86.00 rows=500 width=4) (actual time=0.003..0.191 rows=500 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 2000
                                      Buffers: shared hit=36
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=500)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=500)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=500)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..98.50 rows=2 width=4) (actual time=0.004..0.366 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 2250
                Buffers: shared hit=36
Planning:
  Buffers: shared hit=15
Planning Time: 0.263 ms
Execution Time: 3.682 ms
```

</details>

<details>
<summary>10000 · 5 % · open · nord-est · GiST absent</summary>

```text
Limit  (cost=523.98..549.73 rows=3 width=146) (actual time=3.612..3.614 rows=3 loops=1)
  Buffers: shared hit=216
  ->  Result  (cost=523.98..4799.31 rows=498 width=146) (actual time=3.611..3.614 rows=3 loops=1)
        Buffers: shared hit=216
        ->  Sort  (cost=523.98..525.22 rows=498 width=145) (actual time=3.364..3.365 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=180
              ->  Nested Loop Left Join  (cost=92.26..517.54 rows=498 width=145) (actual time=0.375..3.264 rows=500 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=180
                    ->  Hash Semi Join  (cost=92.25..368.06 rows=500 width=113) (actual time=0.367..2.025 rows=500 loops=1)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=180
                          ->  Seq Scan on pharmacies p  (cost=0.00..244.00 rows=10000 width=113) (actual time=0.004..1.009 rows=10000 loops=1)
                                Buffers: shared hit=144
                          ->  Hash  (cost=86.00..86.00 rows=500 width=4) (actual time=0.360..0.360 rows=500 loops=1)
                                Buckets: 1024  Batches: 1  Memory Usage: 26kB
                                Buffers: shared hit=36
                                ->  Seq Scan on duty_rota d  (cost=0.00..86.00 rows=500 width=4) (actual time=0.003..0.299 rows=500 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 2000
                                      Buffers: shared hit=36
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=500)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=500)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=500)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..98.50 rows=2 width=4) (actual time=0.004..0.206 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 2250
                Buffers: shared hit=36
Planning:
  Buffers: shared hit=15
Planning Time: 0.258 ms
Execution Time: 3.637 ms
```

</details>

<details>
<summary>10000 · 5 % · open · sud-ouest · GiST absent</summary>

```text
Limit  (cost=523.98..549.73 rows=3 width=146) (actual time=3.412..3.415 rows=3 loops=1)
  Buffers: shared hit=216
  ->  Result  (cost=523.98..4799.31 rows=498 width=146) (actual time=3.412..3.414 rows=3 loops=1)
        Buffers: shared hit=216
        ->  Sort  (cost=523.98..525.22 rows=498 width=145) (actual time=3.147..3.148 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=180
              ->  Nested Loop Left Join  (cost=92.26..517.54 rows=498 width=145) (actual time=0.246..3.050 rows=500 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=180
                    ->  Hash Semi Join  (cost=92.25..368.06 rows=500 width=113) (actual time=0.238..1.861 rows=500 loops=1)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=180
                          ->  Seq Scan on pharmacies p  (cost=0.00..244.00 rows=10000 width=113) (actual time=0.004..0.974 rows=10000 loops=1)
                                Buffers: shared hit=144
                          ->  Hash  (cost=86.00..86.00 rows=500 width=4) (actual time=0.230..0.231 rows=500 loops=1)
                                Buckets: 1024  Batches: 1  Memory Usage: 26kB
                                Buffers: shared hit=36
                                ->  Seq Scan on duty_rota d  (cost=0.00..86.00 rows=500 width=4) (actual time=0.003..0.187 rows=500 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 2000
                                      Buffers: shared hit=36
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=500)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=500)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=500)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..98.50 rows=2 width=4) (actual time=0.003..0.222 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 2250
                Buffers: shared hit=36
Planning:
  Buffers: shared hit=15
Planning Time: 0.273 ms
Execution Time: 3.437 ms
```

</details>

<details>
<summary>10000 · 5 % · 24h · centre · GiST absent</summary>

```text
Limit  (cost=4974.89..5000.65 rows=3 width=146) (actual time=2.531..2.534 rows=3 loops=1)
  Buffers: shared hit=3072
  ->  Result  (cost=4974.89..7112.56 rows=249 width=146) (actual time=2.531..2.533 rows=3 loops=1)
        Buffers: shared hit=3072
        ->  Sort  (cost=4974.89..4975.52 rows=249 width=145) (actual time=2.287..2.288 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=3036
              ->  Nested Loop Left Join  (cost=87.55..4971.68 rows=249 width=145) (actual time=0.274..2.231 rows=250 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=3036
                    ->  Nested Loop  (cost=87.53..4896.94 rows=250 width=113) (actual time=0.267..1.545 rows=250 loops=1)
                          Buffers: shared hit=3036
                          ->  HashAggregate  (cost=87.25..92.25 rows=500 width=4) (actual time=0.254..0.313 rows=500 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 73kB
                                Buffers: shared hit=36
                                ->  Seq Scan on duty_rota d  (cost=0.00..86.00 rows=500 width=4) (actual time=0.004..0.188 rows=500 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 2000
                                      Buffers: shared hit=36
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.29..10.01 rows=1 width=113) (actual time=0.002..0.002 rows=0 loops=500)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=3000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.28..8.31 rows=1 width=0) (actual time=0.001..0.001 rows=0 loops=500)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=1500
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=250)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=250)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=250)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..98.50 rows=2 width=4) (actual time=0.003..0.203 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 2250
                Buffers: shared hit=36
Planning:
  Buffers: shared hit=15
Planning Time: 0.318 ms
Execution Time: 2.564 ms
```

</details>

<details>
<summary>10000 · 5 % · 24h · nord-est · GiST absent</summary>

```text
Limit  (cost=4974.89..5000.65 rows=3 width=146) (actual time=2.637..2.639 rows=3 loops=1)
  Buffers: shared hit=3072
  ->  Result  (cost=4974.89..7112.56 rows=249 width=146) (actual time=2.637..2.639 rows=3 loops=1)
        Buffers: shared hit=3072
        ->  Sort  (cost=4974.89..4975.52 rows=249 width=145) (actual time=2.384..2.385 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=3036
              ->  Nested Loop Left Join  (cost=87.55..4971.68 rows=249 width=145) (actual time=0.284..2.328 rows=250 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=3036
                    ->  Nested Loop  (cost=87.53..4896.94 rows=250 width=113) (actual time=0.277..1.645 rows=250 loops=1)
                          Buffers: shared hit=3036
                          ->  HashAggregate  (cost=87.25..92.25 rows=500 width=4) (actual time=0.269..0.366 rows=500 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 73kB
                                Buffers: shared hit=36
                                ->  Seq Scan on duty_rota d  (cost=0.00..86.00 rows=500 width=4) (actual time=0.004..0.198 rows=500 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 2000
                                      Buffers: shared hit=36
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.29..10.01 rows=1 width=113) (actual time=0.002..0.002 rows=0 loops=500)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=3000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.28..8.31 rows=1 width=0) (actual time=0.001..0.001 rows=0 loops=500)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=1500
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=250)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=250)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=250)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..98.50 rows=2 width=4) (actual time=0.003..0.211 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 2250
                Buffers: shared hit=36
Planning:
  Buffers: shared hit=15
Planning Time: 0.305 ms
Execution Time: 2.669 ms
```

</details>

<details>
<summary>10000 · 5 % · 24h · sud-ouest · GiST absent</summary>

```text
Limit  (cost=4974.89..5000.65 rows=3 width=146) (actual time=2.880..2.882 rows=3 loops=1)
  Buffers: shared hit=3072
  ->  Result  (cost=4974.89..7112.56 rows=249 width=146) (actual time=2.880..2.882 rows=3 loops=1)
        Buffers: shared hit=3072
        ->  Sort  (cost=4974.89..4975.52 rows=249 width=145) (actual time=2.630..2.631 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=3036
              ->  Nested Loop Left Join  (cost=87.55..4971.68 rows=249 width=145) (actual time=0.497..2.571 rows=250 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=3036
                    ->  Nested Loop  (cost=87.53..4896.94 rows=250 width=113) (actual time=0.490..1.857 rows=250 loops=1)
                          Buffers: shared hit=3036
                          ->  HashAggregate  (cost=87.25..92.25 rows=500 width=4) (actual time=0.482..0.547 rows=500 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 73kB
                                Buffers: shared hit=36
                                ->  Seq Scan on duty_rota d  (cost=0.00..86.00 rows=500 width=4) (actual time=0.008..0.379 rows=500 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 2000
                                      Buffers: shared hit=36
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.29..10.01 rows=1 width=113) (actual time=0.002..0.002 rows=0 loops=500)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=3000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.28..8.31 rows=1 width=0) (actual time=0.001..0.001 rows=0 loops=500)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=1500
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=250)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=250)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=250)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..98.50 rows=2 width=4) (actual time=0.004..0.208 rows=250 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 2250
                Buffers: shared hit=36
Planning:
  Buffers: shared hit=15
Planning Time: 0.297 ms
Execution Time: 2.915 ms
```

</details>

<details>
<summary>10000 · 50 % · open · centre · GiST présent</summary>

```text
Limit  (cost=0.45..29.06 rows=3 width=146) (actual time=1.223..1.243 rows=3 loops=1)
  Buffers: shared hit=95
  ->  Nested Loop Left Join  (cost=0.45..47453.78 rows=4975 width=146) (actual time=1.223..1.242 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=95
        ->  Nested Loop Semi Join  (cost=0.44..4593.15 rows=5000 width=113) (actual time=0.078..0.089 rows=3 loops=1)
              Buffers: shared hit=23
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.15..1039.15 rows=10000 width=113) (actual time=0.070..0.077 rows=5 loops=1)
                    Order By: (geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography)
                    Buffers: shared hit=9
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.35 rows=1 width=4) (actual time=0.002..0.002 rows=1 loops=5)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=14
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..247.00 rows=25 width=4) (actual time=0.004..0.800 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 4500
                Buffers: shared hit=72
Planning:
  Buffers: shared hit=15
Planning Time: 0.266 ms
Execution Time: 1.274 ms
```

</details>

<details>
<summary>10000 · 50 % · open · nord-est · GiST présent</summary>

```text
Limit  (cost=0.45..29.06 rows=3 width=146) (actual time=1.177..1.236 rows=3 loops=1)
  Buffers: shared hit=104
  ->  Nested Loop Left Join  (cost=0.45..47453.78 rows=4975 width=146) (actual time=1.177..1.235 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=104
        ->  Nested Loop Semi Join  (cost=0.44..4593.15 rows=5000 width=113) (actual time=0.051..0.100 rows=3 loops=1)
              Buffers: shared hit=32
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.15..1039.15 rows=10000 width=113) (actual time=0.047..0.086 rows=8 loops=1)
                    Order By: (geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography)
                    Buffers: shared hit=12
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.35 rows=1 width=4) (actual time=0.001..0.001 rows=0 loops=8)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=20
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..247.00 rows=25 width=4) (actual time=0.003..0.787 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 4500
                Buffers: shared hit=72
Planning:
  Buffers: shared hit=15
Planning Time: 0.260 ms
Execution Time: 1.259 ms
```

</details>

<details>
<summary>10000 · 50 % · open · sud-ouest · GiST présent</summary>

```text
Limit  (cost=0.45..29.06 rows=3 width=146) (actual time=1.950..2.069 rows=3 loops=1)
  Buffers: shared hit=92
  ->  Nested Loop Left Join  (cost=0.45..47453.78 rows=4975 width=146) (actual time=1.950..2.067 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=92
        ->  Nested Loop Semi Join  (cost=0.44..4593.15 rows=5000 width=113) (actual time=0.058..0.150 rows=3 loops=1)
              Buffers: shared hit=20
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.15..1039.15 rows=10000 width=113) (actual time=0.048..0.126 rows=4 loops=1)
                    Order By: (geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography)
                    Buffers: shared hit=8
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.35 rows=1 width=4) (actual time=0.004..0.004 rows=1 loops=4)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=12
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.006..0.006 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.005..0.005 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..247.00 rows=25 width=4) (actual time=0.004..1.410 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 4500
                Buffers: shared hit=72
Planning:
  Buffers: shared hit=15
Planning Time: 0.293 ms
Execution Time: 2.098 ms
```

</details>

<details>
<summary>10000 · 50 % · 24h · centre · GiST présent</summary>

```text
Limit  (cost=0.45..130.19 rows=3 width=146) (actual time=2.347..2.365 rows=3 loops=1)
  Buffers: shared hit=163
  ->  Nested Loop Left Join  (cost=0.45..107602.75 rows=2488 width=146) (actual time=2.346..2.364 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=163
        ->  Nested Loop Semi Join  (cost=0.44..86168.15 rows=2500 width=113) (actual time=1.223..1.232 rows=3 loops=1)
              Buffers: shared hit=91
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.15..84189.15 rows=5000 width=113) (actual time=1.219..1.223 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 3
                    Buffers: shared hit=82
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..247.00 rows=25 width=4) (actual time=0.005..0.797 rows=2500 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 4500
                            Buffers: shared hit=72
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.39 rows=1 width=4) (actual time=0.002..0.002 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..247.00 rows=25 width=4) (actual time=0.003..0.791 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 4500
                Buffers: shared hit=72
Planning:
  Buffers: shared hit=15
Planning Time: 0.313 ms
Execution Time: 2.392 ms
```

</details>

<details>
<summary>10000 · 50 % · 24h · nord-est · GiST présent</summary>

```text
Limit  (cost=0.45..130.19 rows=3 width=146) (actual time=2.328..2.385 rows=3 loops=1)
  Buffers: shared hit=169
  ->  Nested Loop Left Join  (cost=0.45..107602.75 rows=2488 width=146) (actual time=2.327..2.384 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=169
        ->  Nested Loop Semi Join  (cost=0.44..86168.15 rows=2500 width=113) (actual time=1.185..1.233 rows=3 loops=1)
              Buffers: shared hit=97
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.15..84189.15 rows=5000 width=113) (actual time=1.181..1.224 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 9
                    Buffers: shared hit=88
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..247.00 rows=25 width=4) (actual time=0.004..0.797 rows=2500 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 4500
                            Buffers: shared hit=72
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.39 rows=1 width=4) (actual time=0.002..0.002 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..247.00 rows=25 width=4) (actual time=0.003..0.810 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 4500
                Buffers: shared hit=72
Planning:
  Buffers: shared hit=15
Planning Time: 0.321 ms
Execution Time: 2.411 ms
```

</details>

<details>
<summary>10000 · 50 % · 24h · sud-ouest · GiST présent</summary>

```text
Limit  (cost=0.45..130.19 rows=3 width=146) (actual time=2.330..2.379 rows=3 loops=1)
  Buffers: shared hit=166
  ->  Nested Loop Left Join  (cost=0.45..107602.75 rows=2488 width=146) (actual time=2.329..2.378 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=166
        ->  Nested Loop Semi Join  (cost=0.44..86168.15 rows=2500 width=113) (actual time=1.188..1.228 rows=3 loops=1)
              Buffers: shared hit=94
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.15..84189.15 rows=5000 width=113) (actual time=1.184..1.218 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 6
                    Buffers: shared hit=85
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..247.00 rows=25 width=4) (actual time=0.004..0.801 rows=2500 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 4500
                            Buffers: shared hit=72
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.39 rows=1 width=4) (actual time=0.002..0.002 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..247.00 rows=25 width=4) (actual time=0.003..0.797 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 4500
                Buffers: shared hit=72
Planning:
  Buffers: shared hit=15
Planning Time: 0.311 ms
Execution Time: 2.405 ms
```

</details>

<details>
<summary>10000 · 50 % · open · centre · GiST absent</summary>

```text
Limit  (cost=2158.18..2183.94 rows=3 width=146) (actual time=17.865..17.871 rows=3 loops=1)
  Buffers: shared hit=288
  ->  Result  (cost=2158.18..44880.99 rows=4975 width=146) (actual time=17.864..17.870 rows=3 loops=1)
        Buffers: shared hit=288
        ->  Sort  (cost=2158.18..2170.61 rows=4975 width=145) (actual time=16.200..16.203 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=216
              ->  Nested Loop Left Join  (cost=274.51..2093.88 rows=4975 width=145) (actual time=1.087..15.254 rows=5000 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=216
                    ->  Hash Semi Join  (cost=274.50..600.38 rows=5000 width=113) (actual time=1.075..3.729 rows=5000 loops=1)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=216
                          ->  Seq Scan on pharmacies p  (cost=0.00..244.00 rows=10000 width=113) (actual time=0.004..1.223 rows=10000 loops=1)
                                Buffers: shared hit=144
                          ->  Hash  (cost=212.00..212.00 rows=5000 width=4) (actual time=1.066..1.067 rows=5000 loops=1)
                                Buckets: 8192  Batches: 1  Memory Usage: 240kB
                                Buffers: shared hit=72
                                ->  Seq Scan on duty_rota d  (cost=0.00..212.00 rows=5000 width=4) (actual time=0.003..0.651 rows=5000 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 2000
                                      Buffers: shared hit=72
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=5000)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=5000)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=5000)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..247.00 rows=25 width=4) (actual time=0.007..1.234 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 4500
                Buffers: shared hit=72
Planning:
  Buffers: shared hit=15
Planning Time: 0.306 ms
Execution Time: 17.903 ms
```

</details>

<details>
<summary>10000 · 50 % · open · nord-est · GiST absent</summary>

```text
Limit  (cost=2158.18..2183.94 rows=3 width=146) (actual time=17.346..17.350 rows=3 loops=1)
  Buffers: shared hit=288
  ->  Result  (cost=2158.18..44880.99 rows=4975 width=146) (actual time=17.346..17.349 rows=3 loops=1)
        Buffers: shared hit=288
        ->  Sort  (cost=2158.18..2170.61 rows=4975 width=145) (actual time=16.179..16.181 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=216
              ->  Nested Loop Left Join  (cost=274.51..2093.88 rows=4975 width=145) (actual time=1.101..15.204 rows=5000 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=216
                    ->  Hash Semi Join  (cost=274.50..600.38 rows=5000 width=113) (actual time=1.090..3.711 rows=5000 loops=1)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=216
                          ->  Seq Scan on pharmacies p  (cost=0.00..244.00 rows=10000 width=113) (actual time=0.004..1.228 rows=10000 loops=1)
                                Buffers: shared hit=144
                          ->  Hash  (cost=212.00..212.00 rows=5000 width=4) (actual time=1.081..1.082 rows=5000 loops=1)
                                Buckets: 8192  Batches: 1  Memory Usage: 240kB
                                Buffers: shared hit=72
                                ->  Seq Scan on duty_rota d  (cost=0.00..212.00 rows=5000 width=4) (actual time=0.003..0.657 rows=5000 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 2000
                                      Buffers: shared hit=72
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=5000)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=5000)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=5000)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..247.00 rows=25 width=4) (actual time=0.006..0.825 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 4500
                Buffers: shared hit=72
Planning:
  Buffers: shared hit=15
Planning Time: 0.320 ms
Execution Time: 17.381 ms
```

</details>

<details>
<summary>10000 · 50 % · open · sud-ouest · GiST absent</summary>

```text
Limit  (cost=2158.18..2183.94 rows=3 width=146) (actual time=21.067..21.074 rows=3 loops=1)
  Buffers: shared hit=288
  ->  Result  (cost=2158.18..44880.99 rows=4975 width=146) (actual time=21.066..21.072 rows=3 loops=1)
        Buffers: shared hit=288
        ->  Sort  (cost=2158.18..2170.61 rows=4975 width=145) (actual time=19.666..19.670 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=216
              ->  Nested Loop Left Join  (cost=274.51..2093.88 rows=4975 width=145) (actual time=1.380..18.518 rows=5000 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=216
                    ->  Hash Semi Join  (cost=274.50..600.38 rows=5000 width=113) (actual time=1.365..4.723 rows=5000 loops=1)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=216
                          ->  Seq Scan on pharmacies p  (cost=0.00..244.00 rows=10000 width=113) (actual time=0.005..1.460 rows=10000 loops=1)
                                Buffers: shared hit=144
                          ->  Hash  (cost=212.00..212.00 rows=5000 width=4) (actual time=1.356..1.357 rows=5000 loops=1)
                                Buckets: 8192  Batches: 1  Memory Usage: 240kB
                                Buffers: shared hit=72
                                ->  Seq Scan on duty_rota d  (cost=0.00..212.00 rows=5000 width=4) (actual time=0.003..0.844 rows=5000 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 2000
                                      Buffers: shared hit=72
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=5000)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=5000)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=5000)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..247.00 rows=25 width=4) (actual time=0.007..0.994 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 4500
                Buffers: shared hit=72
Planning:
  Buffers: shared hit=15
Planning Time: 0.315 ms
Execution Time: 21.108 ms
```

</details>

<details>
<summary>10000 · 50 % · 24h · centre · GiST absent</summary>

```text
Limit  (cost=44862.04..44887.80 rows=3 width=146) (actual time=27.860..27.864 rows=3 loops=1)
  Buffers: shared hit=30144
  ->  Result  (cost=44862.04..66227.74 rows=2488 width=146) (actual time=27.860..27.863 rows=3 loops=1)
        Buffers: shared hit=30144
        ->  Sort  (cost=44862.04..44868.26 rows=2488 width=145) (actual time=26.699..26.700 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=30072
              ->  Nested Loop Left Join  (cost=224.80..44829.88 rows=2488 width=145) (actual time=1.385..26.066 rows=2500 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=30072
                    ->  Nested Loop  (cost=224.78..44083.00 rows=2500 width=113) (actual time=1.371..18.001 rows=2500 loops=1)
                          Buffers: shared hit=30072
                          ->  HashAggregate  (cost=224.50..274.50 rows=5000 width=4) (actual time=1.354..2.312 rows=5000 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 465kB
                                Buffers: shared hit=72
                                ->  Seq Scan on duty_rota d  (cost=0.00..212.00 rows=5000 width=4) (actual time=0.005..0.685 rows=5000 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 2000
                                      Buffers: shared hit=72
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.29..8.76 rows=1 width=113) (actual time=0.003..0.003 rows=0 loops=5000)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=30000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.29..8.31 rows=1 width=0) (actual time=0.001..0.001 rows=0 loops=5000)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=15000
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=2500)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=2500)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=2500)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..247.00 rows=25 width=4) (actual time=0.005..0.812 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 4500
                Buffers: shared hit=72
Planning:
  Buffers: shared hit=15
Planning Time: 0.470 ms
Execution Time: 27.908 ms
```

</details>

<details>
<summary>10000 · 50 % · 24h · nord-est · GiST absent</summary>

```text
Limit  (cost=44862.04..44887.80 rows=3 width=146) (actual time=22.984..22.986 rows=3 loops=1)
  Buffers: shared hit=30144
  ->  Result  (cost=44862.04..66227.74 rows=2488 width=146) (actual time=22.983..22.985 rows=3 loops=1)
        Buffers: shared hit=30144
        ->  Sort  (cost=44862.04..44868.26 rows=2488 width=145) (actual time=21.854..21.856 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=30072
              ->  Nested Loop Left Join  (cost=224.80..44829.88 rows=2488 width=145) (actual time=1.282..21.320 rows=2500 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=30072
                    ->  Nested Loop  (cost=224.78..44083.00 rows=2500 width=113) (actual time=1.272..14.681 rows=2500 loops=1)
                          Buffers: shared hit=30072
                          ->  HashAggregate  (cost=224.50..274.50 rows=5000 width=4) (actual time=1.259..1.947 rows=5000 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 465kB
                                Buffers: shared hit=72
                                ->  Seq Scan on duty_rota d  (cost=0.00..212.00 rows=5000 width=4) (actual time=0.005..0.621 rows=5000 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 2000
                                      Buffers: shared hit=72
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.29..8.76 rows=1 width=113) (actual time=0.002..0.002 rows=0 loops=5000)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=30000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.29..8.31 rows=1 width=0) (actual time=0.001..0.001 rows=0 loops=5000)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=15000
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=2500)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=2500)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=2500)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..247.00 rows=25 width=4) (actual time=0.005..0.795 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 4500
                Buffers: shared hit=72
Planning:
  Buffers: shared hit=15
Planning Time: 0.349 ms
Execution Time: 23.029 ms
```

</details>

<details>
<summary>10000 · 50 % · 24h · sud-ouest · GiST absent</summary>

```text
Limit  (cost=44862.04..44887.80 rows=3 width=146) (actual time=22.765..22.768 rows=3 loops=1)
  Buffers: shared hit=30144
  ->  Result  (cost=44862.04..66227.74 rows=2488 width=146) (actual time=22.764..22.767 rows=3 loops=1)
        Buffers: shared hit=30144
        ->  Sort  (cost=44862.04..44868.26 rows=2488 width=145) (actual time=21.620..21.621 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=30072
              ->  Nested Loop Left Join  (cost=224.80..44829.88 rows=2488 width=145) (actual time=1.280..21.037 rows=2500 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=30072
                    ->  Nested Loop  (cost=224.78..44083.00 rows=2500 width=113) (actual time=1.272..14.235 rows=2500 loops=1)
                          Buffers: shared hit=30072
                          ->  HashAggregate  (cost=224.50..274.50 rows=5000 width=4) (actual time=1.260..1.918 rows=5000 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 465kB
                                Buffers: shared hit=72
                                ->  Seq Scan on duty_rota d  (cost=0.00..212.00 rows=5000 width=4) (actual time=0.005..0.625 rows=5000 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 2000
                                      Buffers: shared hit=72
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.29..8.76 rows=1 width=113) (actual time=0.002..0.002 rows=0 loops=5000)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=30000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.29..8.31 rows=1 width=0) (actual time=0.001..0.001 rows=0 loops=5000)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=15000
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=2500)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=2500)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=2500)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..247.00 rows=25 width=4) (actual time=0.004..0.805 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 4500
                Buffers: shared hit=72
Planning:
  Buffers: shared hit=15
Planning Time: 0.340 ms
Execution Time: 22.807 ms
```

</details>

<details>
<summary>100000 · 5 % · open · centre · GiST présent</summary>

```text
Limit  (cost=0.58..52.57 rows=3 width=147) (actual time=7.105..7.188 rows=3 loops=1)
  Buffers: shared hit=358
  ->  Nested Loop Left Join  (cost=0.58..86213.78 rows=4975 width=147) (actual time=7.104..7.186 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=358
        ->  Nested Loop Semi Join  (cost=0.57..43328.28 rows=5000 width=114) (actual time=0.724..0.783 rows=3 loops=1)
              Buffers: shared hit=94
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.28..10330.28 rows=100000 width=114) (actual time=0.587..0.710 rows=25 loops=1)
                    Order By: (geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography)
                    Buffers: shared hit=36
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.33 rows=1 width=4) (actual time=0.002..0.002 rows=0 loops=25)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=58
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.007..0.007 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.006..0.006 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..889.00 rows=25 width=4) (actual time=0.008..5.641 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 22500
                Buffers: shared hit=264
Planning:
  Buffers: shared hit=15
Planning Time: 0.555 ms
Execution Time: 7.235 ms
```

</details>

<details>
<summary>100000 · 5 % · open · nord-est · GiST présent</summary>

```text
Limit  (cost=0.58..52.57 rows=3 width=147) (actual time=3.443..3.520 rows=3 loops=1)
  Buffers: shared hit=636
  ->  Nested Loop Left Join  (cost=0.58..86213.78 rows=4975 width=147) (actual time=3.443..3.519 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=636
        ->  Nested Loop Semi Join  (cost=0.57..43328.28 rows=5000 width=114) (actual time=0.555..0.616 rows=3 loops=1)
              Buffers: shared hit=372
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.28..10330.28 rows=100000 width=114) (actual time=0.130..0.441 rows=113 loops=1)
                    Order By: (geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography)
                    Buffers: shared hit=123
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.33 rows=1 width=4) (actual time=0.001..0.001 rows=0 loops=113)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=249
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.005..0.005 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.004..0.004 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..889.00 rows=25 width=4) (actual time=0.004..2.459 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 22500
                Buffers: shared hit=264
Planning:
  Buffers: shared hit=15
Planning Time: 0.332 ms
Execution Time: 3.551 ms
```

</details>

<details>
<summary>100000 · 5 % · open · sud-ouest · GiST présent</summary>

```text
Limit  (cost=0.58..52.57 rows=3 width=147) (actual time=2.990..3.145 rows=3 loops=1)
  Buffers: shared hit=358
  ->  Nested Loop Left Join  (cost=0.58..86213.78 rows=4975 width=147) (actual time=2.990..3.144 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=358
        ->  Nested Loop Semi Join  (cost=0.57..43328.28 rows=5000 width=114) (actual time=0.139..0.269 rows=3 loops=1)
              Buffers: shared hit=94
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.28..10330.28 rows=100000 width=114) (actual time=0.085..0.201 rows=26 loops=1)
                    Order By: (geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography)
                    Buffers: shared hit=33
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.33 rows=1 width=4) (actual time=0.002..0.002 rows=0 loops=26)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=61
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.008..0.008 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.007..0.007 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..889.00 rows=25 width=4) (actual time=0.004..2.422 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 22500
                Buffers: shared hit=264
Planning:
  Buffers: shared hit=15
Planning Time: 0.362 ms
Execution Time: 3.177 ms
```

</details>

<details>
<summary>100000 · 5 % · 24h · centre · GiST présent</summary>

```text
Limit  (cost=0.58..1062.88 rows=3 width=147) (actual time=5.739..5.776 rows=3 loops=1)
  Buffers: shared hit=583
  ->  Nested Loop Left Join  (cost=0.58..881000.32 rows=2488 width=147) (actual time=5.738..5.775 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=583
        ->  Nested Loop Semi Join  (cost=0.57..859553.28 rows=2500 width=114) (actual time=3.029..3.056 rows=3 loops=1)
              Buffers: shared hit=319
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.28..842330.28 rows=50000 width=114) (actual time=3.024..3.044 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 32
                    Buffers: shared hit=310
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..889.00 rows=25 width=4) (actual time=0.005..2.329 rows=2500 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 22500
                            Buffers: shared hit=264
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.34 rows=1 width=4) (actual time=0.003..0.003 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.004..0.004 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..889.00 rows=25 width=4) (actual time=0.003..2.302 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 22500
                Buffers: shared hit=264
Planning:
  Buffers: shared hit=15
Planning Time: 0.379 ms
Execution Time: 5.807 ms
```

</details>

<details>
<summary>100000 · 5 % · 24h · nord-est · GiST présent</summary>

```text
Limit  (cost=0.58..1062.88 rows=3 width=147) (actual time=5.944..6.176 rows=3 loops=1)
  Buffers: shared hit=751
  ->  Nested Loop Left Join  (cost=0.58..881000.32 rows=2488 width=147) (actual time=5.943..6.175 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=751
        ->  Nested Loop Semi Join  (cost=0.57..859553.28 rows=2500 width=114) (actual time=3.246..3.467 rows=3 loops=1)
              Buffers: shared hit=487
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.28..842330.28 rows=50000 width=114) (actual time=3.241..3.455 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 197
                    Buffers: shared hit=478
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..889.00 rows=25 width=4) (actual time=0.006..2.454 rows=2500 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 22500
                            Buffers: shared hit=264
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.34 rows=1 width=4) (actual time=0.003..0.003 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.004..0.004 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..889.00 rows=25 width=4) (actual time=0.004..2.293 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 22500
                Buffers: shared hit=264
Planning:
  Buffers: shared hit=15
Planning Time: 0.370 ms
Execution Time: 6.221 ms
```

</details>

<details>
<summary>100000 · 5 % · 24h · sud-ouest · GiST présent</summary>

```text
Limit  (cost=0.58..1062.88 rows=3 width=147) (actual time=5.064..5.265 rows=3 loops=1)
  Buffers: shared hit=616
  ->  Nested Loop Left Join  (cost=0.58..881000.32 rows=2488 width=147) (actual time=5.064..5.264 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=616
        ->  Nested Loop Semi Join  (cost=0.57..859553.28 rows=2500 width=114) (actual time=2.590..2.781 rows=3 loops=1)
              Buffers: shared hit=352
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.28..842330.28 rows=50000 width=114) (actual time=2.585..2.770 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 68
                    Buffers: shared hit=343
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..889.00 rows=25 width=4) (actual time=0.004..2.116 rows=2500 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 22500
                            Buffers: shared hit=264
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.34 rows=1 width=4) (actual time=0.003..0.003 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..889.00 rows=25 width=4) (actual time=0.003..2.106 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 22500
                Buffers: shared hit=264
Planning:
  Buffers: shared hit=15
Planning Time: 0.343 ms
Execution Time: 5.294 ms
```

</details>

<details>
<summary>100000 · 5 % · open · centre · GiST absent</summary>

```text
Limit  (cost=4131.32..4157.53 rows=3 width=147) (actual time=28.816..29.098 rows=3 loops=1)
  Buffers: shared hit=2590
  ->  Nested Loop Left Join  (cost=4131.32..47586.66 rows=4975 width=147) (actual time=28.815..29.097 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=2590
        ->  Gather Merge  (cost=4131.31..4701.16 rows=5000 width=114) (actual time=25.910..26.173 rows=3 loops=1)
              Workers Planned: 1
              Workers Launched: 1
              Buffers: shared hit=2326
              ->  Sort  (cost=3131.30..3138.65 rows=2941 width=114) (actual time=20.160..20.170 rows=175 loops=2)
                    Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
                    Sort Method: quicksort  Memory: 701kB
                    Buffers: shared hit=2326
                    Worker 0:  Sort Method: quicksort  Memory: 62kB
                    ->  Hash Semi Join  (cost=826.50..2961.87 rows=2941 width=114) (actual time=7.543..19.251 rows=2500 loops=2)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=2289
                          ->  Parallel Seq Scan on pharmacies p  (cost=0.00..1948.24 rows=58824 width=114) (actual time=0.007..6.138 rows=50000 loops=2)
                                Buffers: shared hit=1360
                          ->  Hash  (cost=764.00..764.00 rows=5000 width=4) (actual time=3.008..3.009 rows=5000 loops=2)
                                Buckets: 8192  Batches: 1  Memory Usage: 240kB
                                Buffers: shared hit=528
                                ->  Seq Scan on duty_rota d  (cost=0.00..764.00 rows=5000 width=4) (actual time=0.011..2.448 rows=5000 loops=2)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 20000
                                      Buffers: shared hit=528
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.007..0.007 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.006..0.006 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..889.00 rows=25 width=4) (actual time=0.006..2.474 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 22500
                Buffers: shared hit=264
Planning:
  Buffers: shared hit=15
Planning Time: 0.338 ms
Execution Time: 29.133 ms
```

</details>

<details>
<summary>100000 · 5 % · open · nord-est · GiST absent</summary>

```text
Limit  (cost=4131.32..4157.53 rows=3 width=147) (actual time=41.593..42.354 rows=3 loops=1)
  Buffers: shared hit=2590
  ->  Nested Loop Left Join  (cost=4131.32..47586.66 rows=4975 width=147) (actual time=41.592..42.352 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=2590
        ->  Gather Merge  (cost=4131.31..4701.16 rows=5000 width=114) (actual time=37.531..38.267 rows=3 loops=1)
              Workers Planned: 1
              Workers Launched: 1
              Buffers: shared hit=2326
              ->  Sort  (cost=3131.30..3138.65 rows=2941 width=114) (actual time=25.183..25.185 rows=3 loops=2)
                    Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
                    Sort Method: quicksort  Memory: 739kB
                    Buffers: shared hit=2326
                    Worker 0:  Sort Method: quicksort  Memory: 25kB
                    ->  Hash Semi Join  (cost=826.50..2961.87 rows=2941 width=114) (actual time=11.726..24.184 rows=2500 loops=2)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=2289
                          ->  Parallel Seq Scan on pharmacies p  (cost=0.00..1948.24 rows=58824 width=114) (actual time=0.009..6.388 rows=50000 loops=2)
                                Buffers: shared hit=1360
                          ->  Hash  (cost=764.00..764.00 rows=5000 width=4) (actual time=4.837..4.838 rows=5000 loops=2)
                                Buckets: 8192  Batches: 1  Memory Usage: 240kB
                                Buffers: shared hit=528
                                ->  Seq Scan on duty_rota d  (cost=0.00..764.00 rows=5000 width=4) (actual time=0.013..3.861 rows=5000 loops=2)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 20000
                                      Buffers: shared hit=528
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.008..0.008 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.007..0.007 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..889.00 rows=25 width=4) (actual time=0.011..3.534 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 22500
                Buffers: shared hit=264
Planning:
  Buffers: shared hit=15
Planning Time: 0.522 ms
Execution Time: 42.406 ms
```

</details>

<details>
<summary>100000 · 5 % · open · sud-ouest · GiST absent</summary>

```text
Limit  (cost=4131.32..4157.53 rows=3 width=147) (actual time=26.847..26.916 rows=3 loops=1)
  Buffers: shared hit=2590
  ->  Nested Loop Left Join  (cost=4131.32..47586.66 rows=4975 width=147) (actual time=26.847..26.915 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=2590
        ->  Gather Merge  (cost=4131.31..4701.16 rows=5000 width=114) (actual time=23.964..24.018 rows=3 loops=1)
              Workers Planned: 1
              Workers Launched: 1
              Buffers: shared hit=2326
              ->  Sort  (cost=3131.30..3138.65 rows=2941 width=114) (actual time=18.525..18.533 rows=156 loops=2)
                    Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
                    Sort Method: quicksort  Memory: 706kB
                    Buffers: shared hit=2326
                    Worker 0:  Sort Method: quicksort  Memory: 58kB
                    ->  Hash Semi Join  (cost=826.50..2961.87 rows=2941 width=114) (actual time=7.046..17.602 rows=2500 loops=2)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=2289
                          ->  Parallel Seq Scan on pharmacies p  (cost=0.00..1948.24 rows=58824 width=114) (actual time=0.006..5.544 rows=50000 loops=2)
                                Buffers: shared hit=1360
                          ->  Hash  (cost=764.00..764.00 rows=5000 width=4) (actual time=2.791..2.791 rows=5000 loops=2)
                                Buckets: 8192  Batches: 1  Memory Usage: 240kB
                                Buffers: shared hit=528
                                ->  Seq Scan on duty_rota d  (cost=0.00..764.00 rows=5000 width=4) (actual time=0.009..2.229 rows=5000 loops=2)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 20000
                                      Buffers: shared hit=528
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.006..0.006 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.005..0.005 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..889.00 rows=25 width=4) (actual time=0.006..2.435 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 22500
                Buffers: shared hit=264
Planning:
  Buffers: shared hit=15
Planning Time: 0.359 ms
Execution Time: 26.950 ms
```

</details>

<details>
<summary>100000 · 5 % · 24h · centre · GiST absent</summary>

```text
Limit  (cost=49326.88..49352.66 rows=3 width=147) (actual time=30.510..30.515 rows=3 loops=1)
  Buffers: shared hit=30528
  ->  Result  (cost=49326.88..70705.02 rows=2488 width=147) (actual time=30.509..30.513 rows=3 loops=1)
        Buffers: shared hit=30528
        ->  Sort  (cost=49326.88..49333.10 rows=2488 width=146) (actual time=27.798..27.800 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=30264
              ->  Nested Loop Left Join  (cost=776.81..49294.73 rows=2488 width=146) (actual time=2.826..27.202 rows=2500 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=30264
                    ->  Nested Loop  (cost=776.79..48547.85 rows=2500 width=114) (actual time=2.814..19.887 rows=2500 loops=1)
                          Buffers: shared hit=30264
                          ->  HashAggregate  (cost=776.50..826.50 rows=5000 width=4) (actual time=2.790..3.673 rows=5000 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 465kB
                                Buffers: shared hit=264
                                ->  Seq Scan on duty_rota d  (cost=0.00..764.00 rows=5000 width=4) (actual time=0.006..2.090 rows=5000 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 20000
                                      Buffers: shared hit=264
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.29..9.94 rows=1 width=114) (actual time=0.003..0.003 rows=0 loops=5000)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=30000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.29..8.32 rows=1 width=0) (actual time=0.001..0.001 rows=0 loops=5000)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=15000
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=2500)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=2500)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=2500)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..889.00 rows=25 width=4) (actual time=0.005..2.304 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 22500
                Buffers: shared hit=264
Planning:
  Buffers: shared hit=15
Planning Time: 0.381 ms
Execution Time: 30.562 ms
```

</details>

<details>
<summary>100000 · 5 % · 24h · nord-est · GiST absent</summary>

```text
Limit  (cost=49326.88..49352.66 rows=3 width=147) (actual time=34.785..34.789 rows=3 loops=1)
  Buffers: shared hit=30528
  ->  Result  (cost=49326.88..70705.02 rows=2488 width=147) (actual time=34.785..34.788 rows=3 loops=1)
        Buffers: shared hit=30528
        ->  Sort  (cost=49326.88..49333.10 rows=2488 width=146) (actual time=30.640..30.642 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=30264
              ->  Nested Loop Left Join  (cost=776.81..49294.73 rows=2488 width=146) (actual time=2.773..29.937 rows=2500 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=30264
                    ->  Nested Loop  (cost=776.79..48547.85 rows=2500 width=114) (actual time=2.763..21.107 rows=2500 loops=1)
                          Buffers: shared hit=30264
                          ->  HashAggregate  (cost=776.50..826.50 rows=5000 width=4) (actual time=2.740..3.607 rows=5000 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 465kB
                                Buffers: shared hit=264
                                ->  Seq Scan on duty_rota d  (cost=0.00..764.00 rows=5000 width=4) (actual time=0.005..2.037 rows=5000 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 20000
                                      Buffers: shared hit=264
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.29..9.94 rows=1 width=114) (actual time=0.003..0.003 rows=0 loops=5000)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=30000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.29..8.32 rows=1 width=0) (actual time=0.001..0.001 rows=0 loops=5000)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=15000
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=2500)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=2500)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=2500)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..889.00 rows=25 width=4) (actual time=0.009..3.648 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 22500
                Buffers: shared hit=264
Planning:
  Buffers: shared hit=15
Planning Time: 0.352 ms
Execution Time: 34.831 ms
```

</details>

<details>
<summary>100000 · 5 % · 24h · sud-ouest · GiST absent</summary>

```text
Limit  (cost=49326.88..49352.66 rows=3 width=147) (actual time=31.578..31.582 rows=3 loops=1)
  Buffers: shared hit=30528
  ->  Result  (cost=49326.88..70705.02 rows=2488 width=147) (actual time=31.577..31.581 rows=3 loops=1)
        Buffers: shared hit=30528
        ->  Sort  (cost=49326.88..49333.10 rows=2488 width=146) (actual time=28.926..28.928 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=30264
              ->  Nested Loop Left Join  (cost=776.81..49294.73 rows=2488 width=146) (actual time=3.004..28.320 rows=2500 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=30264
                    ->  Nested Loop  (cost=776.79..48547.85 rows=2500 width=114) (actual time=2.993..20.524 rows=2500 loops=1)
                          Buffers: shared hit=30264
                          ->  HashAggregate  (cost=776.50..826.50 rows=5000 width=4) (actual time=2.971..3.836 rows=5000 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 465kB
                                Buffers: shared hit=264
                                ->  Seq Scan on duty_rota d  (cost=0.00..764.00 rows=5000 width=4) (actual time=0.006..2.235 rows=5000 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 20000
                                      Buffers: shared hit=264
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.29..9.94 rows=1 width=114) (actual time=0.003..0.003 rows=0 loops=5000)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=30000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.29..8.32 rows=1 width=0) (actual time=0.001..0.001 rows=0 loops=5000)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=15000
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=2500)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=2500)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=2500)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..889.00 rows=25 width=4) (actual time=0.005..2.248 rows=2500 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 22500
                Buffers: shared hit=264
Planning:
  Buffers: shared hit=15
Planning Time: 0.380 ms
Execution Time: 31.628 ms
```

</details>

<details>
<summary>100000 · 50 % · open · centre · GiST présent</summary>

```text
Limit  (cost=0.59..29.29 rows=3 width=147) (actual time=12.107..12.141 rows=3 loops=1)
  Buffers: shared hit=748
  ->  Nested Loop Left Join  (cost=0.59..474661.91 rows=49605 width=147) (actual time=12.106..12.140 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=748
        ->  Nested Loop Semi Join  (cost=0.57..46808.82 rows=49854 width=114) (actual time=0.231..0.254 rows=3 loops=1)
              Buffers: shared hit=36
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.28..10378.28 rows=100000 width=114) (actual time=0.183..0.233 rows=7 loops=1)
                    Order By: (geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography)
                    Buffers: shared hit=18
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.36 rows=1 width=4) (actual time=0.002..0.002 rows=0 loops=7)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=18
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..2462.00 rows=249 width=4) (actual time=0.004..8.415 rows=25000 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 45000
                Buffers: shared hit=712
Planning:
  Buffers: shared hit=15
Planning Time: 0.315 ms
Execution Time: 12.170 ms
```

</details>

<details>
<summary>100000 · 50 % · open · nord-est · GiST présent</summary>

```text
Limit  (cost=0.59..29.29 rows=3 width=147) (actual time=12.057..12.088 rows=3 loops=1)
  Buffers: shared hit=731
  ->  Nested Loop Left Join  (cost=0.59..474661.91 rows=49605 width=147) (actual time=12.056..12.086 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=731
        ->  Nested Loop Semi Join  (cost=0.57..46808.82 rows=49854 width=114) (actual time=0.059..0.077 rows=3 loops=1)
              Buffers: shared hit=19
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.28..10378.28 rows=100000 width=114) (actual time=0.055..0.063 rows=4 loops=1)
                    Order By: (geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography)
                    Buffers: shared hit=8
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.36 rows=1 width=4) (actual time=0.003..0.003 rows=1 loops=4)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=11
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.004 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..2462.00 rows=249 width=4) (actual time=0.004..8.530 rows=25000 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 45000
                Buffers: shared hit=712
Planning:
  Buffers: shared hit=15
Planning Time: 0.290 ms
Execution Time: 12.115 ms
```

</details>

<details>
<summary>100000 · 50 % · open · sud-ouest · GiST présent</summary>

```text
Limit  (cost=0.59..29.29 rows=3 width=147) (actual time=12.761..12.798 rows=3 loops=1)
  Buffers: shared hit=739
  ->  Nested Loop Left Join  (cost=0.59..474661.91 rows=49605 width=147) (actual time=12.760..12.796 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=739
        ->  Nested Loop Semi Join  (cost=0.57..46808.82 rows=49854 width=114) (actual time=0.094..0.117 rows=3 loops=1)
              Buffers: shared hit=27
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.28..10378.28 rows=100000 width=114) (actual time=0.083..0.095 rows=6 loops=1)
                    Order By: (geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography)
                    Buffers: shared hit=10
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.36 rows=1 width=4) (actual time=0.003..0.003 rows=0 loops=6)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Rows Removed by Filter: 0
                    Buffers: shared hit=17
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.004..0.004 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.004 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..2462.00 rows=249 width=4) (actual time=0.004..8.992 rows=25000 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 45000
                Buffers: shared hit=712
Planning:
  Buffers: shared hit=15
Planning Time: 0.327 ms
Execution Time: 12.828 ms
```

</details>

<details>
<summary>100000 · 50 % · 24h · centre · GiST présent</summary>

```text
Limit  (cost=0.59..130.86 rows=3 width=147) (actual time=23.617..23.663 rows=3 loops=1)
  Buffers: shared hit=1458
  ->  Nested Loop Left Join  (cost=0.59..1076981.80 rows=24802 width=147) (actual time=23.616..23.662 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=1458
        ->  Nested Loop Semi Join  (cost=0.57..863059.55 rows=24927 width=114) (actual time=12.030..12.064 rows=3 loops=1)
              Buffers: shared hit=746
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.28..842878.28 rows=50000 width=114) (actual time=12.024..12.049 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 11
                    Buffers: shared hit=737
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..2462.00 rows=249 width=4) (actual time=0.004..8.526 rows=25000 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 45000
                            Buffers: shared hit=712
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.40 rows=1 width=4) (actual time=0.004..0.004 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.004..0.004 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.004..0.004 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..2462.00 rows=249 width=4) (actual time=0.004..8.294 rows=25000 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 45000
                Buffers: shared hit=712
Planning:
  Buffers: shared hit=15
Planning Time: 0.351 ms
Execution Time: 23.696 ms
```

</details>

<details>
<summary>100000 · 50 % · 24h · nord-est · GiST présent</summary>

```text
Limit  (cost=0.59..130.86 rows=3 width=147) (actual time=24.916..25.077 rows=3 loops=1)
  Buffers: shared hit=1469
  ->  Nested Loop Left Join  (cost=0.59..1076981.80 rows=24802 width=147) (actual time=24.915..25.076 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=1469
        ->  Nested Loop Semi Join  (cost=0.57..863059.55 rows=24927 width=114) (actual time=12.451..12.596 rows=3 loops=1)
              Buffers: shared hit=757
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.28..842878.28 rows=50000 width=114) (actual time=12.443..12.579 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 26
                    Buffers: shared hit=748
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..2462.00 rows=249 width=4) (actual time=0.005..8.893 rows=25000 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 45000
                            Buffers: shared hit=712
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.40 rows=1 width=4) (actual time=0.004..0.004 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.005..0.005 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.004..0.004 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..2462.00 rows=249 width=4) (actual time=0.004..8.908 rows=25000 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 45000
                Buffers: shared hit=712
Planning:
  Buffers: shared hit=15
Planning Time: 0.406 ms
Execution Time: 25.112 ms
```

</details>

<details>
<summary>100000 · 50 % · 24h · sud-ouest · GiST présent</summary>

```text
Limit  (cost=0.59..130.86 rows=3 width=147) (actual time=24.570..24.612 rows=3 loops=1)
  Buffers: shared hit=1450
  ->  Nested Loop Left Join  (cost=0.59..1076981.80 rows=24802 width=147) (actual time=24.570..24.611 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=1450
        ->  Nested Loop Semi Join  (cost=0.57..863059.55 rows=24927 width=114) (actual time=13.164..13.193 rows=3 loops=1)
              Buffers: shared hit=738
              ->  Index Scan using pharmacies_geom_idx on pharmacies p  (cost=0.28..842878.28 rows=50000 width=114) (actual time=13.156..13.177 rows=3 loops=1)
                    Order By: (geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography)
                    Filter: (hashed SubPlan 4)
                    Rows Removed by Filter: 9
                    Buffers: shared hit=729
                    SubPlan 4
                      ->  Seq Scan on duty_rota d_2  (cost=0.00..2462.00 rows=249 width=4) (actual time=0.005..9.563 rows=25000 loops=1)
                            Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                            Rows Removed by Filter: 45000
                            Buffers: shared hit=712
              ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d  (cost=0.29..0.40 rows=1 width=4) (actual time=0.004..0.004 rows=1 loops=3)
                    Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                    Filter: (now() < ends_at)
                    Buffers: shared hit=9
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.005..0.005 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.004..0.005 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..2462.00 rows=249 width=4) (actual time=0.004..8.170 rows=25000 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 45000
                Buffers: shared hit=712
Planning:
  Buffers: shared hit=15
Planning Time: 0.388 ms
Execution Time: 24.645 ms
```

</details>

<details>
<summary>100000 · 50 % · open · centre · GiST absent</summary>

```text
Limit  (cost=10167.89..10194.11 rows=3 width=147) (actual time=80.808..85.994 rows=3 loops=1)
  Buffers: shared hit=3934, temp read=321 written=445
  ->  Nested Loop Left Join  (cost=10167.89..445634.32 rows=49826 width=147) (actual time=80.807..85.993 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=3934, temp read=321 written=445
        ->  Gather Merge  (cost=10167.88..15875.07 rows=50076 width=114) (actual time=67.232..72.398 rows=3 loops=1)
              Workers Planned: 1
              Workers Launched: 1
              Buffers: shared hit=3222, temp read=321 written=445
              ->  Sort  (cost=9167.87..9241.51 rows=29456 width=114) (actual time=54.725..54.754 rows=294 loops=2)
                    Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
                    Sort Method: external merge  Disk: 3552kB
                    Buffers: shared hit=3222, temp read=321 written=445
                    Worker 0:  Sort Method: quicksort  Memory: 1810kB
                    ->  Hash Semi Join  (cost=2737.95..5168.31 rows=29456 width=114) (actual time=18.205..44.123 rows=25000 loops=2)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=3185
                          ->  Parallel Seq Scan on pharmacies p  (cost=0.00..1948.24 rows=58824 width=114) (actual time=0.006..6.313 rows=50000 loops=2)
                                Buffers: shared hit=1360
                          ->  Hash  (cost=2112.00..2112.00 rows=50076 width=4) (actual time=13.555..13.556 rows=50000 loops=2)
                                Buckets: 65536  Batches: 1  Memory Usage: 2270kB
                                Buffers: shared hit=1424
                                ->  Seq Scan on duty_rota d  (cost=0.00..2112.00 rows=50076 width=4) (actual time=0.011..7.931 rows=50000 loops=2)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 20000
                                      Buffers: shared hit=1424
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.008..0.008 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.007..0.007 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..2462.00 rows=250 width=4) (actual time=0.006..9.779 rows=25000 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 45000
                Buffers: shared hit=712
Planning:
  Buffers: shared hit=15
Planning Time: 0.423 ms
Execution Time: 86.361 ms
```

</details>

<details>
<summary>100000 · 50 % · open · nord-est · GiST absent</summary>

```text
Limit  (cost=10167.89..10194.11 rows=3 width=147) (actual time=82.071..87.103 rows=3 loops=1)
  Buffers: shared hit=3934, temp read=311 written=435
  ->  Nested Loop Left Join  (cost=10167.89..445634.32 rows=49826 width=147) (actual time=82.071..87.102 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=3934, temp read=311 written=435
        ->  Gather Merge  (cost=10167.88..15875.07 rows=50076 width=114) (actual time=68.760..73.770 rows=3 loops=1)
              Workers Planned: 1
              Workers Launched: 1
              Buffers: shared hit=3222, temp read=311 written=435
              ->  Sort  (cost=9167.87..9241.51 rows=29456 width=114) (actual time=56.027..56.056 rows=294 loops=2)
                    Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
                    Sort Method: external merge  Disk: 3472kB
                    Buffers: shared hit=3222, temp read=311 written=435
                    Worker 0:  Sort Method: quicksort  Memory: 1897kB
                    ->  Hash Semi Join  (cost=2737.95..5168.31 rows=29456 width=114) (actual time=19.383..45.525 rows=25000 loops=2)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=3185
                          ->  Parallel Seq Scan on pharmacies p  (cost=0.00..1948.24 rows=58824 width=114) (actual time=0.007..6.268 rows=50000 loops=2)
                                Buffers: shared hit=1360
                          ->  Hash  (cost=2112.00..2112.00 rows=50076 width=4) (actual time=14.841..14.842 rows=50000 loops=2)
                                Buckets: 65536  Batches: 1  Memory Usage: 2270kB
                                Buffers: shared hit=1424
                                ->  Seq Scan on duty_rota d  (cost=0.00..2112.00 rows=50076 width=4) (actual time=0.013..8.500 rows=50000 loops=2)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 20000
                                      Buffers: shared hit=1424
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.008..0.008 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.007..0.007 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..2462.00 rows=250 width=4) (actual time=0.007..9.507 rows=25000 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 45000
                Buffers: shared hit=712
Planning:
  Buffers: shared hit=15
Planning Time: 0.354 ms
Execution Time: 87.462 ms
```

</details>

<details>
<summary>100000 · 50 % · open · sud-ouest · GiST absent</summary>

```text
Limit  (cost=10167.89..10194.11 rows=3 width=147) (actual time=86.780..91.955 rows=3 loops=1)
  Buffers: shared hit=3934, temp read=346 written=470
  ->  Nested Loop Left Join  (cost=10167.89..445634.32 rows=49826 width=147) (actual time=86.779..91.954 rows=3 loops=1)
        Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
        Buffers: shared hit=3934, temp read=346 written=470
        ->  Gather Merge  (cost=10167.88..15875.07 rows=50076 width=114) (actual time=73.035..78.189 rows=3 loops=1)
              Workers Planned: 1
              Workers Launched: 1
              Buffers: shared hit=3222, temp read=346 written=470
              ->  Sort  (cost=9167.87..9241.51 rows=29456 width=114) (actual time=60.571..60.609 rows=294 loops=2)
                    Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
                    Sort Method: external merge  Disk: 3752kB
                    Buffers: shared hit=3222, temp read=346 written=470
                    Worker 0:  Sort Method: quicksort  Memory: 1585kB
                    ->  Hash Semi Join  (cost=2737.95..5168.31 rows=29456 width=114) (actual time=17.734..47.424 rows=25000 loops=2)
                          Hash Cond: (p.id = d.pharmacy_id)
                          Buffers: shared hit=3185
                          ->  Parallel Seq Scan on pharmacies p  (cost=0.00..1948.24 rows=58824 width=114) (actual time=0.006..7.336 rows=50000 loops=2)
                                Buffers: shared hit=1360
                          ->  Hash  (cost=2112.00..2112.00 rows=50076 width=4) (actual time=13.130..13.130 rows=50000 loops=2)
                                Buckets: 65536  Batches: 1  Memory Usage: 2270kB
                                Buffers: shared hit=1424
                                ->  Seq Scan on duty_rota d  (cost=0.00..2112.00 rows=50076 width=4) (actual time=0.014..7.748 rows=50000 loops=2)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 20000
                                      Buffers: shared hit=1424
        ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.008..0.008 rows=0 loops=3)
              ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.007..0.007 rows=0 loops=3)
                    Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                    Sort Method: quicksort  Memory: 25kB
                    ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.001..0.001 rows=0 loops=3)
                          Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..2462.00 rows=250 width=4) (actual time=0.009..9.881 rows=25000 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 45000
                Buffers: shared hit=712
Planning:
  Buffers: shared hit=15
Planning Time: 0.328 ms
Execution Time: 92.362 ms
```

</details>

<details>
<summary>100000 · 50 % · 24h · centre · GiST absent</summary>

```text
Limit  (cost=449739.87..449765.66 rows=3 width=147) (actual time=342.923..342.930 rows=3 loops=1)
  Buffers: shared hit=301424
  ->  Result  (cost=449739.87..663929.38 rows=24913 width=147) (actual time=326.064..326.070 rows=3 loops=1)
        Buffers: shared hit=301424
        ->  Sort  (cost=449739.87..449802.15 rows=24913 width=146) (actual time=311.066..311.070 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000007B14AE47E17A1EC0EC51B81E85CB4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=300712
              ->  Nested Loop Left Join  (cost=2237.49..449417.87 rows=24913 width=146) (actual time=14.900..304.710 rows=25000 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=300712
                    ->  Nested Loop  (cost=2237.48..441938.97 rows=25038 width=114) (actual time=14.872..223.218 rows=25000 loops=1)
                          Buffers: shared hit=300712
                          ->  HashAggregate  (cost=2237.19..2737.95 rows=50076 width=4) (actual time=14.826..25.788 rows=50000 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 3601kB
                                Buffers: shared hit=712
                                ->  Seq Scan on duty_rota d  (cost=0.00..2112.00 rows=50076 width=4) (actual time=0.016..6.279 rows=50000 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 20000
                                      Buffers: shared hit=712
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.29..8.77 rows=1 width=114) (actual time=0.004..0.004 rows=0 loops=50000)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=300000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.29..8.33 rows=1 width=0) (actual time=0.002..0.002 rows=0 loops=50000)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=150000
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=25000)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=25000)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=25000)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..2462.00 rows=250 width=4) (actual time=0.178..10.531 rows=25000 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 45000
                Buffers: shared hit=712
Planning:
  Buffers: shared hit=15
Planning Time: 0.389 ms
JIT:
  Functions: 51
  Options: Inlining false, Optimization false, Expressions true, Deforming true
  Timing: Generation 2.154 ms, Inlining 0.000 ms, Optimization 0.861 ms, Emission 16.238 ms, Total 19.253 ms
Execution Time: 345.086 ms
```

</details>

<details>
<summary>100000 · 50 % · 24h · nord-est · GiST absent</summary>

```text
Limit  (cost=449739.87..449765.66 rows=3 width=147) (actual time=492.753..492.760 rows=3 loops=1)
  Buffers: shared hit=301424
  ->  Result  (cost=449739.87..663929.38 rows=24913 width=147) (actual time=464.821..464.828 rows=3 loops=1)
        Buffers: shared hit=301424
        ->  Sort  (cost=449739.87..449802.15 rows=24913 width=146) (actual time=450.798..450.802 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E6100000B81E85EB51B81DC05C8FC2F528DC4040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=300712
              ->  Nested Loop Left Join  (cost=2237.49..449417.87 rows=24913 width=146) (actual time=19.451..441.141 rows=25000 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=300712
                    ->  Nested Loop  (cost=2237.48..441938.97 rows=25038 width=114) (actual time=19.413..325.707 rows=25000 loops=1)
                          Buffers: shared hit=300712
                          ->  HashAggregate  (cost=2237.19..2737.95 rows=50076 width=4) (actual time=19.341..33.627 rows=50000 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 3601kB
                                Buffers: shared hit=712
                                ->  Seq Scan on duty_rota d  (cost=0.00..2112.00 rows=50076 width=4) (actual time=0.023..8.088 rows=50000 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 20000
                                      Buffers: shared hit=712
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.29..8.77 rows=1 width=114) (actual time=0.005..0.005 rows=0 loops=50000)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=300000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.29..8.33 rows=1 width=0) (actual time=0.002..0.002 rows=0 loops=50000)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=150000
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.003..0.003 rows=0 loops=25000)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=25000)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=25000)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..2462.00 rows=250 width=4) (actual time=0.153..9.392 rows=25000 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 45000
                Buffers: shared hit=712
Planning:
  Buffers: shared hit=15
Planning Time: 0.419 ms
JIT:
  Functions: 51
  Options: Inlining false, Optimization false, Expressions true, Deforming true
  Timing: Generation 3.954 ms, Inlining 0.000 ms, Optimization 1.548 ms, Emission 26.641 ms, Total 32.143 ms
Execution Time: 496.852 ms
```

</details>

<details>
<summary>100000 · 50 % · 24h · sud-ouest · GiST absent</summary>

```text
Limit  (cost=449739.87..449765.66 rows=3 width=147) (actual time=377.232..377.240 rows=3 loops=1)
  Buffers: shared hit=301424
  ->  Result  (cost=449739.87..663929.38 rows=24913 width=147) (actual time=360.669..360.676 rows=3 loops=1)
        Buffers: shared hit=301424
        ->  Sort  (cost=449739.87..449802.15 rows=24913 width=146) (actual time=348.012..348.017 rows=3 loops=1)
              Sort Key: ((p.geom <-> '0101000020E61000005C8FC2F5285C1FC0D7A3703D0AB74040'::geography))
              Sort Method: top-N heapsort  Memory: 25kB
              Buffers: shared hit=300712
              ->  Nested Loop Left Join  (cost=2237.49..449417.87 rows=24913 width=146) (actual time=14.117..340.593 rows=25000 loops=1)
                    Filter: (COALESCE(c.status, 'open'::text) <> 'closed'::text)
                    Buffers: shared hit=300712
                    ->  Nested Loop  (cost=2237.48..441938.97 rows=25038 width=114) (actual time=14.089..252.378 rows=25000 loops=1)
                          Buffers: shared hit=300712
                          ->  HashAggregate  (cost=2237.19..2737.95 rows=50076 width=4) (actual time=14.044..25.888 rows=50000 loops=1)
                                Group Key: d.pharmacy_id
                                Batches: 1  Memory Usage: 3601kB
                                Buffers: shared hit=712
                                ->  Seq Scan on duty_rota d  (cost=0.00..2112.00 rows=50076 width=4) (actual time=0.014..5.367 rows=50000 loops=1)
                                      Filter: ((starts_at <= now()) AND (now() < ends_at))
                                      Rows Removed by Filter: 20000
                                      Buffers: shared hit=712
                          ->  Index Scan using pharmacies_pkey on pharmacies p  (cost=0.29..8.77 rows=1 width=114) (actual time=0.004..0.004 rows=0 loops=50000)
                                Index Cond: (id = d.pharmacy_id)
                                Filter: (SubPlan 3)
                                Rows Removed by Filter: 0
                                Buffers: shared hit=300000
                                SubPlan 3
                                  ->  Index Scan using duty_rota_pharmacy_id_starts_at_key on duty_rota d_2  (cost=0.29..8.33 rows=1 width=0) (actual time=0.002..0.002 rows=0 loops=50000)
                                        Index Cond: ((pharmacy_id = p.id) AND (starts_at <= now()))
                                        Filter: ((now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                                        Rows Removed by Filter: 0
                                        Buffers: shared hit=150000
                    ->  Limit  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=25000)
                          ->  Sort  (cost=0.01..0.02 rows=1 width=49) (actual time=0.002..0.002 rows=0 loops=25000)
                                Sort Key: c.confirmed_at DESC, ((c.status = 'closed'::text)) DESC, c.id DESC
                                Sort Method: quicksort  Memory: 25kB
                                ->  Seq Scan on confirmations c  (cost=0.00..0.00 rows=1 width=49) (actual time=0.000..0.000 rows=0 loops=25000)
                                      Filter: ((pharmacy_id = p.id) AND (confirmed_at <= now()) AND (confirmed_at > (now() - '01:00:00'::interval)))
        SubPlan 2
          ->  Seq Scan on duty_rota d_1  (cost=0.00..2462.00 rows=250 width=4) (actual time=0.147..8.425 rows=25000 loops=1)
                Filter: ((starts_at <= now()) AND (now() < ends_at) AND ((ends_at - starts_at) = '24:00:00'::interval))
                Rows Removed by Filter: 45000
                Buffers: shared hit=712
Planning:
  Buffers: shared hit=15
Planning Time: 0.409 ms
JIT:
  Functions: 51
  Options: Inlining false, Optimization false, Expressions true, Deforming true
  Timing: Generation 2.212 ms, Inlining 0.000 ms, Optimization 0.869 ms, Emission 15.903 ms, Total 18.985 ms
Execution Time: 379.533 ms
```

</details>
