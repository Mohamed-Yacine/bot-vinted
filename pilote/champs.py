"""Ce qu'on a le droit d'écrire dans chaque champ Vinted (règle P9). Aucune carte ni page ici : que des règles.

Chaque règle reçoit la valeur tapée et renvoie la valeur propre, ou lève Refus avec une raison lisible par Yacine.
"""
import re

from . import annonce, boutique, comptes, config, prix, redaction, vinted

ETATS = ["Neuf avec étiquette", "Neuf sans étiquette", "Très bon état", "Bon état", "Satisfaisant"]
TAILLES = ["XXXS", "XXS", "XS", "S", "M", "L", "XL", "XXL", "XXXL", "4XL", "5XL", "Taille unique"]
COLIS = ["Petit", "Moyen", "Grand"]
CATEGORIES = {"Pantalons à jambes larges": annonce.PANTALONS + ["Pantalons à jambes larges"],
              "Autres pantalons": annonce.PANTALONS + ["Autres pantalons"], "Jeans": annonce.JEANS}
AUCUN = "—"


class Refus(ValueError):
    pass


def parmi(valeur, permis, nom):
    """La valeur permise qui correspond, sans tenir compte des majuscules ni des accents."""
    for p in permis:
        if annonce._simple(p) == annonce._simple(valeur.strip()):
            return p
    raise Refus("%s « %s » inconnu(e). Possible : %s" % (nom, valeur, ", ".join(permis)))


def _sans_mot_interdit(texte, matiere=None):
    mots = sorted(set(redaction.phrases_interdites(texte, matiere)))
    if mots:
        raise Refus("mot interdit : %s" % ", ".join(mots))
    return texte


class Regles:
    """Les règles des champs pour UNE fiche (son plancher, sa vraie matière, la marque de sa page Shein)."""

    def __init__(self, fiche):
        self.fiche = fiche

    def verifier(self, champ, valeur):
        return getattr(self, champ)(valeur.strip())

    def titre(self, v):
        if not 0 < len(v) <= 100:
            raise Refus("le titre doit faire entre 1 et 100 caractères")
        return _sans_mot_interdit(v, self.fiche.get("matiere"))

    def description(self, v):
        if not v:
            raise Refus("la description est vide")
        _sans_mot_interdit("\n".join(l for l in v.split("\n") if not l.startswith("• État : ")), self.fiche.get("matiere"))
        return v

    def categorie(self, v):
        possibles = annonce.CATEGORIES_HOMME if comptes.de(self.fiche["compte"]).homme else CATEGORIES
        return list(possibles[parmi(v, list(possibles), "catégorie")])

    def taille(self, v):
        return parmi(v, TAILLES, "taille")

    def etat(self, v):
        return parmi(v, ETATS, "état")

    def colis(self, v):
        return parmi(v, COLIS, "colis")

    def couleur(self, v):
        connues = list(dict.fromkeys(c for _, c in annonce.COULEURS))
        try:
            return parmi(v, connues, "couleur")
        except Refus:
            if annonce.couleur_vinted(v):
                return annonce.couleur_vinted(v)
            raise

    def marque(self, v):
        """« Sans marque », ou la marque par laquelle commence le lien Shein de CET article. Jamais une autre."""
        if annonce._simple(v) == annonce._simple(config.MARQUE_ANNONCE):
            return config.MARQUE_ANNONCE
        m = re.search(r"/([^/-]+)-[^/]*-p-\d+\.html", self.fiche["url"] or "")
        vraie = m.group(1) if m else ""
        if not vraie or annonce._simple(v) != annonce._simple(vraie) or redaction.phrases_interdites(v):
            raise Refus("la marque « %s » n'est pas celle de la page Shein" % v)
        if annonce._simple(vraie) in config.MARQUES_ABSENTES_DE_VINTED:
            raise Refus("Vinted n'a pas « %s » dans sa liste de marques : mets-la plutôt dans le titre" % vraie)
        return vraie

    def materiau(self, v):
        """Une fibre de la vraie composition (règle DS3 : le champ Matériau dit toujours vrai)."""
        if v in ("", AUCUN):
            return None
        fibre, vraie = parmi(v, list(annonce.FIBRES.values()), "matériau"), self.fiche["matiere"] or ""
        if vraie and not any(nom == fibre and annonce._a(mot, annonce._simple(vraie)) for mot, nom in annonce.FIBRES.items()):
            raise Refus("il n'y a pas de %s dans la composition (%s)" % (fibre.lower(), vraie))
        return fibre

    def prix(self, v):
        c, plancher = vinted.centimes(v), plancher_de(self.fiche["id"], self.fiche["compte"])
        if not c:
            raise Refus("je ne comprends pas le prix « %s »" % v)
        if plancher is None or c < plancher:
            raise Refus("%s est sous le plancher (%s)" % (boutique.euros(c), boutique.euros(plancher)))
        return annonce.prix_texte(c)


def plancher_de(article, compte=None):
    a = prix.article(article, compte)
    return a["plancher"] if a else None
