"""« statut » : l'état du serveur et du bot."""
from . import Commande


class Statut(Commande):
    nom, aide, rang, priorite = "statut", "l'état du serveur et du bot", 10, 10

    def texte(self, m):
        from ..__main__ import etat
        return "📊 Statut\n" + etat()
