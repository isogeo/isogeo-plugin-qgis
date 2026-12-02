---
name: qgis-security-scan
description: Reproduit en local le scan de sécurité de plugins.qgis.org (bandit + detect-secrets sur le zip du plugin packagé comme par la CI) et dit si la version serait bloquée. À lancer après toute modification du code du plugin, avant la recette automatisée (tests/recette) et avant tout tag ou upload sur plugins.qgis.org, ou quand le site a bloqué une version.
---

Vérifie que le plugin passerait le scan de sécurité de plugins.qgis.org, sans avoir à l'uploader.

## Ce que fait le script

`tools/qgis_security_scan.py` reproduit le scanner du site ([qgis/QGIS-Plugins-Website](https://github.com/qgis/QGIS-Plugins-Website), `qgis-app/plugins/security_scanner.py`) :

- construit le zip avec `tools/plugin_packager.py`, comme le pipeline Azure, à partir du working tree (ou de `--ref`) : les fichiers du zip sont ceux du dépôt, donc les numéros de ligne affichés sont ceux du dépôt et du mail de blocage ;
- lit les règles actives dans les fichiers de règles du site (téléchargés depuis GitHub) : règles bandit `critical` et `warning` actives, `info` désactivées ; même chose pour les détecteurs detect-secrets ;
- lance `bandit -t <règles actives>` et `detect-secrets scan --all-files` sur le zip extrait, comme le site.

Le site bloque la version dès qu'il y a **un seul** résultat bandit (règle critique ou warning) ou detect-secrets. Les règles `warning` ne sont ignorées que si on les coche à l'upload (`--skip` pour simuler ce cas).

## Instructions

1. Lancer depuis la racine du dépôt, avec le venv de dev (bandit et detect-secrets installés) :

   ```bash
   .venv/Scripts/python.exe tools/qgis_security_scan.py $ARGUMENTS
   ```

   `$ARGUMENTS` est optionnel : `--ref <tag|branche|commit>` pour une autre version que le working tree, `--zip <chemin>` pour scanner un zip déjà construit (artefact de la CI), `--skip B603,B607` pour simuler des règles cochées comme ignorées à l'upload. Si detect-secrets manque : `.venv/Scripts/python.exe -m pip install detect-secrets`.

2. Afficher le résultat à l'utilisateur. Code de sortie 0 = la version passerait, 1 = elle serait bloquée.

3. Pour chaque résultat, proposer une correction, dans cet ordre de préférence :
   - un vrai changement de code quand il est naturel (valeur par défaut inutilisée à retirer, variable renommée, lecture typée d'un réglage) ;
   - sinon `# nosec <ID>` sur la ligne signalée par bandit (le site ne passe pas `--ignore-nosec`), ou `# pragma: allowlist secret` pour detect-secrets. Pour un appel ou une définition sur plusieurs lignes, placer le commentaire juste après la parenthèse ouvrante de la première ligne, puis relancer le script pour vérifier qu'il est bien pris en compte.

4. Après correction, relancer le script jusqu'à `PASSED`, puis la recette automatisée sur les scénarios concernés (règle du CLAUDE.md du projet).
