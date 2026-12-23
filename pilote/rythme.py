"""Le rythme de publication d'un compte (règle P4, 22/12/2026) : « maintenant », ou « pas avant telle heure », et la rampe.

Aucune base ici (règle DEV2) : ce qui a déjà été publié et l'heure retenue viennent de `memoire` (voir memoire_rythme.py).
"""
import random
from datetime import date, timedelta

from . import config
from .calendrier import jour, local


class Rythme:
    def __init__(self, compte, memoire, hasard):
        """memoire : publications() → heures des annonces, prochaine() → heure retenue, retenir(quand). hasard(mini, maxi) → nombre."""
        self.compte, self.memoire, self.hasard = compte, memoire, hasard

    # --- la journée ---
    @staticmethod
    def _a(maintenant, heure, jours=0):
        d = local(maintenant) + timedelta(days=jours)
        return d.replace(hour=heure, minute=0, second=0, microsecond=0).timestamp()

    def ouverture(self, maintenant, jours=0):
        """L'heure de la première annonce possible : différente chaque jour et pour chaque compte, stable dans la journée."""
        debut = self._a(maintenant, config.PUBLICATION["debut"], jours)
        graine = "%s %s" % (self.compte, jour(debut, "%Y-%m-%d"))          # même graine = même heure : ce n'est pas du hasard caché
        return debut + random.Random(graine).uniform(0, config.PUBLICATION["ouverture_varie"])

    def fermeture(self, maintenant):
        """Un peu avant 22 h : remplir une annonce prend quelques minutes."""
        return self._a(maintenant, config.PUBLICATION["fin"]) - config.PUBLICATION["marge_fin"]

    def publiees_aujourdhui(self, maintenant):
        minuit = self._a(maintenant, 0)
        return len([t for t in self.memoire.publications() if minuit <= t <= maintenant])

    # --- la rampe ---
    def jour_de_rampe(self, maintenant):
        """1 + le nombre de jours AVANT aujourd'hui où ce compte a vraiment publié (Yacine, 22/12/2026).
        DEBUT_COMPTES : seulement pour un compte déjà ancien, qui publiait avant le bot (compté en jours du calendrier)."""
        aujourdhui = local(maintenant).date()
        if config.DEBUT_COMPTES.get(self.compte):
            return (aujourdhui - date.fromisoformat(config.DEBUT_COMPTES[self.compte])).days + 1
        jours = {jour(t, "%Y-%m-%d") for t in self.memoire.publications()}
        return 1 + len([j for j in jours if j < aujourdhui.isoformat()])

    def permises(self, maintenant):
        """Le nombre d'annonces permises ce jour-là."""
        j = self.jour_de_rampe(maintenant)
        return config.RAMPE[j - 1] if j <= len(config.RAMPE) else config.RAMPE_ENSUITE

    # --- la réponse ---
    def permis(self, maintenant):
        """(True, None, '') si une annonce peut partir maintenant, sinon (False, à partir de quand, pourquoi)."""
        demain = self.ouverture(maintenant, jours=1)
        if maintenant < self.ouverture(maintenant):
            return False, self.ouverture(maintenant), "trop tôt, la journée n'a pas commencé"
        if maintenant >= self.fermeture(maintenant):
            return False, demain, "trop tard, rien ne part après %d h" % config.PUBLICATION["fin"]
        faites, maximum = self.publiees_aujourdhui(maintenant), self.permises(maintenant)
        if faites >= maximum:
            return False, demain, "déjà %d annonce(s) aujourd'hui, le maximum du jour est %d" % (faites, maximum)
        prochaine = self.memoire.prochaine()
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
        self.memoire.retenir(max(quand, self.memoire.prochaine()))
