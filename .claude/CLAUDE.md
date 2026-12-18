# Isogeo QGIS Plugin

Plugin QGIS de recherche et d'ajout de données géographiques via l'API Isogeo.

## Commandes de build

Tout passe par `make.bat` (Windows). Commandes individuelles :

```batch
# 1. Mettre à jour les sources de traduction (.ts) depuis le code Python et les .ui
pylupdate5 -noobsolete -verbose isogeo_search_engine.pro

# 2. Compiler les traductions .ts → .qm (une par langue)
qt5-tools lrelease .\i18n\isogeo_search_engine_fr.ts
qt5-tools lrelease .\i18n\isogeo_search_engine_en.ts
qt5-tools lrelease .\i18n\isogeo_search_engine_es.ts
qt5-tools lrelease .\i18n\isogeo_search_engine_pt_BR.ts

# 3. Compiler les ressources Qt (icônes, images)
pyrcc5 resources.qrc -o resources_rc.py

# 4. Packager le plugin en .zip
python tools\plugin_packager.py
```

**Après `pyrcc5`** : changer la ligne 9 de `resources_rc.py` : `from PyQt5 import QtCore` → `from qgis.PyQt import QtCore` (nécessaire pour la compatibilité QGIS 4 / PyQt6).

## Qualité du code

Après chaque série de modifications de code (Edit ou Write) :

1. Invoquer systématiquement le skill `/simplify` sur les fichiers modifiés.
2. Lancer le skill `qgis-security-scan` (`tools/qgis_security_scan.py`), avant la recette : plugins.qgis.org bloque toute version dont le zip a un seul résultat bandit ou detect-secrets.
3. Vérifier qu'aucune régression fonctionnelle n'a été introduite : pour chaque changement effectué, analyser l'équivalence comportementale avec le code original (même logique, mêmes cas limites couverts, mêmes effets de bord conservés), puis le confirmer en conditions réelles avec la recette automatisée (section suivante).

## Recette automatisée (`tests/recette/`)

Harnais qui pilote le plugin dans un vrai QGIS 3.44 (Windows), sans intervention humaine : il construit le plugin avec `tools/plugin_packager.py` (comme une release), l'installe dans un profil QGIS isolé, lance QGIS avec un scénario (clics, sélections, fiches, ajout de couches…), enregistre requêtes API, exceptions, journaux, dialogues, états des widgets et captures d'écran, puis ferme QGIS. Mode d'emploi détaillé : `tests/recette/README.md`.

```bash
PY="C:/Program Files/QGIS 3.44.8/apps/Python312/python.exe"
"$PY" tests/recette/run_recette.py --ref worktree --scenarios smoke,c2_reset   # code courant
"$PY" tests/recette/run_recette.py --ref 3.7.1 --scenarios c2_reset            # version de référence
sh tests/recette/run_all.sh                                                    # campagne complète (~45 min)
"$PY" tests/recette/summarize.py --since <AAAAMMJJ-HHMMSS>                    # tableau de synthèse
```

**Règle de travail** : un constat issu d'une revue de code n'est corrigé qu'après avoir été reproduit par un scénario du harnais sur le code actuel, et de préférence comparé à la version de référence (`--ref <tag>`) pour distinguer régression et défaut préexistant. Chaque correction est ensuite revalidée par le même scénario et par la campagne complète, y compris après un passage `/simplify` (une retouche « sans effet » peut casser le comportement à l'exécution).

**Points d'attention** :

- L'API utilisée est celle de `config.json` (QA). `_auth/` est copié dans le profil de test sans jamais être lu.
- Les profils QGIS de test vont dans `%LOCALAPPDATA%\isogeo_recette` : sous le dépôt, les chemins dépassent la limite Windows de 260 caractères et les imports Python échouent. Les rapports et captures vont dans `tests/recette/_runs/` (ignoré par git).
- Les fenêtres modales du plugin ouvertes avec `show()` (fiche de métadonnées) sont laissées ouvertes ; seules les boîtes de dialogue bloquantes (`QMessageBox`, erreurs SSL de QGIS) sont répondues automatiquement, et l'ajout de couche répond « Oui » aux popups de limitation.
- La 3.7.1 déclare `qgisMaximumVersion=3.41` : sa copie de test est relevée à 3.99 pour se charger sur QGIS 3.44 (le code n'est pas modifié).
- `probe_catalog` cherche dans le catalogue QA les données nécessaires aux scénarios qui en dépendent (`_runs/probe_latest.json`) ; ses tests TLS (~10 min) sont réutilisés sauf avec `RECETTE_PROBE_TLS=1`.
- Un scénario = un module `tests/recette/scenarios/<nom>.py` exposant `run(h)` ; briques communes dans `scenarios/common.py`.

## Règles strictes

- **NE JAMAIS lire le répertoire `_auth/`** : il contient des secrets OAuth sensibles.
- **NE JAMAIS modifier `resources_rc.py`**, sauf la ligne 9 (`from qgis.PyQt import QtCore`) qui doit être réappliquée après chaque `pyrcc5`.

## Formatage et linting

- **black** : `black --target-version py37 --line-length 150`
- **flake8** : `flake8 --max-complexity 10 --max-line-length 150`
- **pylint** : config dans `tools/pylintrc`

## Architecture des modules

Point d'entrée : `isogeo.py` (classe `Isogeo`, chargée par QGIS).

```
modules/
├── api/
│   ├── auth.py          # Authenticator — OAuth2 avec l'API Isogeo
│   ├── request.py       # ApiRequester — requêtes REST vers l'API
│   └── shares.py        # SharesParser — parsing des partages
├── layer/
│   ├── add_layer.py     # LayerAdder — ajout de couches au projet QGIS
│   ├── geo_service.py   # GeoServiceManager — WMS/WFS/WMTS/OGC
│   ├── database.py      # DataBaseManager — connexions PostGIS, Oracle, etc.
│   ├── limitations_checker.py  # Validation des capacités de couche
│   └── metadata_sync.py       # Synchronisation des métadonnées
├── results/
│   ├── display.py       # ResultsManager — affichage des résultats de recherche
│   └── cache.py         # CacheManager — cache des résultats
├── metadata_display.py  # MetadataDisplayer — fiche de métadonnées détaillée
├── search_form.py       # SearchFormManager — logique du dock principal
├── settings_manager.py  # SettingsManager — étend QSettings
├── quick_search.py      # QuickSearchManager — recherches rapides sauvegardées
├── tools.py             # IsogeoPlgTools — utilitaires divers
├── user_inform.py       # UserInformer — messages et notifications
└── portal_base_url.py   # Configuration URL portail
```

## Conventions de nommage des widgets UI

Les widgets suivent un préfixe indiquant leur classe Qt :

| Préfixe | Classe Qt       |
|---------|-----------------|
| `btn_`  | QPushButton     |
| `cbb_`  | QComboBox       |
| `txt_`  | QLineEdit       |
| `ico_`  | QLabel (icône)  |
| `lbl_`  | QLabel (texte)  |
| `tab_`  | QTabWidget      |
| `tbl_`  | QTableWidget    |
| `grp_`  | QGroupBox       |
| `lyt_`  | QGridLayout     |

## Traductions (i18n)

4 langues supportées : français, anglais, espagnol, portugais brésilien.

**Workflow :**
1. Les chaînes traduisibles sont marquées avec `self.tr("...")` dans le code Python et via Qt Designer dans les `.ui`
2. `pylupdate5` scanne les fichiers listés dans `isogeo_search_engine.pro` (SOURCES + FORMS) et met à jour les fichiers `.ts`
3. Les traducteurs éditent les `.ts` avec Qt Linguist
4. `qt5-tools lrelease` compile les `.ts` en `.qm` (binaires chargés au runtime)

**Fichiers :**
- Sources : `i18n/isogeo_search_engine_{locale}.ts` (XML Qt Linguist)
- Compilés : `i18n/isogeo_search_engine_{locale}.qm` (binaires)
- Projet Qt : `isogeo_search_engine.pro` (liste les fichiers à scanner pour les traductions)

## Documentation en ligne

La doc utilisateur (<https://help.isogeo.com/doc-plugin-qgis/>) vient du dépôt <https://github.com/isogeo/doc-plugin-qgis> (MkDocs). Le clone local est déclaré dans `additionalDirectories` de `.claude/settings.json` (non versionné, chemin propre au poste).

- Pages en `docs/{fr,en,es,pt-BR}/` ; historique des versions dans `docs/<langue>/appendices/versions.md`.
- Limiter les recherches à `docs/` : le clone contient un `.venv`.
- Le `changelog` de `metadata.txt` pointe vers les ancres de la page des versions : `#latest` pour la dernière version, `#<version sans points>-<mois>-<jour>-<année>` (ex. `#401-december-2-2026`) pour les autres. Vérifier l'ancre dans la doc avant de l'écrire.
- Les commandes git sur la doc se lancent avec `git -C <clone>` (dépôt différent du cwd).

## Contexte du projet

- **QGIS** : 3.16+ (PyQt5) et 4.x (PyQt6) — compatibilité duale. Ne pas supposer les mappings de versions Qt/QGIS — vérifier dans le code existant ou la documentation avant de planifier.
- **Python** : 3.9 (build CI), compatible 3.7+
- **Environnement de test** : QGIS 3.44.8
- **CI/CD** : Azure Pipelines (`azure-pipelines.yml`)
- **Distribution** : ZIP packagé pour le dépôt de plugins QGIS
