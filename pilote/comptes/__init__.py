"""Les réglages de chaque compte Vinted : un compte = une niche (règles ED1 à ED6, Yacine, 22/12/2026).

Ajouter un compte = poser un fichier dans ce dossier avec `COMPTE = Compte("nom", …)`, et sa taille dans config.TAILLE_COMPTE.
Rien d'autre ne le connaît par son nom (bloc C, 22/12/2026).
"""
import importlib
import pkgutil
import re
from dataclasses import dataclass

from .. import config, style


@dataclass(frozen=True)
class Compte:
    nom: str
    style: object                  # .verdict(titre, lien) → (gardé, raison)
    recherches: str = "MOTS_RECHERCHE"   # le nom du réglage de config.py
    taille_fr: str = ""            # le numéro attendu sur le bouton de taille (48 = M homme) ; vide = n'importe lequel
    entrepot_ue: bool = False      # vrai = seulement si LA taille vendue est en entrepôt UE (règles UE1 à UE3)
    homme: bool = False            # catégories Vinted « Hommes » (règle CH1)
    redaction: str = None          # la consigne de rédaction du compte ; None = celle de redaction.py
    faux_vecu: object = None       # les phrases qui prétendent avoir porté l'article (règle RE5)
    hors_niche: str = "hors niche : ni un cargo, ni un pantalon outdoor ample pour femme"
    recherche_ouverte: bool = False      # vrai = les fiches se fabriquent déjà, même s'il manque encore de quoi publier
    manque: str = ""               # ce qu'il manque avant de pouvoir publier (et chercher) ; vide = prêt

    @property
    def taille(self):
        return config.TAILLE_COMPTE.get(self.nom)

    def mots(self):
        """Les recherches du compte, sans celles dont le studio ne sait pas encore photographier l'article."""
        return [m if isinstance(m, str) else m[0] for m in getattr(config, self.recherches)
                if isinstance(m, str) or m[1] in config.TYPES_STUDIO]

    def mots_suivants(self):
        cle = style.CLE_TOUR + ("" if self.nom == next(iter(config.TAILLE_COMPTE)) else "_" + self.nom)
        return style.a_tour_de_role(self.mots(), cle)

    def bonne_taille(self, bouton):
        """« 38 (M) » est un M femme : refusé pour un compte homme. Un bouton sans numéro (« M ») passe."""
        numeros = re.findall(r"\d+", bouton or "")
        return not self.taille_fr or not numeros or self.taille_fr in numeros


def _decouvrir():
    trouves = {}
    for info in pkgutil.iter_modules(__path__):
        compte = importlib.import_module("%s.%s" % (__name__, info.name)).COMPTE
        if compte.nom in trouves:
            raise ValueError("deux fichiers pour le compte « %s »" % compte.nom)
        trouves[compte.nom] = compte
    return trouves


COMPTES = _decouvrir()


def de(nom):
    """Un compte sans fichier a les réglages d'origine."""
    return COMPTES.get(nom) or Compte(nom, style.Style())
