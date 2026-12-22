#!/bin/bash
# Double-clic : montre où en est la fabrication des fiches sur le serveur, et copie le dernier article sur le Mac.
ssh bot@77.42.120.58 'cd /opt/bot-vinted/data/comptes/vittoria_nike/articles 2>/dev/null || { echo "Aucun article commencé."; exit; }
echo "== Articles (le plus récent en haut) =="; ls -t | head -3
D=$(ls -t | head -1); echo; echo "== Dernier : $D =="
date "+Il est %H:%M"
echo "Photos du fournisseur lues : $(ls $D/fournisseur_page 2>/dev/null | wc -l)"
echo "Fiche studio (article.json) : $([ -f $D/article.json ] && echo oui || echo pas encore)"
echo "Photos fabriquées :"; ls -l --time-style=+%H:%M $D/photos 2>/dev/null | awk "NR>1{print \"  \"\$6\"  \"\$7}"
if [ -f $D/studio.json ]; then
  echo "Studio terminé ✅ — contrôle de chaque vue :"
  /opt/bot-vinted/.venv/bin/python - $D/studio.json <<PY
import json, sys
d = json.load(open(sys.argv[1]))
for j in d["vues"]:
    print("  %s : %s (%s essai(s)) %s" % (j["vue"], "livrée" if j["livree"] else "ÉCARTÉE", j["essais"], j["controle"][:160]))
for n in d["non_faites"]:
    print("  non faite :", n[:160])
PY
fi
echo; echo "== Fin du journal =="; tail -n 4 /opt/bot-vinted/data/pilote.log | cut -c1-160'
# Copie aussi le dernier article sur le Mac (articles/_dernier), pour que Claude l'analyse. Rien n'est modifié sur le serveur.
DIST=/opt/bot-vinted/data/comptes/vittoria_nike/articles
cd "$(dirname "$0")"
A=$(ssh bot@77.42.120.58 "ls -t $DIST | head -1")
rm -rf articles/_dernier && mkdir -p articles/_dernier
scp -q -r "bot@77.42.120.58:$DIST/$A/*" articles/_dernier/ && echo "$A" > articles/_dernier/NUMERO \
  && echo "== Copie : article $A copié dans articles/_dernier" || echo "== Copie : ❌ pas marché"
echo; read -p "Appuie sur Entrée pour fermer."
