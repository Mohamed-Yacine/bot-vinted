"""Les prix, en centimes. Voir CLAUDE.md, section Prix (règles PL1 à PL5)."""
# Grille : (prix d'achat, multiplicateur). Entre deux points : au prorata. Au-delà du dernier : le dernier.
# Après un recalage validé par Yacine, la grille en vigueur est rangée en base (commande « prix » pour la voir).
GRILLE = [(100, 6.0), (300, 4.5), (500, 3.6), (1000, 2.8), (1500, 2.5), (2000, 2.3), (3000, 2.0), (4000, 1.8)]
PLANCHER = {"marge_min": 1000, "coef_min": 1.4}          # jamais sous max(achat + 10 €, achat × 1,4)
RELEVE_MAX = 24 * 3600                                     # relevé Shein de moins de 24 h pour une carte fiche
BAISSES = {"jours": [3, 6], "pourcent": 10, "max": 2}      # −10 % au 3e jour, encore −10 % au 6e, 2 max
OFFRES = {"accepte": 0.92, "accepte_favoris": 0.88, "favoris": 40, "contre": 0.92, "remise_favoris": 0.05}
RECALAGE_TOUTES = 10                                       # bilan et proposition de grille toutes les 10 ventes
