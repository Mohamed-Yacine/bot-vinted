"""La publication sur Vinted : rampe et horaires (règles P1 et P4)."""
# Le bot SAIT publier (22/12/2026). Il ne publie que si Yacine a écrit « publication on » : coupé par défaut, en base.
VINTED_RELIE = True
# Rampe d'un compte : annonces permises le 1er, 2e, 3e jour de publication (à partir de la 1re annonce), puis RAMPE_ENSUITE.
# Règle R2 (21/12/2026) : la rampe ne limite QUE la publication sur Vinted, plus les recherches ni les photos.
RAMPE = [1, 2, 3]
RAMPE_ENSUITE = 5
# Règle P4 (22/12/2026) : les heures et les écarts de publication, en secondes.
PUBLICATION = {"debut": 9, "ouverture_varie": 55 * 60, "fin": 22, "marge_fin": 10 * 60, "ecart": (45 * 60, 150 * 60)}
