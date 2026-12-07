Ce que montrent les données :
Le GiST se justifie dès 10 000 pharmacies. À 1 000 lignes, le planificateur l'ignore (0/21 EXPLAIN) et le parcours séquentiel gagne (ratio 0,6–0,7). À 10 000 et 100 000, l'accélération va de ×2 à ×13,3.
Le scénario 50 % de garde est le plus sensible : sans index, le plan dégénère en hash join + tri complet (jusqu'à ~345 ms serveur et ~300 000 buffers lus), contre ~24 ms avec GiST — jusqu'à ×13,3.
Le filtre « 24h » coûte cher dans tous les cas : le sous-plan has_active_24h_duty impose une lecture de duty_rota que l'index spatial n'accélère pas — c'est la piste d'index sur duty_rota évoquée dans le rapport.
Client vs serveur restent du même ordre : l'écart réseau est faible, le temps est bien domniné par l'exécution PostgreSQL.