"""Le recalage : toutes les 10 ventes, une carte de bilan propose une nouvelle grille. Elle ne change qu'après le ✅ de Yacine."""
import json

from . import base, boutique, cartes, config, depot_prix, prix


def verifier_recalage():
    """Toutes les 10 ventes : carte de bilan. La grille ne change qu'après le ✅ de Yacine."""
    en_cours = base.lire("recalage_carte")
    if en_cours:
        carte = cartes.lire(int(en_cours))
        if carte["statut"] == "valide":
            base.ecrire("grille", base.lire("recalage_grille"))
            base.ecrire("recalage_carte", "")
        elif carte["statut"] in ("refuse", "corrige", "erreur"):
            base.ecrire("recalage_carte", "")     # ✏️ : la version corrigée repasse par une nouvelle carte
        return
    toutes = boutique.ventes()
    fait = int(base.lire("recalage_fait", "0"))
    if len(toutes) // config.RECALAGE_TOUTES <= fait:
        return
    texte, proposition = prix.bilan(toutes[-config.RECALAGE_TOUTES:], depot_prix.tous(), depot_prix.grille())
    numero = cartes.creer("finance", texte)
    base.ecrire("recalage_carte", str(numero))
    base.ecrire("recalage_grille", json.dumps(proposition))
    base.ecrire("recalage_fait", str(len(toutes) // config.RECALAGE_TOUTES))
