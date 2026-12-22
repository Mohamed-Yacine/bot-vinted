#!/bin/bash
# Double-clic : copie sur le Mac les dernières vraies pages Shein lues par le bot (pour les tests).
cd "$(dirname "$0")"
mkdir -p tests/pages
scp -q "bot@77.42.120.58:/opt/bot-vinted/data/shein_pages/*.html" tests/pages/ && echo "✅ $(ls tests/pages | wc -l | tr -d ' ') pages Shein copiées dans tests/pages."
echo; read -p "Appuie sur Entrée pour fermer."
