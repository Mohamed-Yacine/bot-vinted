"""« tus » : ce que le bot a gardé pour lui ces 24 h."""
from . import Commande
from .. import alertes, boutique


class Tus(Commande):
    nom, aide, rang, priorite = "tus", "ce que le bot a gardé pour lui", 60, 10

    def texte(self, m):
        lignes = alertes.tus()
        if not lignes:
            return "🔇 Rien n'a été tu ces dernières 24 h."
        return "🔇 Gardé pour moi (24 h) :\n" + "\n".join("• %s : %s (%s)" % (
            boutique.jour(l["le"], "%H:%M"), l["texte"].replace("\n", " ")[:120], l["raison"]) for l in lignes)
