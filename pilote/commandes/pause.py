"""« pause » et « reprends » : le bot retient ses cartes et ne publie plus."""
from . import Commande
from .. import base


class Pause(Commande):
    nom, aide, rang, priorite = "pause", "ne plus envoyer de cartes", 30, 10

    def texte(self, m):
        base.ecrire("pause", "oui")
        return "⏸️ En pause. Les nouvelles cartes attendront, et rien n'est publié sur Vinted. Tape « reprends » pour relancer."


class Reprends(Commande):
    nom, aide, rang, priorite = "reprends", "recommencer à envoyer les cartes", 40, 10

    def texte(self, m):
        base.ecrire("pause", "non")
        return "▶️ C'est reparti."
