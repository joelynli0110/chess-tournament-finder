#!/usr/bin/env bash
# Daily data job on the server; run by deploy/chess-daily.timer.
# Run it on one machine only, or pages are fetched twice.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data/logs
exec >>data/logs/daily.log 2>&1
echo "--- $(date -u '+%Y-%m-%d %H:%M UTC')"

run() { docker compose run --rm -T web python -m "chess_tournament_finder.$1" "${@:2}"; }

run fide_update
run collect --federations GER AUT SUI NED BEL LUX FRA DEN POL CZE ITA ESP HUN ENG --exclude 1457665
run retention
run precompute
