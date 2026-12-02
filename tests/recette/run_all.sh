#!/bin/sh
# Full acceptance campaign: scenarios on the tested version and on 3.7.1 (reference), simulated
# corporate CA, robustness, acceptance catalog (seed/, needs seed_catalog.py --apply once),
# 3.7.1 -> tested version upgrade, regional locale. About 1h45.
# Usage (Git Bash, from the repository root): sh tests/recette/run_all.sh [tested-ref, default worktree]
PY="C:/Program Files/QGIS 3.44.8/apps/Python312/python.exe"
RUN="tests/recette/run_recette.py"
REF="${1:-worktree}"
BUGS="smoke,c2_reset,c3_reopen,c4_quicksearch_reclick,a1_concurrent_request,a3_md_attributes_resize,a4_order_persist,a5_reload_open_dock,a5b_closed_docks"
AB="ab_add_layers,ab_metadata_sheets,c1_untrusted_cert"
EXTRAS="f1_file_layer,q1_quicksearch_manage,g1_geofilter_layer,s3_null_description,w1_wfs_empty_canvas,g2_geofilter_empty_canvas"
SEED="smoke,a3_md_attributes_resize,ab_add_layers,ab_metadata_sheets,c1_untrusted_cert,f1_file_layer,s3_null_description,g1_geofilter_layer,w1_wfs_empty_canvas"
# QGIS PostgreSQL connection with rights on every QA table (the db_connections.json one has not)
export RECETTE_QGIS_PG_CONNECTIONS="${RECETTE_QGIS_PG_CONNECTIONS-Isogeo Test}"

"$PY" $RUN --ref "$REF" --scenarios probe_catalog --timeout 900
for ref in "$REF" 3.7.1; do
    "$PY" $RUN --ref "$ref" --scenarios "$BUGS,$AB" --timeout 900 --label bugs_ab
    "$PY" $RUN --ref "$ref" --scenarios c5_part1,c5_part2 --keep-profile --timeout 300 --label c5
    "$PY" $RUN --ref "$ref" --scenarios r1_token_expired,r2_network_loss --timeout 400 --label robustness
    "$PY" $RUN --ref "$ref" --scenarios "$EXTRAS" --timeout 400 --label extras
    RECETTE_FOREIGN_CA=1 "$PY" $RUN --ref "$ref" --scenarios ab_add_layers --timeout 900 --label corporate_ca
    RECETTE_BOGUS_DB=1 "$PY" $RUN --ref "$ref" --scenarios a8_db_password_log --timeout 300 --label a8
    "$PY" $RUN --ref "$ref" --catalog seed --scenarios "$SEED" --timeout 900 --label seed
done
"$PY" $RUN --scenarios upgrade_setup,upgrade_check --refs "3.7.1,$REF" --keep-profile --timeout 300 --label upgrade
"$PY" $RUN --ref "$REF" --scenarios a6_regional_locale --locale es_ES --timeout 300 --label es_ES
"$PY" $RUN --ref "$REF" --catalog seed --scenarios a6_regional_locale --locale es_ES --timeout 300 --label seed_es_ES
