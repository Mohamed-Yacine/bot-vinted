"""Le stock (règle P2) : « stock » pour la liste, « stock <article> <nombre> » pour le changer."""
import re
import unicodedata

from . import Commande
from .. import stock


def lire(texte):
    """('1475', 3), ou None."""
    mots = unicodedata.normalize("NFC", texte).split()
    if len(mots) < 3 or mots[0].casefold() != "stock" or not re.fullmatch(r"[0-9]+", mots[-1]):
        return None
    return " ".join(mots[1:-1]), int(mots[-1])


class StockListe(Commande):
    nom, aide, rang, priorite = "stock", "le stock de chaque article", 75, 10

    def texte(self, m):
        return stock.liste()


class StockFixer(Commande):
    priorite = 40

    def reconnait(self, m):
        return lire(m.texte)

    def texte(self, m, ref, pieces):
        try:
            f = stock.trouver(ref)
            stock.fixer(f["compte"], f["id"], pieces)
        except ValueError as e:
            return "❌ Rien changé : %s. Tape « stock » pour voir la liste." % e
        return "📦 C'est noté.\n" + stock.ligne(f)
