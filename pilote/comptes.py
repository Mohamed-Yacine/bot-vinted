"""Les réglages de chaque compte Vinted : un compte = une niche (règles ED1 à ED6, Yacine, 22/12/2026).

Ajouter un compte = une entrée dans COMPTES (et sa taille dans config.TAILLE_COMPTE). Rien d'autre ne le connaît par son nom.
"""
import re
from dataclasses import dataclass

from . import config, redaction_eden, style

CLE_TOUR = "recherche_mots_tour"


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
    vinted: str = ""               # son pseudo sur Vinted, s'il n'est pas le nom du compte (règle MC3)
    manque: str = ""               # ce qu'il manque avant de pouvoir publier (et chercher) ; vide = prêt

    @property
    def pseudo(self):
        """Le pseudo Vinted qui doit être connecté dans son profil (règle MC3) ; vide = pas encore connu."""
        return self.vinted or ("" if self.nom in COMPTES else self.nom)

    @property
    def taille(self):
        return config.TAILLE_COMPTE.get(self.nom)

    def mots(self):
        """Les recherches du compte, sans celles dont le studio ne sait pas encore photographier l'article."""
        return [m if isinstance(m, str) else m[0] for m in getattr(config, self.recherches)
                if isinstance(m, str) or m[1] in config.TYPES_STUDIO]

    @property
    def cle_tour(self):
        """Où est noté le numéro de la prochaine recherche de ce compte (règle S3)."""
        return CLE_TOUR + ("" if self.nom == next(iter(config.TAILLE_COMPTE)) else "_" + self.nom)

    def mots_du_tour(self, tour):
        """S3 : « cherche » tout seul prend les mots du compte à tour de rôle."""
        mots = self.mots()
        return mots[tour % len(mots)]

    def bonne_taille(self, bouton):
        """« 38 (M) » est un M femme : refusé pour un compte homme. Un bouton sans numéro (« M ») passe."""
        numeros = re.findall(r"\d+", bouton or "")
        return not self.taille_fr or not numeros or self.taille_fr in numeros


COMPTES = {
    "eden": Compte("eden", style.StyleEden(types=config.TYPES_STUDIO), recherches="MOTS_EDEN", taille_fr="48", entrepot_ue=True,
                   homme=True, redaction=redaction_eden.SYSTEME, hors_niche=redaction_eden.HORS_NICHE,
                   faux_vecu=redaction_eden.FAUX_VECU, recherche_ouverte=True,
                   manque="connecter le compte à Vinted et vérifier son formulaire"),
}


INCONNU = "un compte « %s » dans les réglages (je ne le connais pas)"


def separer(ref):
    """« 4742 eden » → (« 4742 », « eden ») ; sans nom de compte à la fin → (ref, None). Règle MC1."""
    mots = ref.split()
    if mots and mots[-1].casefold() in config.TAILLE_COMPTE:
        return " ".join(mots[:-1]), mots[-1].casefold()
    return ref, None


def etiquette(fiche):
    """« 🔖 Fiche 1475 · vittoria_nike » : en tête de tout message sur une fiche, pour savoir de laquelle on parle."""
    return "🔖 Fiche %s · %s" % (fiche["id"][-4:], fiche["compte"])


def cle(prefixe, compte, article):
    """La clé d'une alerte sur un article. Le 1er compte garde l'ancienne forme ; les autres ajoutent leur nom."""
    return "%s:%s%s" % (prefixe, article, "" if compte == next(iter(config.TAILLE_COMPTE)) else ":" + compte)


def de(nom):
    """Les réglages du compte. Un nom inconnu n'a le droit de rien : ni recherche, ni publication (règle MC2)."""
    return COMPTES.get(nom) or Compte(nom, style.Style(), manque="" if nom in config.TAILLE_COMPTE else INCONNU % nom)
