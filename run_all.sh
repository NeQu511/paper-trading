#!/bin/bash
# Jedna runda wszystkich wirtualnych portfeli (paper trading).
cd "$(dirname "$0")"
export PYTHONIOENCODING=utf-8
run(){ echo "=== $1 ==="; python paper_hl.py "${@:2}" --tag "$1" 2>&1 | grep -E "Saldo|STOP|wstrzymany|blad|Error" ; }
run paper
run ostrozny  --lev 1   --stop 0.15 --min-agree 3
run sredni    --lev 2   --stop 0.10 --min-agree 2
run zgoda5    --lev 1   --min-agree 5
run malo      --lev 0.5 --stop 0.10
run smart     --lev 1   --stop 0.15 --min-agree 3 --smart
python dashboard.py
cp dashboard.html index.html
