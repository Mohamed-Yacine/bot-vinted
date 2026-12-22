#!/bin/bash
# Double-clic : le bot lit la page « Vendre un article » de vittoria_nike, SANS rien remplir ni cliquer,
# puis copie la carte et la capture sur le Mac (articles/_vinted) pour que Claude les analyse.
cd "$(dirname "$0")"
ssh bot@77.42.120.58 'cd /opt/bot-vinted && .venv/bin/python -m pilote.vinted carte vittoria_nike'
mkdir -p articles/_vinted
scp -q "bot@77.42.120.58:/opt/bot-vinted/data/vinted_carte/vittoria_nike.*" articles/_vinted/ && echo "✅ Carte copiée dans articles/_vinted"
echo; read -p "Appuie sur Entrée pour fermer."
