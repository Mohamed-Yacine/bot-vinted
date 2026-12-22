#!/bin/bash
# Double-clic UNE SEULE FOIS : installe le lanceur en arrière-plan, pour que Claude lance lui-même les scripts
# du bot Vinted (ex. Carte_vinted, Etat_fiches) sans prendre ton écran. Ne concerne que le dossier bot-vinted.
# Pour l'enlever : launchctl unload ~/Library/LaunchAgents/fr.botvinted.lanceur.plist puis supprimer ce fichier.
P="$HOME/Projets/bot-vinted"; PL="$HOME/Library/LaunchAgents/fr.botvinted.lanceur.plist"
mkdir -p "$P/.lanceur/fait" "$HOME/Library/LaunchAgents"
chmod +x "$P/outils/lanceur.sh"
cat > "$PL" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>fr.botvinted.lanceur</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$P/outils/lanceur.sh</string></array>
  <key>WatchPaths</key><array><string>$P/.lanceur</string></array>
  <key>StandardErrorPath</key><string>$P/.lanceur/lanceur.err</string>
</dict></plist>
PLIST
launchctl unload "$PL" 2>/dev/null; launchctl load "$PL" && echo "✅ Lanceur installé : Claude peut maintenant lancer les scripts du bot Vinted en arrière-plan."
echo; read -p "Appuie sur Entrée pour fermer."
