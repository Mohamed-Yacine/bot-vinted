"""Combien de fois on a le droit d'aller sur Shein (règles 4 et 5 du module vérifications). Des règles, et rien d'autre.

Une réponse = (True, None, "") ou (False, à partir de quand, pourquoi). Les compteurs sont lus dans visites_shein.py.
"""
from datetime import timedelta

from . import config
from .calendrier import local

OUI = (True, None, "")


def reprise_demain(maintenant):
    """Le lendemain matin, à l'heure où les recherches reprennent."""
    d = local(maintenant) + timedelta(days=1)
    return d.replace(hour=config.SHEIN_REPRISE_HEURE, minute=0, second=0, microsecond=0).timestamp()


def visite(maintenant, verifs_aujourdhui, verifs_hier, derniere):
    """Les limites communes à TOUTE visite (recherche ou contrôle du prix) : trois vérifications arrêtent tout jusqu'au
    lendemain matin, et au plus une visite par heure."""
    if verifs_aujourdhui >= config.SHEIN_VERIFS_MAX:
        return False, reprise_demain(maintenant), "%d vérifications Shein aujourd'hui, je laisse Shein tranquille" \
            % config.SHEIN_VERIFS_MAX
    # Trois vérifications tard hier soir : la pause tient jusqu'à l'heure de reprise, minuit ne l'efface pas.
    d = local(maintenant)
    if d.hour < config.SHEIN_REPRISE_HEURE and verifs_hier >= config.SHEIN_VERIFS_MAX:
        return False, d.replace(hour=config.SHEIN_REPRISE_HEURE, minute=0, second=0, microsecond=0).timestamp(), \
            "%d vérifications Shein hier, je laisse Shein tranquille" % config.SHEIN_VERIFS_MAX
    if maintenant - derniere < config.SHEIN_ECART:
        return False, derniere + config.SHEIN_ECART, "une seule recherche par heure"
    return OUI


def recherche(maintenant, faites, verifs_aujourdhui, verifs_hier, derniere):
    """Une recherche est une visite, avec en plus un maximum par jour."""
    if faites >= config.SHEIN_PAR_JOUR and verifs_aujourdhui < config.SHEIN_VERIFS_MAX:
        return False, reprise_demain(maintenant), "%d recherches déjà faites aujourd'hui" % config.SHEIN_PAR_JOUR
    return visite(maintenant, verifs_aujourdhui, verifs_hier, derniere)
