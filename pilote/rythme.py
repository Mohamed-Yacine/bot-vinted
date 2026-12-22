"""Le rythme de publication d'un compte (règle P4, 22/12/2026). Dit seulement « maintenant » ou « pas avant telle heure ».

Un objet par compte ; tout est gardé en base, donc un redémarrage ne fait jamais partir une annonce plus tôt.
"""
import random
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import base, boutique, chaine, config

CLE = "publication_prochaine_%s"


class Rythme:
    def __init__(self, compte, hasard=random.uniform):
        self.compte, self.hasard = compte, hasard

    # --- la journée ---
    @staticmethod
    def _a(maintenant, heure, jours=0):
        d = datetime.fromtimestamp(maintenant, ZoneInfo(config.FUSEAU)) + timedelta(days=jours)
        return d.replace(hour=heure, minute=0, second=0, microsecond=0).timestamp()

    def ouverture(self, maintenant, jours=0):
        """L'heure de la première annonce possible : différente chaque jour et pour chaque compte, stable dans la journée."""
        debut = self._a(maintenant, config.PUBLICATION["debut"], jours)
        graine = "%s %s" % (self.compte, boutique.jour(debut, "%Y-%m-%d"))
        return debut + random.Random(graine).uniform(0, config.PUBLICATION["ouverture_varie"])

    def fermeture(self, maintenant):
        """Un peu avant 22 h : remplir une annonce prend quelques minutes."""
        return self._a(maintenant, config.PUBLICATION["fin"]) - config.PUBLICATION["marge_fin"]

    def publiees_aujourdhui(self, maintenant):
        minuit = self._a(maintenant, 0)
        return len([a for a in boutique.annonces(minuit) if a["compte"] == self.compte and a["publiee_le"] <= maintenant]
                   + [t for t in chaine.en_doute(self.compte) if minuit <= t <= maintenant])

    # --- la réponse ---
    def permis(self, maintenant):
        """(True, None, '') si une annonce peut partir maintenant, sinon (False, à partir de quand, pourquoi)."""
        demain = self.ouverture(maintenant, jours=1)
        if maintenant < self.ouverture(maintenant):
            return False, self.ouverture(maintenant), "trop tôt, la journée n'a pas commencé"
        if maintenant >= self.fermeture(maintenant):
            return False, demain, "trop tard, rien ne part après %d h" % config.PUBLICATION["fin"]
        faites, maximum = self.publiees_aujourdhui(maintenant), chaine.permises(self.compte, maintenant)
        if faites >= maximum:
            return False, demain, "déjà %d annonce(s) aujourd'hui, le maximum du jour est %d" % (faites, maximum)
        prochaine = float(base.lire(CLE % self.compte) or 0)
        if maintenant < prochaine:
            if prochaine >= self.fermeture(maintenant):
                return False, max(demain, prochaine), "la prochaine tomberait trop tard, ce sera demain"
            return False, prochaine, "je laisse un écart entre deux annonces"
        return True, None, ""

    def noter_passage(self, maintenant):
        """Après chaque annonce (ou chaque essai raté) : tire au hasard l'écart avant la suivante."""
        self.attendre(maintenant + self.hasard(*config.PUBLICATION["ecart"]))

    def attendre(self, quand):
        """Rien ne part avant `quand` (n'avance jamais une heure déjà fixée)."""
        base.ecrire(CLE % self.compte, str(max(quand, float(base.lire(CLE % self.compte) or 0))))
