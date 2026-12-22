"""« annonce 1475 » : la carte des 10 champs Vinted, à valider ou à modifier (règle P9)."""
import re

from . import Commande
from .. import carte_envoi, cartes, stock


def lire(texte):
    m = re.fullmatch(r"\s*annonce\s+([0-9]+)\s*", texte, re.I)
    return (m.group(1),) if m else None


class AnnonceCarte(Commande):
    priorite = 41

    def reconnait(self, m):
        return lire(m.texte)

    def texte(self, m, ref):
        """Marche aussi quand la publication est coupée : rien ne part."""
        try:
            f = stock.trouver(ref)
            n = carte_envoi.proposer(f["compte"], f["id"])
        except ValueError as e:
            return "❌ Pas de carte : %s." % e
        statut = cartes.lire(n)["statut"]
        return "✅ Tu l'as déjà validée (carte n°%d)." % n if statut == "valide" else \
            "🚀 L'annonce est sur la carte n°%d." % n
