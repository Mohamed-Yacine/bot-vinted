"""Le carnet des visites sur Shein : ce qui a été fait aujourd'hui, et la réponse « on peut y aller ? » (règles : limites_shein.py)."""
import time
from datetime import timedelta

from . import base, limites_shein
from .calendrier import jour, local

DERNIERE = "shein_derniere"


def _jour(maintenant):
    return jour(maintenant, "%Y-%m-%d")


def _compteurs(maintenant):
    hier = (local(maintenant).date() - timedelta(days=1)).isoformat()
    return (int(base.lire("shein_verifs_" + _jour(maintenant)) or 0), int(base.lire("shein_verifs_" + hier) or 0),
            float(base.lire(DERNIERE) or 0))


def visite_permise(maintenant=None):
    """(True, None, '') si une page Shein peut être ouverte maintenant, sinon (False, quand, raison)."""
    maintenant = maintenant or time.time()
    return limites_shein.visite(maintenant, *_compteurs(maintenant))


def feu_vert(maintenant=None):
    """(True, None, '') si une recherche peut partir maintenant, sinon (False, quand, raison)."""
    maintenant = maintenant or time.time()
    faites = int(base.lire("shein_recherches_" + _jour(maintenant)) or 0)
    return limites_shein.recherche(maintenant, faites, *_compteurs(maintenant))


def noter_visite(maintenant=None):
    base.ecrire(DERNIERE, str(maintenant or time.time()))


def noter_recherche(maintenant=None):
    maintenant = maintenant or time.time()
    cle = "shein_recherches_" + _jour(maintenant)
    base.ecrire(cle, str(int(base.lire(cle) or 0) + 1))
    noter_visite(maintenant)
