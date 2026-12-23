"""Ce que la base sait du rythme d'un compte : ses publications et l'heure avant laquelle rien ne part.

Gardé en base : un redémarrage ne fait jamais partir une annonce plus tôt. Les règles sont dans rythme.py.
"""
import random

from . import base, boutique
from .rythme import Rythme

CLE = "publication_prochaine_%s"


class MemoireRythme:
    def __init__(self, compte):
        self.compte = compte

    def publications(self):
        """Les heures des annonces en ligne, et des clics dont on ne sait pas encore s'ils en ont donné une : ils comptent pareil."""
        with base.connexion() as c:
            doutes = c.execute("SELECT le FROM publications WHERE compte=? AND etat IN ('clic','incertain')", (self.compte,)).fetchall()
        return [a["publiee_le"] for a in boutique.annonces() if a["compte"] == self.compte] + [d["le"] for d in doutes]

    def prochaine(self):
        return float(base.lire(CLE % self.compte) or 0)

    def retenir(self, quand):
        base.ecrire(CLE % self.compte, str(quand))


def rythme_de(compte, hasard=random.uniform):
    return Rythme(compte, MemoireRythme(compte), hasard)
