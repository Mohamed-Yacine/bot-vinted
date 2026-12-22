"""« en ligne 1475 » / « pas en ligne 1475 » : Yacine a regardé le dressing après un clic au résultat incertain."""
import re

from . import Commande
from .. import boutique, publieur


def lire(texte):
    m = re.fullmatch(r"\s*(pas\s+)?en\s+ligne\s+([0-9]+)\s*", texte, re.I)
    return (not m.group(1), m.group(2)) if m else None


class EnLigne(Commande):
    priorite = 22
    admin = True
    refus = "Cette réponse est réservée à Yacine."

    def reconnait(self, m):
        return lire(m.texte)

    def texte(self, m, en_ligne, ref):
        try:
            f = publieur.trancher(ref, en_ligne)
        except ValueError as e:
            return "❌ Rien changé : %s." % e
        return ("🟢 Noté, « %s » est en ligne." if en_ligne else "👍 Noté, « %s » n'est pas partie. Je la reproposerai demain.") % f["titre"] \
            + (" Écris « compte ok » pour que je reprenne." if not boutique.compte_autorise(f["compte"]) else "")
