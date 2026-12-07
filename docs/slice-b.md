# Slice B intégrée

La Slice B utilise maintenant l'API FastAPI et l'application Expo Router communes.
Elle ne possède plus de serveur API, d'application mobile, de configuration ou de
base de dépendances séparés.

## Fonctionnalités et chemins

| Fonction | Emplacement |
|---|---|
| Envoi des confirmations vers Kafka | `backend/features/confirmations.py`, `backend/features/confirmation_producer.py` |
| Consommateur du topic `confirmations` | `confirm/consumer.py` |
| Calcul de la fraîcheur des confirmations | `confirm/freshness.py` |
| Carte et calcul de couverture | `zones/coverage_map.py` |
| Écran de statut et signalements | `mobile/src/features/confirmations/` |
| Carte de couverture | `mobile/src/features/coverage/` |

L'API commune enregistre ces modules dans `backend/main.py`. Les endpoints sont :

| Méthode et chemin | Fonction |
|---|---|
| `POST /confirmations` | Valide la pharmacie, place le signalement dans Kafka et répond `202 Accepted`. |
| `GET /open-now` | Liste les pharmacies ouvertes avec l'âge de leur dernière confirmation. |
| `GET /confirmations/recent?limit=8` | Liste les signalements récents, y compris les fermetures. |
| `GET /coverage?radius_km=3` | Retourne les zones GeoJSON couvertes et non couvertes. |

Un statut `202` indique que Kafka a accepté le message, pas que le consommateur
l'a déjà écrit en base. La définition « ouverte maintenant » reste celle de
`v_open_now`. La couverture et les recherches lisent PostgreSQL directement ;
seul le transport des signalements utilise Kafka.

## Lancement local

Depuis la racine, démarrer PostgreSQL et Kafka comme indiqué dans le README.
Pour une base de développement vierge, le seed commun crée le schéma et Kafka-init
crée les deux topics ; le seed complet est destructif. Puis lancer :

```powershell
# Terminal API
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log

# Terminal consommateur
.\.venv\Scripts\python.exe -m confirm.consumer

# Terminal mobile
Set-Location mobile
npm start
```

Le mobile utilise `EXPO_PUBLIC_API_URL` de sa configuration commune. Pour un
téléphone, configurer l'adresse LAN du PC comme indiqué dans le README.
Depuis l'accueil, ouvrir **État des pharmacies** pour consulter les gardes,
leur fraîcheur et envoyer une confirmation, ou **Couverture de garde** pour
voir les zones vertes et ambrées. La fiche du résultat nearest permet aussi
d'envoyer un signalement.

## Démonstration

Avec le Compose et les données de développement démarrés :

```powershell
.\.venv\Scripts\python.exe -m confirm.simulator send --pharmacy 16 --status closed
.\.venv\Scripts\python.exe -m confirm.freshness --recent
.\.venv\Scripts\python.exe -m zones.coverage_map --radius-km 3
```

Les scripts `confirm/freshness.py` et `zones/coverage_map.py` partagent les mêmes
requêtes et calculs que l'API. Les coordonnées OSM ou la présence d'une garde
dans les données de démonstration ne constituent pas une confirmation officielle.
Le contrat commun est documenté dans [data-contract.md](data-contract.md) et
[api-contract.md](api-contract.md).

## Nouveautés : quorum, géorepérage, arrondissements, zones à renforcer, WhatsApp

Voir la section « Fonctionnalités de cette version » du [README](../README.md) (description,
scénario de démonstration et tests). Contrats : [api-contract.md](api-contract.md) et
[data-contract.md](data-contract.md). Le consumer `confirm/consumer.py` enregistre maintenant
le `reporter_id` anonyme ; il est lancé avec l'API par `docker compose up`.
