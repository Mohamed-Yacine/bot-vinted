"""« ventes » : le résumé des ventes."""
from . import Commande
from .. import boutique


class Ventes(Commande):
    nom, aide, rang, priorite = "ventes", "les ventes", 20, 10

    def texte(self, m):
        return boutique.resume_ventes()
