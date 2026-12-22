"""« prix » seul : la grille des prix en vigueur."""
from . import Commande
from .. import prix


class PrixGrille(Commande):
    nom, aide, rang, priorite = "prix", "la grille des prix actuelle", 70, 10

    def texte(self, m):
        return prix.texte_grille()
