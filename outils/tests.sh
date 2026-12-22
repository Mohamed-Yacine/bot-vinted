#!/bin/bash
# TOUS les tests, vraies pages Shein comprises. Échoue aussi si un seul test est sauté.
# Avec « frais » : va d'abord chercher sur le serveur les dernières pages lues par le bot.
cd "$(dirname "$0")/.."
if [ "$1" = "frais" ]; then
  mkdir -p tests/pages && scp -q "bot@77.42.120.58:/opt/bot-vinted/data/shein_pages/*.html" tests/pages/ || echo "⚠️ pages pas mises à jour"
fi
sortie=$(python3 -m unittest discover tests 2>&1); code=$?
echo "$sortie" | grep -E "^(FAIL|ERROR):|^Ran|^OK|^FAILED"
if echo "$sortie" | grep -q "skipped="; then echo "❌ Des tests ont été sautés (pages Shein absentes ?)"; exit 1; fi
exit $code
