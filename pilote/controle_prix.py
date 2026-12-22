"""Règle P5 (22/12/2026) : le prix Shein est relu juste avant de publier.

Dit seulement oui ou non : ne change jamais notre prix ni le prix d'achat, ne publie rien.
  python -m pilote.controle_prix <compte> <article>     (essai sur une vraie page)
"""
import contextlib
import logging
import sys
import time
from collections import namedtuple

from . import alertes, base, boutique, chaine, comptes, config, prix, shein

journal = logging.getLogger("pilote")
Verdict = namedtuple("Verdict", "ok raison quand", defaults=(None,))     # quand : réessayer à partir de cette heure
REESSAI = 10 * 60


class PrixIllisible(Exception):
    pass


def lire_sur_shein(url, taille, page=None):
    """Le prix du jour dans cette taille (centimes), None si elle est en rupture. Page pas comprise = PrixIllisible."""
    with (contextlib.nullcontext(page) if page else shein.session()) as p:
        shein.aller(p, url)
        shein.defiler(p)
        bouton, dispo = shein.taille_dispo(p.evaluate(shein.LIRE_ARTICLE)["tailles"], taille)
        if not bouton:
            raise PrixIllisible("taille %s introuvable sur la page" % taille)
        if not dispo:
            return None
        if not shein.cliquer_texte(p, bouton):
            raise PrixIllisible("la taille %s ne se laisse pas choisir" % bouton)
        lu = shein.lire_prix(p.evaluate(shein.LIRE_ARTICLE)["prix"])
        if not lu:
            raise PrixIllisible("prix introuvable sur la page")
        return lu


class PlusTard(Exception):
    """Le prix n'a pas été lu, mais ce n'est pas un problème : on réessaie à partir de `quand`."""

    def __init__(self, quand, raison):
        super().__init__(raison)
        self.quand = quand


class LecteurPrudent:
    """Lit le prix en respectant les limites de Shein : une visite par heure, un seul programme à la fois."""

    def __init__(self, lire=lire_sur_shein):
        self.lire = lire

    def __call__(self, url, taille):
        ok, quand, raison = chaine.visite_permise()
        if not ok:
            raise PlusTard(quand, raison)
        avant = base.lire("shein_derniere") or "0"
        chaine.noter_visite()
        try:
            return self.lire(url, taille)
        except shein.Occupe as e:
            base.ecrire("shein_derniere", avant)             # pas de visite faite
            raise PlusTard(time.time() + REESSAI, str(e)) from None


class ControlePrix:
    def __init__(self, lecteur=None):
        self.lecteur = lecteur or LecteurPrudent()

    def verifier(self, fiche):
        article = prix.article(fiche["id"], fiche["compte"])
        if not article or not article["prix"] or not article["plancher"]:
            return self._refuser(fiche, "je ne connais pas son prix")
        try:
            lu = self.lecteur(fiche["url"], config.TAILLE_COMPTE[fiche["compte"]])
        except PlusTard as e:
            return Verdict(False, str(e), e.quand)
        except shein.Verification as e:         # elle a déjà sa propre alerte
            return Verdict(False, str(e), time.time() + config.SHEIN_ECART)
        except Exception as e:      # quelle que soit la panne : pas de prix lu, pas de publication
            journal.warning("prix Shein non relu (%s) : %s %s", fiche["id"], type(e).__name__, e)
            return self._refuser(fiche, "je n'ai pas pu relire son prix sur Shein")
        if lu is not None and prix.plancher(lu) > article["prix"]:
            return self._refuser(fiche, "Shein est monté à %s. Il faudrait vendre au moins %s, l'annonce est à %s" % tuple(
                boutique.euros(x) for x in (lu, prix.plancher(lu), article["prix"])))
        if lu is None and not config.STOCK_EXIGE:              # personne n'a la pièce : on ne vend pas ce qu'on ne peut plus acheter
            return self._refuser(fiche, "l'article est en rupture chez Shein")
        alertes.regler(self._cle(fiche))
        return Verdict(True, "en rupture chez Shein" if lu is None else "Shein à %s" % boutique.euros(lu))

    @staticmethod
    def _cle(fiche):
        return comptes.cle("prix_shein", fiche["compte"], fiche["id"])

    def _refuser(self, fiche, raison):
        alertes.signaler("prix_shein", "%s\nPas publié : %s." % (fiche["titre"], raison), cle=self._cle(fiche))
        return Verdict(False, raison)


if __name__ == "__main__":
    with base.connexion() as c:
        f = c.execute("SELECT * FROM fiches WHERE compte=? AND id=?", sys.argv[1:3]).fetchone()
    print(ControlePrix().verifier(f) if f else "fiche introuvable")
