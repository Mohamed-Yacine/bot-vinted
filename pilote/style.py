"""La niche de Vittoria (règles S1 à S3, validées par Yacine le 21/12/2026 ; S1 élargie à l'outdoor le 22/12/2026).

Modèle visé : pantalon cargo ou outdoor ample, parachute, nylon, gorpcore, style Y2K / vintage 90, pour femme.
  S1. On ne garde que les pantalons cargo OU outdoor, à jambe large ou joggers (en jean aussi, s'ils sont cargo et larges).
  S2. On écarte les coupes skinny, slim et ajustées, même si un mot « large » traîne dans le titre.
  S3. « cherche » tout seul utilise les mots de config.MOTS_RECHERCHE, à tour de rôle.
On lit le titre français de la page ET le lien (Shein y met le titre anglais).
"""
import re
import unicodedata

from . import base, config

CLE_TOUR = "recherche_mots_tour"


def _texte(*morceaux):
    """Minuscules, sans accents, tirets et barres du lien remplacés par des espaces."""
    t = " ".join(morceaux).lower().replace("-", " ").replace("/", " ").replace("_", " ")
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def _mots(*mots):
    return re.compile(r"\b(%s)\b" % "|".join(re.escape(m) for m in mots))


class Style:
    PANTALON = _mots("cargo", "cargos", "pantalon", "pantalons", "pants", "trousers", "jean", "jeans", "jogger", "joggers", "jogging", "sweatpants")
    AUTRE = _mots("short", "shorts", "bermuda", "jupe", "skirt", "robe", "dress", "veste", "jacket", "manteau", "ensemble", "set",
                  "combinaison", "jumpsuit", "salopette", "overalls", "legging", "leggings")
    NICHE = _mots("cargo", "cargos", "parachute", "nylon", "gorpcore", "outdoor", "randonnee", "hiking", "trekking",
                  "utilitaire", "utility", "techwear", "multi pocket", "multi pockets", "multi poches")
    HOMME, FEMME = _mots("men", "homme", "hommes"), _mots("women", "femme", "femmes", "unisex", "unisexe")
    ETROIT = _mots("skinny", "slim", "ajuste", "ajustee", "moulant", "moulante", "crayon", "fitted", "tight")
    LARGE = _mots("large", "larges", "ample", "amples", "wide", "baggy", "parachute", "loose", "oversize", "oversized")
    JOGGER = _mots("jogger", "joggers", "jogging")

    def verdict(self, titre, lien=""):
        """(True, "") si l'article est dans la niche de Vittoria, sinon (False, raison)."""
        t = _texte(titre or "", lien or "")
        autre = self.AUTRE.search(t)
        if autre or not self.PANTALON.search(t):
            return False, "pas un pantalon seul%s" % (" (%s)" % autre.group(1) if autre else "")
        if self.HOMME.search(t) and not self.FEMME.search(t):
            return False, "pantalon homme"
        if not self.NICHE.search(t):
            return False, "ni cargo ni outdoor"
        etroit = self.ETROIT.search(t)
        if etroit:
            return False, "coupe étroite (%s)" % etroit.group(1)
        if self.LARGE.search(t) or self.JOGGER.search(t):
            return True, ""
        return False, "coupe pas dite large ni jogger"


class StyleEden:
    """La niche d'Eden (règles ED2 et ED3) : streetwear asiatique pour HOMME. Pantalons larges PAVTROS et, quand le studio
    saura les photographier (`types`), coupe-vent, sweats, doudounes et bombers."""
    HAUT = re.compile(r"\b(coupe vent|coupe vents|windbreaker|sweat(?! pants?\b)|sweats|sweatshirt|sweatshirts|hoodie|hoodies|"
                      r"doudoune|doudounes|puffer|bomber|bombers)\b")
    AUTRE = _mots("short", "shorts", "bermuda", "jupe", "skirt", "robe", "dress", "salopette", "overalls", "combinaison",
                  "jumpsuit", "legging", "leggings")
    ENSEMBLE = _mots("ensemble", "set")
    ENFANT = _mots("garcon", "garcons", "fille", "filles", "enfant", "enfants", "bebe", "boy", "boys", "girl", "girls", "kids")
    HOMME = _mots("men", "homme", "hommes", "unisex", "unisexe")

    def __init__(self, types=("bas",)):
        self.types = tuple(types)

    def verdict(self, titre, lien=""):
        """(True, "") si l'article est dans la niche d'Eden, sinon (False, raison)."""
        t = _texte(titre or "", lien or "")
        haut, bas = self.HAUT.search(t), Style.PANTALON.search(t)
        if self.ENSEMBLE.search(t) or (haut and bas):
            return False, "un ensemble, pas une seule pièce"
        if self.AUTRE.search(t) or not (haut or bas):
            return False, "hors de la niche d'Eden"
        if self.ENFANT.search(t):
            return False, "pour enfant"
        pavtros = "pavtros" in t                                   # marque homme : son nom suffit si le genre n'est pas dit
        if not self.HOMME.search(t) and (Style.FEMME.search(t) or not pavtros):
            return False, "pas pour homme"
        etroit = Style.ETROIT.search(t)
        if etroit:
            return False, "coupe étroite (%s)" % etroit.group(1)
        if bas and not pavtros:
            return False, "pantalon qui n'est pas PAVTROS"
        if bas and not Style.LARGE.search(t):
            return False, "coupe pas dite large"
        if ("haut" if haut else "bas") not in self.types:
            return False, "le studio ne sait pas encore photographier les hauts"
        return True, ""


def a_tour_de_role(mots, cle):
    tour = int(base.lire(cle) or 0)
    base.ecrire(cle, str(tour + 1))
    return mots[tour % len(mots)]


def mots_suivants():
    """S3 : les mots de la prochaine recherche « cherche » tout seul, à tour de rôle."""
    return a_tour_de_role(config.MOTS_RECHERCHE, CLE_TOUR)
