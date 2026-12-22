"""« prix <article> <montant> » : prix fixé à la main. « achat <article> <montant> » : prix réellement payé."""
import unicodedata

from . import Commande
from .. import boutique, prix


def lire(texte):
    """('prix', 'cargo vert', '29,90'), ou None si le message n'a pas exactement cette forme."""
    mots = unicodedata.normalize("NFC", texte).strip().split()
    if len(mots) < 3 or mots[0].casefold() not in ("prix", "achat"):
        return None
    montant = mots[-1]
    if mots[-1] in ("€", "euros") and len(mots) >= 4:
        montant, mots = mots[-2], mots[:-1]
    if not any(ch.isdigit() for ch in montant):
        return None
    return mots[0].casefold(), " ".join(mots[1:-1]), montant


class PrixOrdre(Commande):
    priorite = 42

    def reconnait(self, m):
        return lire(m.texte)

    def texte(self, m, genre, ref, montant):
        c = prix.lire_montant(montant)
        if not c or c <= 0:
            return "Je n'ai pas compris le montant « %s »." % montant
        try:
            if genre == "prix":
                a = prix.fixer_a_la_main(ref, c)
                return "✅ %s : prix fixé à %s. La grille ne le recalculera plus." % (a["titre"], boutique.euros(c))
            a, n = prix.achat_reel(ref, c)
            return "✅ %s : prix d'achat corrigé à %s, plancher %s%s." % (
                a["titre"], boutique.euros(c), boutique.euros(a["plancher"]),
                " (marge de %d vente corrigée)" % n if n else "")
        except prix.PrixInterdit as e:
            return "❌ " + str(e)
