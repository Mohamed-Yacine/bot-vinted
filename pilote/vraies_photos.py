"""Les vraies photos de la pièce reçue, envoyées par Telegram (règle P10, 22/12/2026). Tests : tests/test_vraies_photos.py.

Ce sont les SEULES photos d'une annonce : Vinted refuse celles que le vendeur n'a pas prises lui-même.
Rangées dans data/ (donc seulement sur le serveur), jamais dans le dossier du studio.
"""
import time

from . import config, stock

MAX = 20          # la limite de Vinted
CALME = 60        # secondes sans nouvelle photo avant de proposer la carte : un album arrive photo par photo


class Refusee(ValueError):
    pass


def _dossier(compte, article):
    return config.DATA / "vraies_photos" / compte / article


def de(compte, article):
    """Les photos, dans l'ordre où elles ont été envoyées."""
    return sorted(_dossier(compte, article).glob("vraie_*.jpg"))


def ajouter(compte, article, contenu):
    """Range la photo et renvoie combien il y en a. La même photo envoyée deux fois ne compte qu'une fois."""
    deja = de(compte, article)
    if any(p.read_bytes() == contenu for p in deja):
        return len(deja)
    if len(deja) >= MAX:
        raise Refusee("%d photos, c'est le maximum de Vinted" % MAX)
    d = _dossier(compte, article)
    d.mkdir(parents=True, exist_ok=True)
    n = int(deja[-1].stem.split("_")[1]) + 1 if deja else 1
    provisoire = d / "en_cours"
    provisoire.write_bytes(contenu)                       # jamais de photo à moitié écrite dans une annonce
    provisoire.replace(d / ("vraie_%03d.jpg" % n))
    return len(deja) + 1


def effacer(compte, article):
    photos = de(compte, article)
    for p in photos:
        p.unlink()
    return len(photos)


def arrivent_encore(compte, article):
    return any(time.time() - p.stat().st_mtime < CALME for p in de(compte, article))


def manque(fiche):
    """Ce qu'il faut faire, en une phrase."""
    return "il manque la vraie photo de la pièce reçue : envoie-la ici avec la légende « photo %s »" % stock.reference(fiche)
