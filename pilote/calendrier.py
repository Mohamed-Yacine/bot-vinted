"""Une heure (en secondes) écrite à l'heure de Paris. Aucune heure lue ici : elle est toujours donnée."""
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config


def local(t):
    return datetime.fromtimestamp(t, ZoneInfo(config.FUSEAU))


def jour(t, forme="%d/%m à %Hh%M"):
    return local(t).strftime(forme) if t else "?"
