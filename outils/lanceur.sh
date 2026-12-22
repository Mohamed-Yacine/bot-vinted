#!/bin/bash
# Lanceur en arrière-plan du bot Vinted (installé par Installer_lanceur.command).
# macOS le réveille dès qu'un fichier arrive dans .lanceur/ : il exécute chaque *.sh, un par un, dans le dossier
# du projet, et range le script et son résultat dans .lanceur/fait/. Seul le projet bot-vinted est concerné.
P="$HOME/Projets/bot-vinted"; D="$P/.lanceur"
mkdir -p "$D/fait"
exec 9>"$D/.verrou"; /usr/bin/lockf -t 0 9 2>/dev/null || exit 0    # un seul lanceur à la fois
for f in "$D"/*.sh; do
  [ -e "$f" ] || continue
  n="$(date +%Y%m%d-%H%M%S)-$(basename "$f" .sh)"
  mv "$f" "$D/fait/$n.sh"
  ( cd "$P" && /bin/bash "$D/fait/$n.sh" ) > "$D/fait/$n.log" 2>&1
  echo "=== fin (code $?) ===" >> "$D/fait/$n.log"
done
