"""« invite » : le lien d'invitation d'Adnene (Yacine seulement)."""
from . import Commande
from .. import base


class Invite(Commande):
    nom, aide, rang, priorite = "invite", "créer le lien d'invitation d'Adnene", 100, 10
    admin = True

    def texte(self, m):
        robot = base.lire("robot")
        if not robot:
            return "Je ne connais pas encore mon nom Telegram, réessaie dans une minute."
        code = base.inviter("adnene", 24 * 60)
        return ("👤 Transfère ce lien à Adnene, et à personne d'autre. Il doit l'ouvrir et appuyer sur Démarrer.\n"
                "Valable 24 h, une seule fois :\nhttps://t.me/%s?start=%s" % (robot, code))
