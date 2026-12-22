"""« tableau » : le lien du tableau de bord et les cartes en cours."""
from . import Commande
from .. import cartes, config


class Tableau(Commande):
    nom, aide, rang, priorite = "tableau", "le lien du tableau de bord et les cartes", 50, 10

    def texte(self, m):
        from ..__main__ import adresse_tableau

        def n(*s):
            return len(cartes.par_statut(*s))
        adresse = adresse_tableau()
        texte = ("✅ Ton tableau de bord est prêt. Touche ce lien :\n%s\n\n(Si la page ne s'ouvre pas, allume Tailscale sur cet appareil.)\n\n" % adresse if adresse else
                 "Le tableau de bord n'est pas joignable : Tailscale ne répond pas.\n\n")
        texte += ("🗂️ Cartes\n⏳ En attente : %d\n✅ Validées : %d\n✏️ Corrigées : %d\n❌ Refusées : %d"
                 % (n("a_envoyer", "en_attente", "en_correction"), n("valide"), n("corrige"), n("refuse")))
        for v in cartes.par_statut("en_attente", "en_correction")[-8:]:
            texte += "\n• n°%d %s → %s" % (v["id"], config.TYPES[v["type"]][0], config.MEMBRES[v["pour"]]["prenom"])
        return texte
