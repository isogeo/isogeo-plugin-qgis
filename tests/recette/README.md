# Recette automatisée du plugin dans un vrai QGIS

Harnais qui pilote le plugin dans QGIS 3.44 (Windows) sans intervention humaine : il construit le plugin comme une release, l'installe dans un profil QGIS isolé, lance QGIS, joue un scénario (clics, sélections, ouverture de fiches, ajout de couches…), enregistre tout ce qui se passe puis ferme QGIS. Il sert à reproduire un constat avant de le corriger, à valider la correction, et à comparer deux versions (non-régression).

## Prérequis

- QGIS 3.44.8 installé dans `C:\Program Files\QGIS 3.44.8` (sinon variable d'environnement `QGIS_ROOT`). QGIS 4 (Qt6) est aussi pris en charge : `QGIS_ROOT="C:\Program Files\QGIS 4.2.2"` (le lanceur détecte `apps\qgis` et Qt6, le profil de test reçoit un `QGIS4.ini`) ; la 3.7.1 ne tourne pas sous QGIS 4, donc pas de comparaison A/B ni de scénario de mise à jour depuis la 3.7.1.
- Autres versions de QGIS : `--docker IMAGE` lance QGIS dans une image Linux officielle (`qgis/qgis:release-3_16`, `release-3_28`, `release-3_34`, `ltr`…) avec Docker Desktop démarré. Le profil de test est préparé sur le poste puis monté dans le conteneur avec le harnais et `_runs/`. Limites : pas d'accès aux chemins Windows (fichiers de données) ni, a priori, aux bases du réseau interne, et les tests propres à Windows (`c1`, chemins UNC) n'ont pas de sens.
- À la racine du dépôt, les fichiers locaux non versionnés : `config.json` (pointant sur l'API QA), `_auth/` (identifiants, copiés dans le profil de test sans être lus), `_user/db_connections.json` (optionnel, pour les ajouts PostGIS / Oracle).
- Lancer depuis Git Bash à la racine du dépôt, avec le Python de QGIS. Des fenêtres QGIS s'ouvrent et se ferment pendant les runs : ne pas cliquer dedans.

## Utilisation

```bash
PY="C:/Program Files/QGIS 3.44.8/apps/Python312/python.exe"
"$PY" tests/recette/run_recette.py --ref worktree --scenarios smoke,c2_reset            # code courant
"$PY" tests/recette/run_recette.py --ref 3.7.1 --scenarios c2_reset                     # version de référence
"$PY" tests/recette/run_recette.py --scenarios c5_part1,c5_part2 --keep-profile         # redémarrage de QGIS
"$PY" tests/recette/run_recette.py --scenarios upgrade_setup,upgrade_check --refs 3.7.1,worktree --keep-profile
RECETTE_FOREIGN_CA=1 "$PY" tests/recette/run_recette.py --scenarios ab_add_layers        # CA d'entreprise simulée
"$PY" tests/recette/run_recette.py --scenarios a6_regional_locale --locale es_ES        # autre langue QGIS
"$PY" tests/recette/run_recette.py --catalog seed --scenarios smoke,ab_add_layers       # catalogue de recette
QGIS_ROOT="C:\Program Files\QGIS 4.2.2" "$PY" tests/recette/run_recette.py --scenarios smoke  # QGIS 4
"$PY" tests/recette/run_recette.py --docker qgis/qgis:release-3_16 --scenarios smoke    # QGIS 3.16 (Docker)
sh tests/recette/run_all.sh [ref]                                                       # campagne complète
"$PY" tests/recette/summarize.py --since 20261130-130000                               # tableau de synthèse
```

- `--ref` : `worktree` (fichiers courants, suivis ou non ignorés) ou n'importe quelle référence git (`HEAD`, tag…). Le plugin est construit avec le `tools/plugin_packager.py` de cette version. Pour valider des corrections en cours, mesurer la base sur `HEAD` plutôt que sur `worktree`.
- `--keep-profile` : un seul profil pour tous les scénarios (QSettings et `_user/` conservés entre les lancements). Avec `--refs`, changer de version entre deux scénarios simule une mise à jour depuis le gestionnaire d'extensions (dossier du plugin remplacé, `_user/` perdu, QSettings conservés).
- `--locale` : langue QGIS (`fr`, `en`, `es_ES`…). `--label` : suffixe du dossier de résultats. `--timeout` : durée maximale d'un lancement de QGIS.
- Sur QGIS 3.44, la 3.7.1 (`qgisMaximumVersion=3.41`) ne se chargerait pas : sa copie de test est modifiée pour monter cette limite à 3.99 (le code n'est pas touché, la sortie le signale par une ligne `NOTE`).
- Si le harnais n'a pas démarré 2 minutes après le lancement de QGIS (ex. erreur de chargement du plugin qui ouvre une boîte bloquante), QGIS est arrêté et le résumé indique `harness_not_started`.

## Scénarios

| Scénario | Vérifie |
| --- | --- |
| `smoke` | Ouverture du plugin, première recherche, filtres remplis |
| `probe_catalog` | Cherche dans le catalogue QA les données utiles aux autres scénarios (`_runs/probe_latest.json`) |
| `c2_reset` | Deux Reset de suite puis une recherche : formulaire toujours rempli |
| `c3_reopen` | Fermeture puis réouverture du dock |
| `c4_quicksearch_reclick` | Re-sélection de la recherche rapide affichée puis changement de filtre |
| `c5_part1`, `c5_part2` | Clés QSettings d'une recherche rapide écrasée, puis effet au redémarrage (`--keep-profile`) |
| `a1_concurrent_request` | Requête envoyée pendant qu'une recherche est en vol |
| `a3_md_attributes_resize` | Alias de la fiche de métadonnées alignés après redimensionnement de colonne |
| `a4_order_persist` | Changement de tri : infobulle, `_current`, dernière recherche |
| `a5_reload_open_dock` | Rechargement du plugin avec le dock ouvert |
| `a5b_closed_docks` | Cycles fermeture / réouverture du dock puis rechargement dock fermé : aucun dock (même caché) ne doit rester dans la fenêtre QGIS |
| `a6_regional_locale` | Traductions de la fiche avec une locale régionale (`--locale es_ES`) |
| `c1_untrusted_cert` | Par format (WMS, WFS, WMTS, EFS, EMS) : ajout depuis un service HTTPS dont le certificat est refusé par `requests` mais accepté par QGIS. Catalogue de recette : une donnée par format, `requests` rendu méfiant (CA d'entreprise simulée) ; catalogue QA : services trouvés par `probe_catalog` |
| `ab_add_layers` | Ajout d'une couche de chaque catégorie (fichier, PostGIS, Oracle, WMS, WFS, WMTS, EFS, EMS) ; avec `RECETTE_FOREIGN_CA=1`, `requests` ne fait plus confiance aux autorités des services (CA d'entreprise simulée) |
| `ab_metadata_sheets` | Ouverture de toutes les pages des fiches de chaque type de métadonnée |
| `upgrade_setup`, `upgrade_check` | Mise à jour 3.7.1 → version testée (`--refs 3.7.1,worktree --keep-profile`) |
| `r1_token_expired` | Jeton expiré en cours de session : renouvellement et nouvel envoi de la recherche |
| `r2_network_loss` | Perte de réseau (proxy refusé, DNS) puis retour : scénario d'observation, à comparer entre versions |
| `c5_part1_text` | Variante de `c5_part1` terminée par une recherche texte (la dernière recherche diffère de celle par défaut) ; avec `--refs HEAD,worktree` : mise à jour depuis une version qui a laissé des clés périmées |
| `f1_file_layer` | Ajout d'une couche « fichier » depuis la fiche QA `contour-des-departements` (GeoJSON accessible depuis le poste de test) |
| `q1_quicksearch_manage` | Recherches rapides : création, renommage, renommage écrasant (réponse « Oui »), suppression ; listes, JSON et QSettings cohérents |
| `g1_geofilter_layer` | Géofiltre sur une couche du projet |
| `s3_null_description` | Ajout de couche depuis une fiche dont une limitation a une description nulle |
| `g2_geofilter_empty_canvas` | Géofiltre « Emprise de la carte » dans un projet vide (carte en EPSG:4326 puis EPSG:2154) : pas de zone `box` absurde envoyée à l'API, pas d'étendue nulle enregistrée dans la recherche courante |
| `w1_wfs_empty_canvas` | Ajout d'une couche WFS dans un projet vide : pas d'erreur ni de BBOX issue de l'étendue nulle du canevas ; une fois le canevas rempli, la BBOX est de nouveau envoyée |
| `a8_db_password_log` | Avec `RECETTE_BOGUS_DB=1` : une connexion de base injoignable n'écrit pas son mot de passe dans les journaux |

Variables d'environnement lues par `run_recette.py` lors de la préparation du profil :

- `RECETTE_BOGUS_DB=1` : ajoute à la copie de test de `db_connections.json` un clone injoignable de la première connexion PostgreSQL, avec un mot de passe factice (`BOGUS_DB_PASSWORD`, qui contient `'` et `\` pour vérifier aussi le masquage de sa forme échappée).
- `RECETTE_USER_SETTINGS=1` : le profil de test part du `QGIS3.ini` du profil `default` de l'utilisateur (copié tel quel, jamais affiché), sur lequel sont réécrits les réglages du harnais (plugin activé, langue, pas de vérification des mises à jour). Sert à mesurer les performances avec les réglages réels. Avec `RECETTE_DROP_NEWSFEED=1` en plus, les entrées `NewsFeed\` (cache du fil d'actualités QGIS) sont retirées de la copie.
- `RECETTE_QGIS_PG_CONNECTIONS="Isogeo Test"` : recopie ces connexions PostgreSQL natives de QGIS depuis le profil `default` de l'utilisateur vers le profil de test (identifiants compris, jamais affichés). Utile car la connexion du fichier `db_connections.json` n'a pas les droits sur toutes les tables QA. `run_all.sh` utilise `"Isogeo Test"` par défaut (vider la variable pour s'en passer).
- `RECETTE_AUTH_DIR=_auth_recette` : identifiants copiés dans le profil de test à la place de `_auth/` (relatif à la racine du dépôt, ou absolu ; par exemple ceux de l'application du catalogue de recette, voir ci-dessous). `--catalog seed` le positionne tout seul.
- `RECETTE_CONFIG=<fichier>` : configuration copiée dans le plugin de test à la place de `config.json` (relatif à la racine du dépôt, ou absolu), par exemple pour viser une autre API ; à combiner avec `RECETTE_AUTH_DIR` pour des identifiants de cette API.

## Catalogue de recette (`seed/`)

Pour ne plus dépendre du catalogue QA partagé, qui évolue, `seed/seed_catalog.py` crée en QA (et seulement en QA) un catalogue dédié décrit dans `seed/catalog_spec.py` : 2 groupes de travail, une application de groupe, un catalogue et un partage par groupe, 6 services (WMS, WFS, WMTS, EFS, EMS) et une soixantaine de fiches (fichiers de `data/`, tables PostGIS et Oracle, données diffusées par services, fiche complète, fiche minimale, fiches de remplissage pour la pagination et les filtres).

- Réglages et identifiants : `.env` dans `seed/` ou `tests/recette/` (modèle `seed/.env.example`, jamais versionné ni affiché). Dépendance : `isogeo-pysdk` ≥ 3.11.1 dans le `.venv` de développement.
- `seed_catalog.py` seul affiche le plan sans appeler l'API ; `--apply` crée ce qui manque (relançable sans doublon) ; `--apply --recreate` supprime puis recrée les fiches.
- Le script écrit les identifiants de l'application dans `RECETTE_AUTH_DIR` (`client_secrets.json`) et la correspondance clé → identifiant des fiches dans `_runs/seed_manifest.json`.
- `run_recette.py --catalog seed` lance les scénarios avec ces identifiants : le plugin ne voit alors que le catalogue de recette. Les scénarios qui s'appuyaient sur `probe_catalog` (`a3`, `a6`, `c1`, `s3`, `ab_metadata_sheets`, `f1`) prennent leurs fiches dans le manifeste (`common.seed_fixtures`). Sans `--catalog seed` (défaut `qa`), rien ne change : catalogue QA partagé et `probe_catalog`.
- Les fichiers de `data/` sont générés une fois par `data/make_data.py` (Python de QGIS, pour GDAL) et versionnés.

## Résultats

Chaque run crée `_runs/<date>_<ref>[_<label>]/` (ignoré par git) avec `summary.json` et un dossier par scénario :

- `report.json` : contrôles (`checks` ; un contrôle en échec sur le code actuel = bug reproduit) et chronologie (`events`) : requêtes et signaux de l'API, exceptions Python, journal QGIS, barre de messages, fenêtres ouvertes et réponses données, états des widgets. Il est réécrit toutes les 10 s, donc disponible même si QGIS se bloque ;
- captures d'écran `NN_<étape>.png` ;
- `plugin_debug.log` : journal du plugin en niveau DEBUG (utile pour compter les requêtes envoyées / reçues).

Les profils QGIS de test sont créés dans `%LOCALAPPDATA%\isogeo_recette` (variable `RECETTE_PROFILES` pour changer) : sous le dépôt, les chemins du plugin dépassent la limite Windows de 260 caractères et Python n'arrive plus à importer certains modules.

Les tests TLS de `probe_catalog` (~10 min) sont réutilisés d'un run à l'autre, sauf avec `RECETTE_PROBE_TLS=1`.

## Écrire un scénario

Un module `scenarios/<nom>.py` exposant `run(h)`, où `h` est le `Harness` de `harness/core.py` : `h.plugin`, `h.form`, `h.click(widget)`, `h.choose(combo, index=|text=|data=)`, `h.wait_signal("search", since)`, `h.settle()`, `h.state(label)`, `h.shot(nom, widget)`, `h.check(nom, condition, **détails)`, `h.log(type, **données)`, `h.answer_next(réponse)` pour la prochaine boîte de dialogue bloquante. Les briques communes (ouvrir le plugin, attendre une recherche, afficher les résultats en 3.7.1 comme en 4.x, ajouter une couche depuis une ligne de résultats, ouvrir une fiche…) sont dans `scenarios/common.py`.

Comportement des dialogues : les fenêtres du plugin ouvertes avec `show()` (fiche de métadonnées, formulaire d'authentification) sont laissées ouvertes ; les boîtes bloquantes (`QMessageBox`, erreurs SSL et identifiants de QGIS) sont répondues automatiquement (bouton d'échappement par défaut, ou la réponse mise en file par `h.answer_next`).
