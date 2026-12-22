"""Les comptes Vinted et ce qu'ils cherchent. Un compte = une niche (règles S3 et ED).

Les règles de chaque compte (style, taille homme, entrepôt UE…) sont dans pilote/comptes.py.
"""
TAILLE_COMPTE = {"vittoria_nike": "M", "eden": "M"}   # la taille du modèle ; le 1er compte est celui par défaut
# Règle S3 : « cherche » tout seul utilise ces mots, à tour de rôle (niche de Vittoria, précisée le 22/12/2026).
MOTS_RECHERCHE = ["pantalon cargo parachute femme", "pantalon cargo large femme", "pantalon outdoor nylon ample femme",
                  "pantalon cargo baggy Y2K femme", "pantalon gorpcore femme", "pantalon cargo vintage 90 femme"]
# Eden (22/12/2026, règles ED) : (recherche, type). Un type absent de TYPES_STUDIO attend que le studio sache le photographier.
MOTS_EDEN = [("PAVTROS pantalon large homme", "bas"), ("PAVTROS jogging large homme", "bas"),
             ("PAVTROS pantalon baggy homme", "bas"),
             ("coupe-vent vintage homme", "haut"), ("sweat heavyweight homme", "haut"), ("sweat boxy homme", "haut"),
             ("bomber oversize homme", "haut"), ("doudoune courte homme style coréen", "haut")]
DEBUT_COMPTES = {}      # compte déjà ancien, qui publiait avant le bot : {"nom": "2026-01-31"}
